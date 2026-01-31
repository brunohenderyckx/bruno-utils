#!/usr/bin/env python3
"""
large_file_finder.py - Find files exceeding a size threshold.

Useful for identifying disk space hogs. Can filter by extension and export results.

Usage:
    python large_file_finder.py <target_path>
    python large_file_finder.py <target_path> --min-size 100MB
    python large_file_finder.py <target_path> --min-size 1GB --extensions .iso .zip
    python large_file_finder.py <target_path> --top 20 --export report.json
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime
from typing import List, Optional, Tuple


def parse_size(size_str: str) -> int:
    """
    Parse human-readable size string to bytes.
    Supports: B, KB, MB, GB, TB (case-insensitive)
    Examples: "100MB", "1.5GB", "500"
    """
    size_str = size_str.strip().upper()

    # Match number and optional unit
    match = re.match(r'^(\d+(?:\.\d+)?)\s*(B|KB|MB|GB|TB)?$', size_str)
    if not match:
        raise ValueError(f"Invalid size format: {size_str}")

    number = float(match.group(1))
    unit = match.group(2) or 'B'

    multipliers = {
        'B': 1,
        'KB': 1024,
        'MB': 1024 ** 2,
        'GB': 1024 ** 3,
        'TB': 1024 ** 4
    }

    return int(number * multipliers[unit])


def format_size(size_bytes: int) -> str:
    """Convert bytes to human-readable format."""
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} PB"


def find_large_files(
    root_path: str,
    min_size: int,
    extensions: Optional[List[str]] = None
) -> List[Tuple[str, int, float]]:
    """
    Find files larger than min_size bytes.
    Returns list of (filepath, size, mtime) tuples.
    """
    large_files = []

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
            try:
                stat = os.stat(filepath)
                if stat.st_size >= min_size:
                    large_files.append((filepath, stat.st_size, stat.st_mtime))
            except (OSError, IOError):
                continue

    # Sort by size descending
    large_files.sort(key=lambda x: x[1], reverse=True)

    return large_files


def get_extension_breakdown(files: List[Tuple[str, int, float]]) -> dict:
    """Get size breakdown by file extension."""
    breakdown = {}

    for filepath, size, _ in files:
        _, ext = os.path.splitext(filepath)
        ext = ext.lower() if ext else "(no extension)"

        if ext not in breakdown:
            breakdown[ext] = {"count": 0, "total_size": 0}

        breakdown[ext]["count"] += 1
        breakdown[ext]["total_size"] += size

    # Sort by total size
    return dict(sorted(breakdown.items(), key=lambda x: x[1]["total_size"], reverse=True))


def print_results(
    files: List[Tuple[str, int, float]],
    top_n: Optional[int] = None,
    show_breakdown: bool = True
) -> None:
    """Print the results in a formatted table."""
    display_files = files[:top_n] if top_n else files
    total_size = sum(f[1] for f in files)

    print(f"\n{'=' * 80}")
    print(f"LARGE FILES REPORT")
    print(f"{'=' * 80}")
    print(f"Total files found: {len(files)}")
    print(f"Total size: {format_size(total_size)}")
    if top_n and len(files) > top_n:
        print(f"Showing top {top_n} files")
    print(f"{'=' * 80}\n")

    # Print file list
    print(f"{'Size':>12}  {'Modified':>12}  Path")
    print(f"{'-' * 12}  {'-' * 12}  {'-' * 50}")

    for filepath, size, mtime in display_files:
        modified = datetime.fromtimestamp(mtime).strftime('%Y-%m-%d')
        print(f"{format_size(size):>12}  {modified:>12}  {filepath}")

    # Print extension breakdown
    if show_breakdown and files:
        breakdown = get_extension_breakdown(files)
        print(f"\n{'=' * 80}")
        print("BREAKDOWN BY EXTENSION")
        print(f"{'=' * 80}")
        print(f"{'Extension':<15} {'Count':>8} {'Total Size':>15}")
        print(f"{'-' * 15} {'-' * 8} {'-' * 15}")

        for ext, data in list(breakdown.items())[:15]:  # Top 15 extensions
            print(f"{ext:<15} {data['count']:>8} {format_size(data['total_size']):>15}")


def export_report(
    files: List[Tuple[str, int, float]],
    output_file: str,
    min_size: int
) -> None:
    """Export report to JSON file."""
    report = {
        "scan_date": datetime.now().isoformat(),
        "min_size_bytes": min_size,
        "min_size_human": format_size(min_size),
        "total_files": len(files),
        "total_size_bytes": sum(f[1] for f in files),
        "total_size_human": format_size(sum(f[1] for f in files)),
        "extension_breakdown": {},
        "files": []
    }

    # Add extension breakdown
    breakdown = get_extension_breakdown(files)
    for ext, data in breakdown.items():
        report["extension_breakdown"][ext] = {
            "count": data["count"],
            "total_size_bytes": data["total_size"],
            "total_size_human": format_size(data["total_size"])
        }

    # Add file list
    for filepath, size, mtime in files:
        report["files"].append({
            "path": filepath,
            "size_bytes": size,
            "size_human": format_size(size),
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
    parser.add_argument("--min-size", "-s", default="100MB",
                        help="Minimum file size (e.g., 100MB, 1GB) (default: 100MB)")
    parser.add_argument("--extensions", "-e", nargs="+", metavar="EXT",
                        help="Filter by extensions (e.g., .iso .zip .mp4)")
    parser.add_argument("--top", "-t", type=int, metavar="N",
                        help="Show only top N largest files")
    parser.add_argument("--no-breakdown", action="store_true",
                        help="Skip extension breakdown")
    parser.add_argument("--export", metavar="FILE",
                        help="Export report to JSON file")
    return parser.parse_args()


def main() -> None:
    """Main entry point."""
    args = parse_args()

    if not os.path.isdir(args.path):
        print(f"[ERROR] Not a directory: {args.path}")
        sys.exit(1)

    # Parse minimum size
    try:
        min_size = parse_size(args.min_size)
    except ValueError as e:
        print(f"[ERROR] {e}")
        sys.exit(1)

    print(f"Scanning for files >= {format_size(min_size)}: {args.path}")
    if args.extensions:
        print(f"  Filtering extensions: {', '.join(args.extensions)}")

    # Find large files
    large_files = find_large_files(args.path, min_size, args.extensions)

    if not large_files:
        print(f"\nNo files found >= {format_size(min_size)}")
        return

    # Display results
    print_results(
        large_files,
        top_n=args.top,
        show_breakdown=not args.no_breakdown
    )

    # Export if requested
    if args.export:
        export_report(large_files, args.export, min_size)


if __name__ == "__main__":
    main()
