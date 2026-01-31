#!/usr/bin/env python3
"""
duplicate_finder.py - Find duplicate files by comparing file hashes.

Groups files by size first (fast), then compares MD5 hashes of same-size files.
Can optionally delete or move duplicates, keeping the oldest or newest copy.

Usage:
    python duplicate_finder.py <target_path>
    python duplicate_finder.py <target_path> --delete --keep oldest
    python duplicate_finder.py <target_path> --move-to ./duplicates
"""

import argparse
import hashlib
import json
import os
import shutil
import sys
from collections import defaultdict
from typing import Dict, List, Optional, Tuple


def format_size(size_bytes: int) -> str:
    """Convert bytes to human-readable format."""
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} PB"


def get_file_hash(filepath: str, chunk_size: int = 8192) -> str:
    """Calculate MD5 hash of a file."""
    hasher = hashlib.md5()
    try:
        with open(filepath, 'rb') as f:
            while chunk := f.read(chunk_size):
                hasher.update(chunk)
        return hasher.hexdigest()
    except (IOError, OSError) as e:
        print(f"[ERROR] Cannot read {filepath}: {e}")
        return ""


def group_files_by_size(root_path: str, min_size: int = 1) -> Dict[int, List[str]]:
    """Group all files by their size. Only includes sizes with 2+ files."""
    size_map: Dict[int, List[str]] = defaultdict(list)

    for dirpath, _, filenames in os.walk(root_path):
        for filename in filenames:
            filepath = os.path.join(dirpath, filename)
            try:
                size = os.path.getsize(filepath)
                if size >= min_size:
                    size_map[size].append(filepath)
            except (OSError, IOError):
                continue

    # Only return sizes with potential duplicates
    return {size: files for size, files in size_map.items() if len(files) > 1}


def find_duplicates(root_path: str, min_size: int = 1) -> Dict[str, List[str]]:
    """
    Find all duplicate files in a directory tree.
    Returns dict mapping hash -> list of duplicate file paths.
    """
    print(f"Scanning: {root_path}")

    # Step 1: Group by size (fast filter)
    size_groups = group_files_by_size(root_path, min_size)
    potential_count = sum(len(files) for files in size_groups.values())
    print(f"Found {potential_count} files in {len(size_groups)} size groups to compare")

    # Step 2: Hash files with matching sizes
    hash_map: Dict[str, List[str]] = defaultdict(list)
    hashed = 0

    for size, files in size_groups.items():
        for filepath in files:
            file_hash = get_file_hash(filepath)
            if file_hash:
                hash_map[file_hash].append(filepath)
                hashed += 1
                if hashed % 100 == 0:
                    print(f"  Hashed {hashed}/{potential_count} files...", end='\r')

    print(f"  Hashed {hashed} files total.                    ")

    # Only return hashes with duplicates
    return {h: files for h, files in hash_map.items() if len(files) > 1}


def select_file_to_keep(files: List[str], keep: str = "oldest") -> Tuple[str, List[str]]:
    """
    Select which file to keep from a group of duplicates.
    Returns (file_to_keep, files_to_remove).
    """
    # Get modification times
    files_with_mtime = []
    for f in files:
        try:
            mtime = os.path.getmtime(f)
            files_with_mtime.append((f, mtime))
        except OSError:
            files_with_mtime.append((f, 0))

    # Sort by modification time
    files_with_mtime.sort(key=lambda x: x[1])

    if keep == "oldest":
        keep_file = files_with_mtime[0][0]
    elif keep == "newest":
        keep_file = files_with_mtime[-1][0]
    elif keep == "shortest_path":
        keep_file = min(files, key=len)
    else:
        keep_file = files[0]

    remove_files = [f for f in files if f != keep_file]
    return keep_file, remove_files


def handle_duplicates(
    duplicates: Dict[str, List[str]],
    action: str = "report",
    keep: str = "oldest",
    move_to: Optional[str] = None,
    dry_run: bool = True
) -> Dict[str, any]:
    """
    Handle duplicate files based on specified action.
    Returns summary statistics.
    """
    stats = {
        "duplicate_groups": len(duplicates),
        "duplicate_files": sum(len(f) - 1 for f in duplicates.values()),
        "space_recoverable": 0,
        "files_processed": 0
    }

    for file_hash, files in duplicates.items():
        keep_file, remove_files = select_file_to_keep(files, keep)

        # Calculate recoverable space
        for f in remove_files:
            try:
                stats["space_recoverable"] += os.path.getsize(f)
            except OSError:
                pass

        print(f"\n[DUPLICATE GROUP] Hash: {file_hash[:12]}...")
        print(f"  [KEEP] {keep_file}")

        for filepath in remove_files:
            if action == "report":
                print(f"  [DUPLICATE] {filepath}")

            elif action == "delete":
                if dry_run:
                    print(f"  [DRY RUN] Would delete: {filepath}")
                else:
                    try:
                        os.remove(filepath)
                        print(f"  [DELETED] {filepath}")
                        stats["files_processed"] += 1
                    except OSError as e:
                        print(f"  [ERROR] Failed to delete {filepath}: {e}")

            elif action == "move" and move_to:
                # Preserve relative path structure in move destination
                rel_path = os.path.basename(filepath)
                dest_path = os.path.join(move_to, rel_path)

                # Handle name collisions
                counter = 1
                base, ext = os.path.splitext(dest_path)
                while os.path.exists(dest_path):
                    dest_path = f"{base}_{counter}{ext}"
                    counter += 1

                if dry_run:
                    print(f"  [DRY RUN] Would move: {filepath} -> {dest_path}")
                else:
                    try:
                        os.makedirs(move_to, exist_ok=True)
                        shutil.move(filepath, dest_path)
                        print(f"  [MOVED] {filepath} -> {dest_path}")
                        stats["files_processed"] += 1
                    except OSError as e:
                        print(f"  [ERROR] Failed to move {filepath}: {e}")

    return stats


def export_report(duplicates: Dict[str, List[str]], output_file: str) -> None:
    """Export duplicate report to JSON file."""
    report = []
    for file_hash, files in duplicates.items():
        size = 0
        try:
            size = os.path.getsize(files[0])
        except OSError:
            pass

        report.append({
            "hash": file_hash,
            "size": size,
            "size_human": format_size(size),
            "count": len(files),
            "files": files
        })

    # Sort by total wasted space (size * (count - 1))
    report.sort(key=lambda x: x["size"] * (x["count"] - 1), reverse=True)

    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=2)
    print(f"\n[SUCCESS] Report exported to: {output_file}")


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("path", help="Target directory to scan for duplicates")
    parser.add_argument("-n", "--dry-run", action="store_true", default=True,
                        help="Preview changes without executing (default: True)")
    parser.add_argument("-x", "--execute", action="store_true",
                        help="Execute changes (disables dry-run)")
    parser.add_argument("--delete", action="store_true",
                        help="Delete duplicate files")
    parser.add_argument("--move-to", metavar="DIR",
                        help="Move duplicates to specified directory")
    parser.add_argument("--keep", choices=["oldest", "newest", "shortest_path"],
                        default="oldest",
                        help="Which file to keep (default: oldest)")
    parser.add_argument("--min-size", type=int, default=1,
                        help="Minimum file size in bytes (default: 1)")
    parser.add_argument("--export", metavar="FILE",
                        help="Export report to JSON file")
    return parser.parse_args()


def main() -> None:
    """Main entry point."""
    args = parse_args()
    dry_run = not args.execute

    if not os.path.isdir(args.path):
        print(f"[ERROR] Not a directory: {args.path}")
        sys.exit(1)

    # Find duplicates
    duplicates = find_duplicates(args.path, min_size=args.min_size)

    if not duplicates:
        print("\nNo duplicates found.")
        return

    # Determine action
    if args.delete:
        action = "delete"
    elif args.move_to:
        action = "move"
    else:
        action = "report"

    if dry_run and action != "report":
        print("\n!!! DRY RUN MODE - NO CHANGES WILL BE MADE !!!")

    # Handle duplicates
    stats = handle_duplicates(
        duplicates,
        action=action,
        keep=args.keep,
        move_to=args.move_to,
        dry_run=dry_run
    )

    # Print summary
    print(f"\n{'=' * 50}")
    print("SUMMARY")
    print(f"{'=' * 50}")
    print(f"Duplicate groups found: {stats['duplicate_groups']}")
    print(f"Total duplicate files:  {stats['duplicate_files']}")
    print(f"Space recoverable:      {format_size(stats['space_recoverable'])}")
    if action != "report":
        print(f"Files processed:        {stats['files_processed']}")

    # Export if requested
    if args.export:
        export_report(duplicates, args.export)


if __name__ == "__main__":
    main()
