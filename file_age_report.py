#!/usr/bin/env python3
"""
file_age_report.py - Find files by age (older or newer than a threshold).

Useful for finding stale files to archive or recent files to review.
Can filter by extension and optionally delete/move old files.

Usage:
    python file_age_report.py <target_path> --older-than 365
    python file_age_report.py <target_path> --newer-than 7
    python file_age_report.py <target_path> --older-than 180 --move-to ./archive
    python file_age_report.py <target_path> --older-than 90 --delete --execute
"""

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timedelta
from typing import List, Optional, Tuple


def format_size(size_bytes: int) -> str:
    """Convert bytes to human-readable format."""
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} PB"


def format_age(days: int) -> str:
    """Convert days to human-readable age string."""
    if days < 1:
        return "today"
    elif days == 1:
        return "1 day"
    elif days < 30:
        return f"{days} days"
    elif days < 365:
        months = days // 30
        return f"{months} month{'s' if months > 1 else ''}"
    else:
        years = days // 365
        return f"{years} year{'s' if years > 1 else ''}"


def get_file_age_days(filepath: str, use_created: bool = False) -> Optional[int]:
    """
    Get file age in days.
    Uses modification time by default, or creation time if specified.
    """
    try:
        stat = os.stat(filepath)
        if use_created:
            # st_birthtime on macOS, st_ctime on Windows (creation time)
            # On Linux, st_ctime is inode change time, not creation
            timestamp = getattr(stat, 'st_birthtime', stat.st_ctime)
        else:
            timestamp = stat.st_mtime

        file_date = datetime.fromtimestamp(timestamp)
        age = datetime.now() - file_date
        return age.days
    except (OSError, IOError):
        return None


def find_files_by_age(
    root_path: str,
    older_than: Optional[int] = None,
    newer_than: Optional[int] = None,
    extensions: Optional[List[str]] = None,
    use_created: bool = False
) -> List[Tuple[str, int, int, float]]:
    """
    Find files matching age criteria.
    Returns list of (filepath, size, age_days, mtime) tuples.
    """
    if older_than is None and newer_than is None:
        raise ValueError("Must specify either --older-than or --newer-than")

    matching_files = []

    # Normalize extensions
    if extensions:
        extensions = [ext.lower() if ext.startswith('.') else f'.{ext.lower()}'
                      for ext in extensions]

    for dirpath, _, filenames in os.walk(root_path):
        for filename in filenames:
            # Filter by extension if specified
            if extensions:
                _, ext = os.path.splitext(filename)
                if ext.lower() not in extensions:
                    continue

            filepath = os.path.join(dirpath, filename)
            age_days = get_file_age_days(filepath, use_created)

            if age_days is None:
                continue

            # Check age criteria
            if older_than is not None and age_days < older_than:
                continue
            if newer_than is not None and age_days > newer_than:
                continue

            try:
                size = os.path.getsize(filepath)
                mtime = os.path.getmtime(filepath)
                matching_files.append((filepath, size, age_days, mtime))
            except (OSError, IOError):
                continue

    # Sort by age (oldest first for older_than, newest first for newer_than)
    if older_than is not None:
        matching_files.sort(key=lambda x: x[2], reverse=True)
    else:
        matching_files.sort(key=lambda x: x[2])

    return matching_files


def get_age_breakdown(files: List[Tuple[str, int, int, float]]) -> dict:
    """Get breakdown by age ranges."""
    ranges = [
        ("< 7 days", 0, 7),
        ("7-30 days", 7, 30),
        ("1-3 months", 30, 90),
        ("3-6 months", 90, 180),
        ("6-12 months", 180, 365),
        ("1-2 years", 365, 730),
        ("2-5 years", 730, 1825),
        ("> 5 years", 1825, float('inf'))
    ]

    breakdown = {}
    for label, _, _ in ranges:
        breakdown[label] = {"count": 0, "total_size": 0}

    for _, size, age_days, _ in files:
        for label, min_age, max_age in ranges:
            if min_age <= age_days < max_age:
                breakdown[label]["count"] += 1
                breakdown[label]["total_size"] += size
                break

    # Remove empty ranges
    return {k: v for k, v in breakdown.items() if v["count"] > 0}


def print_results(
    files: List[Tuple[str, int, int, float]],
    top_n: Optional[int] = None,
    show_breakdown: bool = True
) -> None:
    """Print the results in a formatted table."""
    display_files = files[:top_n] if top_n else files
    total_size = sum(f[1] for f in files)

    print(f"\n{'=' * 80}")
    print(f"FILE AGE REPORT")
    print(f"{'=' * 80}")
    print(f"Total files found: {len(files)}")
    print(f"Total size: {format_size(total_size)}")
    if top_n and len(files) > top_n:
        print(f"Showing top {top_n} files")
    print(f"{'=' * 80}\n")

    # Print file list
    print(f"{'Age':>12}  {'Size':>12}  {'Modified':>12}  Path")
    print(f"{'-' * 12}  {'-' * 12}  {'-' * 12}  {'-' * 40}")

    for filepath, size, age_days, mtime in display_files:
        modified = datetime.fromtimestamp(mtime).strftime('%Y-%m-%d')
        age_str = format_age(age_days)
        print(f"{age_str:>12}  {format_size(size):>12}  {modified:>12}  {filepath}")

    # Print age breakdown
    if show_breakdown and files:
        breakdown = get_age_breakdown(files)
        print(f"\n{'=' * 80}")
        print("BREAKDOWN BY AGE")
        print(f"{'=' * 80}")
        print(f"{'Age Range':<15} {'Count':>8} {'Total Size':>15}")
        print(f"{'-' * 15} {'-' * 8} {'-' * 15}")

        for label, data in breakdown.items():
            print(f"{label:<15} {data['count']:>8} {format_size(data['total_size']):>15}")


def handle_files(
    files: List[Tuple[str, int, int, float]],
    action: str,
    move_to: Optional[str] = None,
    dry_run: bool = True
) -> dict:
    """Handle files based on action (delete or move)."""
    stats = {
        "files_found": len(files),
        "files_processed": 0,
        "size_freed": 0,
        "errors": 0
    }

    for filepath, size, age_days, _ in files:
        if action == "delete":
            if dry_run:
                print(f"[DRY RUN] Would delete ({format_age(age_days)} old): {filepath}")
            else:
                try:
                    os.remove(filepath)
                    print(f"[DELETED] {filepath}")
                    stats["files_processed"] += 1
                    stats["size_freed"] += size
                except OSError as e:
                    print(f"[ERROR] Cannot delete {filepath}: {e}")
                    stats["errors"] += 1

        elif action == "move" and move_to:
            # Preserve relative structure
            rel_path = os.path.basename(filepath)
            dest_path = os.path.join(move_to, rel_path)

            # Handle collisions
            counter = 1
            base, ext = os.path.splitext(dest_path)
            while os.path.exists(dest_path):
                dest_path = f"{base}_{counter}{ext}"
                counter += 1

            if dry_run:
                print(f"[DRY RUN] Would move ({format_age(age_days)} old): {filepath}")
            else:
                try:
                    os.makedirs(move_to, exist_ok=True)
                    shutil.move(filepath, dest_path)
                    print(f"[MOVED] {filepath} -> {dest_path}")
                    stats["files_processed"] += 1
                    stats["size_freed"] += size
                except OSError as e:
                    print(f"[ERROR] Cannot move {filepath}: {e}")
                    stats["errors"] += 1

    return stats


def export_report(
    files: List[Tuple[str, int, int, float]],
    output_file: str
) -> None:
    """Export report to JSON file."""
    report = {
        "scan_date": datetime.now().isoformat(),
        "total_files": len(files),
        "total_size_bytes": sum(f[1] for f in files),
        "total_size_human": format_size(sum(f[1] for f in files)),
        "age_breakdown": {},
        "files": []
    }

    # Add age breakdown
    breakdown = get_age_breakdown(files)
    for label, data in breakdown.items():
        report["age_breakdown"][label] = {
            "count": data["count"],
            "total_size_bytes": data["total_size"],
            "total_size_human": format_size(data["total_size"])
        }

    # Add file list
    for filepath, size, age_days, mtime in files:
        report["files"].append({
            "path": filepath,
            "size_bytes": size,
            "size_human": format_size(size),
            "age_days": age_days,
            "age_human": format_age(age_days),
            "modified": datetime.fromtimestamp(mtime).isoformat()
        })

    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=2)

    print(f"\n[SUCCESS] Report exported to: {output_file}")


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("path", help="Target directory to scan")

    age_group = parser.add_mutually_exclusive_group(required=True)
    age_group.add_argument("--older-than", type=int, metavar="DAYS",
                           help="Find files older than N days")
    age_group.add_argument("--newer-than", type=int, metavar="DAYS",
                           help="Find files newer than N days")

    parser.add_argument("--extensions", "-e", nargs="+", metavar="EXT",
                        help="Filter by extensions (e.g., .log .tmp)")
    parser.add_argument("--use-created", action="store_true",
                        help="Use creation time instead of modification time")
    parser.add_argument("--top", "-t", type=int, metavar="N",
                        help="Show only top N files")
    parser.add_argument("--no-breakdown", action="store_true",
                        help="Skip age breakdown")

    action_group = parser.add_mutually_exclusive_group()
    action_group.add_argument("--delete", action="store_true",
                              help="Delete matching files")
    action_group.add_argument("--move-to", metavar="DIR",
                              help="Move matching files to directory")

    parser.add_argument("-n", "--dry-run", action="store_true", default=True,
                        help="Preview changes without executing (default: True)")
    parser.add_argument("-x", "--execute", action="store_true",
                        help="Execute changes (disables dry-run)")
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

    # Build description of search
    if args.older_than:
        desc = f"files older than {args.older_than} days"
    else:
        desc = f"files newer than {args.newer_than} days"

    print(f"Scanning for {desc}: {args.path}")
    if args.extensions:
        print(f"  Filtering extensions: {', '.join(args.extensions)}")

    # Find matching files
    matching_files = find_files_by_age(
        args.path,
        older_than=args.older_than,
        newer_than=args.newer_than,
        extensions=args.extensions,
        use_created=args.use_created
    )

    if not matching_files:
        print(f"\nNo {desc} found.")
        return

    # Print results
    print_results(
        matching_files,
        top_n=args.top,
        show_breakdown=not args.no_breakdown
    )

    # Handle delete/move actions
    if args.delete or args.move_to:
        action = "delete" if args.delete else "move"

        if dry_run:
            print(f"\n!!! DRY RUN MODE - NO CHANGES WILL BE MADE !!!\n")

        stats = handle_files(
            matching_files,
            action=action,
            move_to=args.move_to,
            dry_run=dry_run
        )

        if not dry_run:
            print(f"\n{'=' * 50}")
            print("ACTION SUMMARY")
            print(f"{'=' * 50}")
            print(f"Files processed: {stats['files_processed']}")
            print(f"Space freed: {format_size(stats['size_freed'])}")
            if stats['errors'] > 0:
                print(f"Errors: {stats['errors']}")

    # Export if requested
    if args.export:
        export_report(matching_files, args.export)


if __name__ == "__main__":
    main()
