#!/usr/bin/env python3
"""
download_sorter.py - Automatically sort downloads folder by file type.

Organizes files into category folders (Images, Documents, Videos, etc.)
based on file extension. Customizable category mappings.

Usage:
    python download_sorter.py ~/Downloads
    python download_sorter.py ~/Downloads --execute
    python download_sorter.py ~/Downloads --organize-in-place
    python download_sorter.py ~/Downloads --organize-to ~/Sorted
"""

import argparse
import os
import shutil
import sys
from datetime import datetime
from typing import Dict, List, Optional, Tuple


# Default category mappings
DEFAULT_CATEGORIES: Dict[str, List[str]] = {
    'Images': [
        '.jpg', '.jpeg', '.png', '.gif', '.bmp', '.svg', '.webp',
        '.ico', '.tif', '.tiff', '.heic', '.heif', '.raw', '.psd', '.ai'
    ],
    'Documents': [
        '.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx',
        '.odt', '.ods', '.odp', '.txt', '.rtf', '.csv', '.epub', '.mobi'
    ],
    'Videos': [
        '.mp4', '.mkv', '.avi', '.mov', '.wmv', '.flv', '.webm',
        '.m4v', '.mpg', '.mpeg', '.3gp', '.vob'
    ],
    'Audio': [
        '.mp3', '.wav', '.flac', '.aac', '.ogg', '.wma', '.m4a',
        '.opus', '.aiff', '.mid', '.midi'
    ],
    'Archives': [
        '.zip', '.rar', '.7z', '.tar', '.gz', '.bz2', '.xz',
        '.iso', '.dmg', '.pkg'
    ],
    'Code': [
        '.py', '.js', '.ts', '.html', '.css', '.json', '.xml',
        '.java', '.c', '.cpp', '.h', '.hpp', '.cs', '.go', '.rs',
        '.rb', '.php', '.swift', '.kt', '.sql', '.sh', '.bash',
        '.yaml', '.yml', '.toml', '.ini', '.cfg', '.md', '.rst'
    ],
    'Executables': [
        '.exe', '.msi', '.app', '.deb', '.rpm', '.apk', '.bat', '.cmd'
    ],
    'Fonts': [
        '.ttf', '.otf', '.woff', '.woff2', '.eot', '.fon'
    ],
    'Data': [
        '.db', '.sqlite', '.sqlite3', '.mdb', '.accdb', '.pickle', '.pkl'
    ],
    'Torrents': [
        '.torrent', '.magnet'
    ]
}


def build_extension_map(categories: Dict[str, List[str]]) -> Dict[str, str]:
    """Build reverse mapping from extension to category."""
    ext_map = {}
    for category, extensions in categories.items():
        for ext in extensions:
            ext_map[ext.lower()] = category
    return ext_map


def get_category(filename: str, ext_map: Dict[str, str], default: str = 'Other') -> str:
    """Get category for a file based on extension."""
    _, ext = os.path.splitext(filename)
    return ext_map.get(ext.lower(), default)


def scan_files(
    source_path: str,
    recursive: bool = False
) -> List[Dict]:
    """Scan directory for files to sort."""
    files = []

    if recursive:
        for dirpath, _, filenames in os.walk(source_path):
            # Skip category subdirectories if organizing in place
            for filename in filenames:
                filepath = os.path.join(dirpath, filename)
                try:
                    size = os.path.getsize(filepath)
                    files.append({
                        'path': filepath,
                        'filename': filename,
                        'size': size,
                        'rel_dir': os.path.relpath(dirpath, source_path)
                    })
                except OSError:
                    continue
    else:
        for item in os.listdir(source_path):
            filepath = os.path.join(source_path, item)
            if os.path.isfile(filepath):
                try:
                    size = os.path.getsize(filepath)
                    files.append({
                        'path': filepath,
                        'filename': item,
                        'size': size,
                        'rel_dir': '.'
                    })
                except OSError:
                    continue

    return files


def analyze_files(
    files: List[Dict],
    ext_map: Dict[str, str]
) -> Dict[str, List[Dict]]:
    """Categorize files by type."""
    categorized = {}

    for file_info in files:
        category = get_category(file_info['filename'], ext_map)
        if category not in categorized:
            categorized[category] = []
        categorized[category].append(file_info)

    return categorized


def format_size(size_bytes: int) -> str:
    """Convert bytes to human-readable format."""
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} PB"


def print_analysis(categorized: Dict[str, List[Dict]]) -> None:
    """Print analysis of files by category."""
    print(f"\n{'=' * 60}")
    print("FILE ANALYSIS BY CATEGORY")
    print(f"{'=' * 60}")

    total_files = 0
    total_size = 0

    # Sort categories by file count
    sorted_cats = sorted(categorized.items(), key=lambda x: len(x[1]), reverse=True)

    print(f"{'Category':<15} {'Files':>8} {'Size':>12}")
    print(f"{'-' * 15} {'-' * 8} {'-' * 12}")

    for category, files in sorted_cats:
        count = len(files)
        size = sum(f['size'] for f in files)
        total_files += count
        total_size += size
        print(f"{category:<15} {count:>8} {format_size(size):>12}")

    print(f"{'-' * 15} {'-' * 8} {'-' * 12}")
    print(f"{'TOTAL':<15} {total_files:>8} {format_size(total_size):>12}")
    print()


def sort_files(
    categorized: Dict[str, List[Dict]],
    dest_path: str,
    move: bool = True,
    dry_run: bool = True
) -> Dict:
    """Sort files into category folders."""
    stats = {
        'total': sum(len(files) for files in categorized.values()),
        'processed': 0,
        'skipped': 0,
        'errors': 0
    }

    for category, files in categorized.items():
        category_dir = os.path.join(dest_path, category)

        for file_info in files:
            src = file_info['path']
            dst = os.path.join(category_dir, file_info['filename'])

            # Skip if source equals destination
            if os.path.normpath(src) == os.path.normpath(dst):
                stats['skipped'] += 1
                continue

            # Handle name collisions
            if os.path.exists(dst):
                base, ext = os.path.splitext(dst)
                counter = 1
                while os.path.exists(dst):
                    dst = f"{base}_{counter}{ext}"
                    counter += 1

            action = "move" if move else "copy"
            rel_dst = os.path.relpath(dst, dest_path)

            if dry_run:
                print(f"[DRY RUN] Would {action}: {file_info['filename']} -> {rel_dst}")
            else:
                try:
                    os.makedirs(category_dir, exist_ok=True)
                    if move:
                        shutil.move(src, dst)
                    else:
                        shutil.copy2(src, dst)
                    print(f"[{'MOVED' if move else 'COPIED'}] {file_info['filename']} -> {rel_dst}")
                    stats['processed'] += 1
                except OSError as e:
                    print(f"[ERROR] {file_info['filename']}: {e}")
                    stats['errors'] += 1

    return stats


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("path", help="Directory to sort (e.g., ~/Downloads)")

    parser.add_argument("-n", "--dry-run", action="store_true", default=True,
                        help="Preview changes without executing (default: True)")
    parser.add_argument("-x", "--execute", action="store_true",
                        help="Execute changes (disables dry-run)")

    dest = parser.add_mutually_exclusive_group()
    dest.add_argument("--organize-in-place", action="store_true",
                      help="Create category folders within source directory")
    dest.add_argument("--organize-to", metavar="DIR",
                      help="Sort files into specified directory")

    parser.add_argument("--copy", action="store_true",
                        help="Copy files instead of moving")
    parser.add_argument("-r", "--recursive", action="store_true",
                        help="Process subdirectories")
    parser.add_argument("--analysis-only", action="store_true",
                        help="Only show analysis, don't sort")

    # Category customization
    parser.add_argument("--skip-category", action="append", default=[],
                        metavar="CAT",
                        help="Skip category (can use multiple times)")
    parser.add_argument("--only-category", action="append", default=[],
                        metavar="CAT",
                        help="Only process these categories")

    return parser.parse_args()


def main() -> None:
    """Main entry point."""
    args = parse_args()
    dry_run = not args.execute

    if not os.path.isdir(args.path):
        print(f"[ERROR] Not a directory: {args.path}")
        sys.exit(1)

    # Determine destination
    if args.organize_to:
        dest_path = args.organize_to
    elif args.organize_in_place:
        dest_path = args.path
    else:
        dest_path = args.path  # Default to in-place

    # Build category map
    categories = DEFAULT_CATEGORIES.copy()

    # Filter categories if requested
    if args.only_category:
        categories = {k: v for k, v in categories.items()
                      if k in args.only_category}
    if args.skip_category:
        categories = {k: v for k, v in categories.items()
                      if k not in args.skip_category}

    ext_map = build_extension_map(categories)

    print(f"Source:      {args.path}")
    print(f"Destination: {dest_path}")
    print()

    # Scan files
    print("Scanning files...")
    files = scan_files(args.path, args.recursive)

    if not files:
        print("No files found.")
        return

    print(f"Found {len(files)} files")

    # Categorize files
    categorized = analyze_files(files, ext_map)

    # Print analysis
    print_analysis(categorized)

    # Sort files
    if args.analysis_only:
        return

    # Filter out 'Other' if organizing in place to avoid moving unknowns
    if args.organize_in_place and 'Other' in categorized:
        other_count = len(categorized['Other'])
        if other_count > 0:
            print(f"[NOTE] Skipping {other_count} uncategorized files")
            del categorized['Other']

    if not any(categorized.values()):
        print("No files to sort.")
        return

    if dry_run:
        print("!!! DRY RUN MODE - NO CHANGES WILL BE MADE !!!\n")

    stats = sort_files(
        categorized,
        dest_path,
        move=not args.copy,
        dry_run=dry_run
    )

    # Print summary
    print(f"\n{'=' * 40}")
    print("SUMMARY")
    print(f"{'=' * 40}")
    print(f"Files to process: {stats['total']}")
    if not dry_run:
        print(f"Files sorted:     {stats['processed']}")
        print(f"Skipped:          {stats['skipped']}")
        if stats['errors']:
            print(f"Errors:           {stats['errors']}")


if __name__ == "__main__":
    main()
