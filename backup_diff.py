#!/usr/bin/env python3
"""
backup_diff.py - Compare two directories and report differences.

Identifies files that are missing, extra, or different between source and
destination directories. Useful for verifying backups or syncing folders.

Usage:
    python backup_diff.py <source> <destination>
    python backup_diff.py <source> <destination> --check-content
    python backup_diff.py <source> <destination> --export diff_report.json
    python backup_diff.py <source> <destination> --sync --execute
"""

import argparse
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime
from typing import Dict, List, Optional, Set, Tuple


def format_size(size_bytes: int) -> str:
    """Convert bytes to human-readable format."""
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} PB"


def get_file_hash(filepath: str, chunk_size: int = 65536) -> str:
    """Calculate MD5 hash of a file."""
    hasher = hashlib.md5()
    try:
        with open(filepath, 'rb') as f:
            while chunk := f.read(chunk_size):
                hasher.update(chunk)
        return hasher.hexdigest()
    except (IOError, OSError):
        return ""


def scan_directory(root_path: str) -> Dict[str, Dict]:
    """
    Scan directory and return dict of relative paths to file info.
    """
    files = {}

    for dirpath, _, filenames in os.walk(root_path):
        for filename in filenames:
            filepath = os.path.join(dirpath, filename)
            rel_path = os.path.relpath(filepath, root_path)

            try:
                stat = os.stat(filepath)
                files[rel_path] = {
                    'size': stat.st_size,
                    'mtime': stat.st_mtime,
                    'path': filepath
                }
            except (OSError, IOError):
                continue

    return files


def compare_directories(
    source_files: Dict[str, Dict],
    dest_files: Dict[str, Dict],
    check_content: bool = False,
    check_size: bool = True,
    check_mtime: bool = False
) -> Dict[str, List]:
    """
    Compare two directory scans and categorize differences.
    """
    source_paths = set(source_files.keys())
    dest_paths = set(dest_files.keys())

    results = {
        'missing_in_dest': [],      # Files in source but not in dest
        'extra_in_dest': [],        # Files in dest but not in source
        'different': [],            # Files that exist in both but differ
        'identical': []             # Files that match
    }

    # Find missing files (in source, not in dest)
    missing = source_paths - dest_paths
    for rel_path in sorted(missing):
        results['missing_in_dest'].append({
            'path': rel_path,
            'size': source_files[rel_path]['size'],
            'source_path': source_files[rel_path]['path']
        })

    # Find extra files (in dest, not in source)
    extra = dest_paths - source_paths
    for rel_path in sorted(extra):
        results['extra_in_dest'].append({
            'path': rel_path,
            'size': dest_files[rel_path]['size'],
            'dest_path': dest_files[rel_path]['path']
        })

    # Compare files that exist in both
    common = source_paths & dest_paths
    total = len(common)

    for i, rel_path in enumerate(sorted(common), 1):
        if total > 100 and i % 100 == 0:
            print(f"  Comparing {i}/{total}...", end='\r')

        src = source_files[rel_path]
        dst = dest_files[rel_path]

        differences = []

        # Check size
        if check_size and src['size'] != dst['size']:
            differences.append(f"size: {format_size(src['size'])} vs {format_size(dst['size'])}")

        # Check modification time
        if check_mtime and abs(src['mtime'] - dst['mtime']) > 1:  # 1 second tolerance
            src_time = datetime.fromtimestamp(src['mtime']).strftime('%Y-%m-%d %H:%M:%S')
            dst_time = datetime.fromtimestamp(dst['mtime']).strftime('%Y-%m-%d %H:%M:%S')
            differences.append(f"mtime: {src_time} vs {dst_time}")

        # Check content hash (expensive, only if sizes match or forced)
        if check_content and (src['size'] == dst['size'] or not check_size):
            src_hash = get_file_hash(src['path'])
            dst_hash = get_file_hash(dst['path'])
            if src_hash and dst_hash and src_hash != dst_hash:
                differences.append("content differs")

        if differences:
            results['different'].append({
                'path': rel_path,
                'source_size': src['size'],
                'dest_size': dst['size'],
                'differences': differences,
                'source_path': src['path'],
                'dest_path': dst['path']
            })
        else:
            results['identical'].append(rel_path)

    if total > 100:
        print(f"  Compared {total} common files.          ")

    return results


def print_report(results: Dict, verbose: bool = False) -> None:
    """Print comparison report."""
    missing = results['missing_in_dest']
    extra = results['extra_in_dest']
    different = results['different']
    identical = results['identical']

    total_missing_size = sum(f['size'] for f in missing)
    total_extra_size = sum(f['size'] for f in extra)

    print(f"\n{'=' * 70}")
    print("DIRECTORY COMPARISON REPORT")
    print(f"{'=' * 70}")
    print(f"Missing in destination:  {len(missing):>6} files ({format_size(total_missing_size)})")
    print(f"Extra in destination:    {len(extra):>6} files ({format_size(total_extra_size)})")
    print(f"Different:               {len(different):>6} files")
    print(f"Identical:               {len(identical):>6} files")
    print(f"{'=' * 70}\n")

    # Show details
    if missing:
        print("MISSING IN DESTINATION:")
        print("-" * 70)
        for f in missing[:20]:  # Limit output
            print(f"  [{format_size(f['size']):>10}] {f['path']}")
        if len(missing) > 20:
            print(f"  ... and {len(missing) - 20} more files")
        print()

    if extra:
        print("EXTRA IN DESTINATION:")
        print("-" * 70)
        for f in extra[:20]:
            print(f"  [{format_size(f['size']):>10}] {f['path']}")
        if len(extra) > 20:
            print(f"  ... and {len(extra) - 20} more files")
        print()

    if different:
        print("DIFFERENT FILES:")
        print("-" * 70)
        for f in different[:20]:
            print(f"  {f['path']}")
            for diff in f['differences']:
                print(f"    - {diff}")
        if len(different) > 20:
            print(f"  ... and {len(different) - 20} more files")
        print()


def sync_directories(
    results: Dict,
    source_root: str,
    dest_root: str,
    delete_extra: bool = False,
    dry_run: bool = True
) -> Dict:
    """Sync destination to match source."""
    stats = {
        'copied': 0,
        'updated': 0,
        'deleted': 0,
        'errors': 0
    }

    # Copy missing files
    for f in results['missing_in_dest']:
        src_path = f['source_path']
        dst_path = os.path.join(dest_root, f['path'])

        if dry_run:
            print(f"[DRY RUN] Would copy: {f['path']}")
        else:
            try:
                os.makedirs(os.path.dirname(dst_path), exist_ok=True)
                shutil.copy2(src_path, dst_path)
                print(f"[COPIED] {f['path']}")
                stats['copied'] += 1
            except OSError as e:
                print(f"[ERROR] Cannot copy {f['path']}: {e}")
                stats['errors'] += 1

    # Update different files
    for f in results['different']:
        src_path = f['source_path']
        dst_path = f['dest_path']

        if dry_run:
            print(f"[DRY RUN] Would update: {f['path']}")
        else:
            try:
                shutil.copy2(src_path, dst_path)
                print(f"[UPDATED] {f['path']}")
                stats['updated'] += 1
            except OSError as e:
                print(f"[ERROR] Cannot update {f['path']}: {e}")
                stats['errors'] += 1

    # Delete extra files (if requested)
    if delete_extra:
        for f in results['extra_in_dest']:
            dst_path = f['dest_path']

            if dry_run:
                print(f"[DRY RUN] Would delete: {f['path']}")
            else:
                try:
                    os.remove(dst_path)
                    print(f"[DELETED] {f['path']}")
                    stats['deleted'] += 1
                except OSError as e:
                    print(f"[ERROR] Cannot delete {f['path']}: {e}")
                    stats['errors'] += 1

    return stats


def export_report(results: Dict, source: str, dest: str, output_file: str) -> None:
    """Export comparison report to JSON."""
    report = {
        'scan_date': datetime.now().isoformat(),
        'source': source,
        'destination': dest,
        'summary': {
            'missing_in_dest': len(results['missing_in_dest']),
            'extra_in_dest': len(results['extra_in_dest']),
            'different': len(results['different']),
            'identical': len(results['identical'])
        },
        'missing_in_dest': results['missing_in_dest'],
        'extra_in_dest': results['extra_in_dest'],
        'different': results['different']
    }

    # Remove full paths for cleaner export
    for category in ['missing_in_dest', 'extra_in_dest', 'different']:
        for item in report[category]:
            item.pop('source_path', None)
            item.pop('dest_path', None)

    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=2)

    print(f"[SUCCESS] Report exported to: {output_file}")


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("source", help="Source directory (reference)")
    parser.add_argument("destination", help="Destination directory (to compare/sync)")

    parser.add_argument("-n", "--dry-run", action="store_true", default=True,
                        help="Preview changes without executing (default: True)")
    parser.add_argument("-x", "--execute", action="store_true",
                        help="Execute changes (disables dry-run)")

    compare = parser.add_argument_group("Comparison options")
    compare.add_argument("--check-content", action="store_true",
                         help="Compare file contents using hash (slower)")
    compare.add_argument("--check-mtime", action="store_true",
                         help="Compare modification times")
    compare.add_argument("--no-check-size", action="store_true",
                         help="Don't compare file sizes")

    sync = parser.add_argument_group("Sync options")
    sync.add_argument("--sync", action="store_true",
                      help="Sync destination to match source")
    sync.add_argument("--delete-extra", action="store_true",
                      help="Delete files in destination that don't exist in source")

    parser.add_argument("--export", metavar="FILE",
                        help="Export report to JSON file")

    return parser.parse_args()


def main() -> None:
    """Main entry point."""
    args = parse_args()
    dry_run = not args.execute

    if not os.path.isdir(args.source):
        print(f"[ERROR] Source is not a directory: {args.source}")
        sys.exit(1)

    if not os.path.isdir(args.destination):
        print(f"[ERROR] Destination is not a directory: {args.destination}")
        sys.exit(1)

    print(f"Source:      {args.source}")
    print(f"Destination: {args.destination}")
    print()

    # Scan directories
    print("Scanning source directory...")
    source_files = scan_directory(args.source)
    print(f"  Found {len(source_files)} files")

    print("Scanning destination directory...")
    dest_files = scan_directory(args.destination)
    print(f"  Found {len(dest_files)} files")

    # Compare
    print("\nComparing directories...")
    results = compare_directories(
        source_files,
        dest_files,
        check_content=args.check_content,
        check_size=not args.no_check_size,
        check_mtime=args.check_mtime
    )

    # Print report
    print_report(results)

    # Sync if requested
    if args.sync:
        has_changes = (
            results['missing_in_dest'] or
            results['different'] or
            (args.delete_extra and results['extra_in_dest'])
        )

        if not has_changes:
            print("Directories are already in sync.")
        else:
            if dry_run:
                print("!!! DRY RUN MODE - NO CHANGES WILL BE MADE !!!\n")

            stats = sync_directories(
                results,
                args.source,
                args.destination,
                delete_extra=args.delete_extra,
                dry_run=dry_run
            )

            if not dry_run:
                print(f"\n{'=' * 40}")
                print("SYNC SUMMARY")
                print(f"{'=' * 40}")
                print(f"Files copied:  {stats['copied']}")
                print(f"Files updated: {stats['updated']}")
                if args.delete_extra:
                    print(f"Files deleted: {stats['deleted']}")
                if stats['errors']:
                    print(f"Errors:        {stats['errors']}")

    # Export if requested
    if args.export:
        export_report(results, args.source, args.destination, args.export)


if __name__ == "__main__":
    main()
