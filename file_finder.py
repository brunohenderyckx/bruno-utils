#!/usr/bin/env python3
"""
file_finder.py - Find files with specific extensions in nested folders.

Recursively searches directories for files matching given extensions.

Usage:
    python file_finder.py <target_path> --extensions .py
    python file_finder.py <target_path> --extensions .py .js .ts
    python file_finder.py <target_path> -e .mp3 .flac --export results.json
    python file_finder.py <target_path> -e .py --count-only
"""

import argparse
import json
import os
import sys
from datetime import datetime
from typing import List, Optional, Tuple


def format_size(size_bytes: int) -> str:
    """Convert bytes to human-readable format."""
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} PB"


def find_files_by_extension(
    root_path: str,
    extensions: List[str],
    exclude_dirs: Optional[List[str]] = None
) -> List[Tuple[str, int, float]]:
    """
    Find files matching specified extensions.
    Returns list of (filepath, size, mtime) tuples.
    """
    found_files = []
    exclude_dirs = exclude_dirs or []

    # Normalize extensions (ensure they start with a dot)
    extensions = [ext.lower() if ext.startswith('.') else f'.{ext.lower()}'
                  for ext in extensions]

    for dirpath, dirnames, filenames in os.walk(root_path):
        # Exclude specified directories
        dirnames[:] = [d for d in dirnames if d not in exclude_dirs]

        for filename in filenames:
            _, ext = os.path.splitext(filename)
            if ext.lower() in extensions:
                filepath = os.path.join(dirpath, filename)
                try:
                    stat = os.stat(filepath)
                    found_files.append((filepath, stat.st_size, stat.st_mtime))
                except (OSError, IOError):
                    continue

    # Sort by path
    found_files.sort(key=lambda x: x[0].lower())

    return found_files


def get_extension_breakdown(files: List[Tuple[str, int, float]]) -> dict:
    """Get count and size breakdown by file extension."""
    breakdown = {}

    for filepath, size, _ in files:
        _, ext = os.path.splitext(filepath)
        ext = ext.lower()

        if ext not in breakdown:
            breakdown[ext] = {"count": 0, "total_size": 0}

        breakdown[ext]["count"] += 1
        breakdown[ext]["total_size"] += size

    return dict(sorted(breakdown.items(), key=lambda x: x[1]["count"], reverse=True))


def get_folder_breakdown(files: List[Tuple[str, int, float]], root_path: str) -> dict:
    """Get count breakdown by folder."""
    breakdown = {}

    for filepath, size, _ in files:
        folder = os.path.dirname(filepath)
        rel_folder = os.path.relpath(folder, root_path)
        if rel_folder == '.':
            rel_folder = '(root)'

        if rel_folder not in breakdown:
            breakdown[rel_folder] = {"count": 0, "total_size": 0}

        breakdown[rel_folder]["count"] += 1
        breakdown[rel_folder]["total_size"] += size

    return dict(sorted(breakdown.items(), key=lambda x: x[1]["count"], reverse=True))


def print_results(
    files: List[Tuple[str, int, float]],
    root_path: str,
    show_breakdown: bool = True,
    relative_paths: bool = False
) -> None:
    """Print the results in a formatted table."""
    total_size = sum(f[1] for f in files)

    print(f"\n{'=' * 80}")
    print(f"FILE FINDER RESULTS")
    print(f"{'=' * 80}")
    print(f"Files found: {len(files)}")
    print(f"Total size: {format_size(total_size)}")
    print(f"{'=' * 80}\n")

    # Print file list
    print(f"{'Size':>12}  {'Modified':>12}  Path")
    print(f"{'-' * 12}  {'-' * 12}  {'-' * 50}")

    for filepath, size, mtime in files:
        modified = datetime.fromtimestamp(mtime).strftime('%Y-%m-%d')
        display_path = os.path.relpath(filepath, root_path) if relative_paths else filepath
        print(f"{format_size(size):>12}  {modified:>12}  {display_path}")

    # Print breakdowns
    if show_breakdown and files:
        # Extension breakdown
        ext_breakdown = get_extension_breakdown(files)
        print(f"\n{'=' * 80}")
        print("BREAKDOWN BY EXTENSION")
        print(f"{'=' * 80}")
        print(f"{'Extension':<15} {'Count':>8} {'Total Size':>15}")
        print(f"{'-' * 15} {'-' * 8} {'-' * 15}")

        for ext, data in ext_breakdown.items():
            print(f"{ext:<15} {data['count']:>8} {format_size(data['total_size']):>15}")

        # Folder breakdown
        folder_breakdown = get_folder_breakdown(files, root_path)
        if len(folder_breakdown) > 1:
            print(f"\n{'=' * 80}")
            print("BREAKDOWN BY FOLDER")
            print(f"{'=' * 80}")
            print(f"{'Folder':<50} {'Count':>8}")
            print(f"{'-' * 50} {'-' * 8}")

            for folder, data in list(folder_breakdown.items())[:20]:
                display_folder = folder[:47] + '...' if len(folder) > 50 else folder
                print(f"{display_folder:<50} {data['count']:>8}")


def print_count_only(files: List[Tuple[str, int, float]]) -> None:
    """Print just the count summary."""
    total_size = sum(f[1] for f in files)
    breakdown = get_extension_breakdown(files)

    print(f"\nFiles found: {len(files)}")
    print(f"Total size: {format_size(total_size)}")

    if len(breakdown) > 1:
        print("\nBy extension:")
        for ext, data in breakdown.items():
            print(f"  {ext}: {data['count']} files ({format_size(data['total_size'])})")


def export_report(
    files: List[Tuple[str, int, float]],
    output_file: str,
    root_path: str,
    extensions: List[str]
) -> None:
    """Export report to JSON file."""
    report = {
        "scan_date": datetime.now().isoformat(),
        "root_path": root_path,
        "extensions": extensions,
        "total_files": len(files),
        "total_size_bytes": sum(f[1] for f in files),
        "total_size_human": format_size(sum(f[1] for f in files)),
        "extension_breakdown": {},
        "folder_breakdown": {},
        "files": []
    }

    # Add extension breakdown
    ext_breakdown = get_extension_breakdown(files)
    for ext, data in ext_breakdown.items():
        report["extension_breakdown"][ext] = {
            "count": data["count"],
            "total_size_bytes": data["total_size"],
            "total_size_human": format_size(data["total_size"])
        }

    # Add folder breakdown
    folder_breakdown = get_folder_breakdown(files, root_path)
    for folder, data in folder_breakdown.items():
        report["folder_breakdown"][folder] = {
            "count": data["count"],
            "total_size_bytes": data["total_size"],
            "total_size_human": format_size(data["total_size"])
        }

    # Add file list
    for filepath, size, mtime in files:
        report["files"].append({
            "path": filepath,
            "relative_path": os.path.relpath(filepath, root_path),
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
    parser.add_argument("--extensions", "-e", nargs="+", required=True, metavar="EXT",
                        help="Extensions to search for (e.g., .py .js .txt)")
    parser.add_argument("--exclude-dirs", "-x", nargs="+", metavar="DIR",
                        default=['.git', '__pycache__', 'node_modules', '.venv', 'venv'],
                        help="Directories to exclude (default: .git __pycache__ node_modules .venv venv)")
    parser.add_argument("--no-exclude", action="store_true",
                        help="Don't exclude any directories")
    parser.add_argument("--relative", "-r", action="store_true",
                        help="Show relative paths instead of absolute")
    parser.add_argument("--count-only", "-c", action="store_true",
                        help="Only show count summary, not individual files")
    parser.add_argument("--no-breakdown", action="store_true",
                        help="Skip extension/folder breakdown")
    parser.add_argument("--export", metavar="FILE",
                        help="Export report to JSON file")
    return parser.parse_args()


def main() -> None:
    """Main entry point."""
    args = parse_args()

    if not os.path.isdir(args.path):
        print(f"[ERROR] Not a directory: {args.path}")
        sys.exit(1)

    # Determine excluded directories
    exclude_dirs = [] if args.no_exclude else args.exclude_dirs

    print(f"Searching for: {', '.join(args.extensions)}")
    print(f"In: {args.path}")
    if exclude_dirs:
        print(f"Excluding: {', '.join(exclude_dirs)}")

    # Find files
    found_files = find_files_by_extension(args.path, args.extensions, exclude_dirs)

    if not found_files:
        print(f"\nNo files found with extensions: {', '.join(args.extensions)}")
        return

    # Display results
    if args.count_only:
        print_count_only(found_files)
    else:
        print_results(
            found_files,
            args.path,
            show_breakdown=not args.no_breakdown,
            relative_paths=args.relative
        )

    # Export if requested
    if args.export:
        export_report(found_files, args.export, args.path, args.extensions)


if __name__ == "__main__":
    main()
