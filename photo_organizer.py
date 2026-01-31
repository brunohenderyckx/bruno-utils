#!/usr/bin/env python3
"""
photo_organizer.py - Organize photos by date taken (EXIF data).

Reads EXIF metadata from images and organizes them into YYYY/MM or YYYY/MM/DD
folder structure. Falls back to file modification date if no EXIF data.

Requires: pip install Pillow

Usage:
    python photo_organizer.py <source_path> --organize-to ./Photos
    python photo_organizer.py <source_path> --organize-to ./Photos --format "{year}/{month:02d}/{day:02d}"
    python photo_organizer.py <source_path> --organize-to ./Photos --copy
    python photo_organizer.py <source_path> --rename --format "{year}{month:02d}{day:02d}_{original}"
"""

import argparse
import os
import re
import shutil
import sys
from datetime import datetime
from typing import Dict, List, Optional, Tuple

try:
    from PIL import Image
    from PIL.ExifTags import TAGS
    PILLOW_AVAILABLE = True
except ImportError:
    PILLOW_AVAILABLE = False


# Supported image extensions
IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.tif', '.tiff', '.heic', '.heif', '.webp', '.bmp', '.gif'}
RAW_EXTENSIONS = {'.raw', '.cr2', '.cr3', '.nef', '.arw', '.dng', '.orf', '.rw2'}


def get_exif_date(filepath: str) -> Optional[datetime]:
    """Extract date taken from EXIF data."""
    if not PILLOW_AVAILABLE:
        return None

    try:
        with Image.open(filepath) as img:
            exif_data = img._getexif()
            if not exif_data:
                return None

            # Look for DateTimeOriginal (36867) or DateTime (306)
            for tag_id, value in exif_data.items():
                tag = TAGS.get(tag_id, tag_id)
                if tag == 'DateTimeOriginal' or tag == 'DateTime':
                    # Format: "2024:01:15 14:30:00"
                    try:
                        return datetime.strptime(value, '%Y:%m:%d %H:%M:%S')
                    except ValueError:
                        continue

    except Exception:
        pass

    return None


def get_file_date(filepath: str) -> datetime:
    """Get file modification date as fallback."""
    try:
        mtime = os.path.getmtime(filepath)
        return datetime.fromtimestamp(mtime)
    except OSError:
        return datetime.now()


def parse_date_from_filename(filename: str) -> Optional[datetime]:
    """Try to extract date from filename patterns."""
    patterns = [
        # IMG_20240115_143000.jpg
        r'(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})',
        # 2024-01-15_14-30-00.jpg
        r'(\d{4})-(\d{2})-(\d{2})_(\d{2})-(\d{2})-(\d{2})',
        # 20240115_143000.jpg
        r'^(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})',
        # 2024-01-15.jpg
        r'(\d{4})-(\d{2})-(\d{2})',
        # 20240115.jpg
        r'^(\d{4})(\d{2})(\d{2})',
    ]

    for pattern in patterns:
        match = re.search(pattern, filename)
        if match:
            groups = match.groups()
            try:
                if len(groups) >= 6:
                    return datetime(
                        int(groups[0]), int(groups[1]), int(groups[2]),
                        int(groups[3]), int(groups[4]), int(groups[5])
                    )
                elif len(groups) >= 3:
                    return datetime(int(groups[0]), int(groups[1]), int(groups[2]))
            except ValueError:
                continue

    return None


def get_photo_date(filepath: str, use_filename: bool = True) -> Tuple[datetime, str]:
    """
    Get the best available date for a photo.
    Returns (datetime, source) where source is 'exif', 'filename', or 'file'.
    """
    # Try EXIF first
    exif_date = get_exif_date(filepath)
    if exif_date:
        return exif_date, 'exif'

    # Try filename patterns
    if use_filename:
        filename = os.path.basename(filepath)
        filename_date = parse_date_from_filename(filename)
        if filename_date:
            return filename_date, 'filename'

    # Fall back to file modification date
    return get_file_date(filepath), 'file'


def format_path(template: str, date: datetime, original_name: str, extension: str) -> str:
    """Format destination path using template."""
    replacements = {
        '{year}': str(date.year),
        '{month}': str(date.month),
        '{month:02d}': str(date.month).zfill(2),
        '{day}': str(date.day),
        '{day:02d}': str(date.day).zfill(2),
        '{hour}': str(date.hour),
        '{hour:02d}': str(date.hour).zfill(2),
        '{minute}': str(date.minute),
        '{minute:02d}': str(date.minute).zfill(2),
        '{second}': str(date.second),
        '{second:02d}': str(date.second).zfill(2),
        '{original}': os.path.splitext(original_name)[0],
        '{ext}': extension.lstrip('.'),
    }

    result = template
    for placeholder, value in replacements.items():
        result = result.replace(placeholder, value)

    # Add extension if not present
    if not result.lower().endswith(extension.lower()):
        result += extension

    return result


def scan_photos(root_path: str, recursive: bool = True, include_raw: bool = False) -> List[str]:
    """Find all image files in directory."""
    extensions = IMAGE_EXTENSIONS.copy()
    if include_raw:
        extensions.update(RAW_EXTENSIONS)

    photos = []

    if recursive:
        for dirpath, _, filenames in os.walk(root_path):
            for filename in filenames:
                _, ext = os.path.splitext(filename)
                if ext.lower() in extensions:
                    photos.append(os.path.join(dirpath, filename))
    else:
        for item in os.listdir(root_path):
            filepath = os.path.join(root_path, item)
            if os.path.isfile(filepath):
                _, ext = os.path.splitext(item)
                if ext.lower() in extensions:
                    photos.append(filepath)

    return sorted(photos)


def analyze_photos(files: List[str], use_filename: bool = True) -> List[Dict]:
    """Analyze photos and extract dates."""
    results = []

    for i, filepath in enumerate(files, 1):
        print(f"  Analyzing {i}/{len(files)}...", end='\r')

        date, source = get_photo_date(filepath, use_filename)
        _, ext = os.path.splitext(filepath)

        results.append({
            'path': filepath,
            'filename': os.path.basename(filepath),
            'extension': ext.lower(),
            'date': date,
            'date_source': source
        })

    print(f"  Analyzed {len(files)} files.          ")
    return results


def organize_photos(
    analyzed: List[Dict],
    dest_path: str,
    template: str,
    copy: bool = False,
    dry_run: bool = True
) -> Dict:
    """Organize photos into folder structure."""
    stats = {
        'total': len(analyzed),
        'processed': 0,
        'skipped': 0,
        'errors': 0,
        'by_source': {'exif': 0, 'filename': 0, 'file': 0}
    }

    for item in analyzed:
        # Generate destination path
        rel_path = format_path(template, item['date'], item['filename'], item['extension'])
        dest_file = os.path.join(dest_path, rel_path)

        # Handle collisions
        if os.path.exists(dest_file):
            # Add counter suffix
            base, ext = os.path.splitext(dest_file)
            counter = 1
            while os.path.exists(dest_file):
                dest_file = f"{base}_{counter}{ext}"
                counter += 1
            rel_path = os.path.relpath(dest_file, dest_path)

        if dry_run:
            action = "copy" if copy else "move"
            source_indicator = f"[{item['date_source']}]"
            print(f"[DRY RUN] Would {action} {source_indicator}: {item['filename']}")
            print(f"       -> {rel_path}")
        else:
            try:
                os.makedirs(os.path.dirname(dest_file), exist_ok=True)
                if copy:
                    shutil.copy2(item['path'], dest_file)
                    print(f"[COPIED] {item['filename']} -> {rel_path}")
                else:
                    shutil.move(item['path'], dest_file)
                    print(f"[MOVED] {item['filename']} -> {rel_path}")
                stats['processed'] += 1
                stats['by_source'][item['date_source']] += 1
            except OSError as e:
                print(f"[ERROR] {item['filename']}: {e}")
                stats['errors'] += 1

    return stats


def rename_photos(
    analyzed: List[Dict],
    template: str,
    dry_run: bool = True
) -> Dict:
    """Rename photos in place based on date."""
    stats = {
        'total': len(analyzed),
        'processed': 0,
        'skipped': 0,
        'errors': 0
    }

    for item in analyzed:
        # Generate new filename
        new_name = format_path(template, item['date'], item['filename'], item['extension'])
        new_name = os.path.basename(new_name)

        if new_name == item['filename']:
            stats['skipped'] += 1
            continue

        dirpath = os.path.dirname(item['path'])
        new_path = os.path.join(dirpath, new_name)

        # Handle collision
        if os.path.exists(new_path):
            base, ext = os.path.splitext(new_path)
            counter = 1
            while os.path.exists(new_path):
                new_path = f"{base}_{counter}{ext}"
                counter += 1
            new_name = os.path.basename(new_path)

        if dry_run:
            print(f"[DRY RUN] {item['filename']} -> {new_name}")
        else:
            try:
                os.rename(item['path'], new_path)
                print(f"[RENAMED] {item['filename']} -> {new_name}")
                stats['processed'] += 1
            except OSError as e:
                print(f"[ERROR] {item['filename']}: {e}")
                stats['errors'] += 1

    return stats


def print_summary(analyzed: List[Dict]) -> None:
    """Print summary of scanned photos."""
    by_source = {'exif': 0, 'filename': 0, 'file': 0}
    by_year = {}

    for item in analyzed:
        by_source[item['date_source']] += 1
        year = item['date'].year
        by_year[year] = by_year.get(year, 0) + 1

    print(f"\n{'=' * 60}")
    print("PHOTO LIBRARY SUMMARY")
    print(f"{'=' * 60}")
    print(f"Total photos:       {len(analyzed)}")
    print(f"\nDate source:")
    print(f"  From EXIF:        {by_source['exif']}")
    print(f"  From filename:    {by_source['filename']}")
    print(f"  From file date:   {by_source['file']}")
    print(f"\nBy year:")
    for year in sorted(by_year.keys()):
        print(f"  {year}: {by_year[year]}")
    print(f"{'=' * 60}\n")


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("path", help="Source directory containing photos")
    parser.add_argument("-n", "--dry-run", action="store_true", default=True,
                        help="Preview changes without executing (default: True)")
    parser.add_argument("-x", "--execute", action="store_true",
                        help="Execute changes (disables dry-run)")
    parser.add_argument("-r", "--recursive", action="store_true", default=True,
                        help="Scan subdirectories (default: True)")
    parser.add_argument("--no-recursive", action="store_true",
                        help="Only scan top-level directory")
    parser.add_argument("--include-raw", action="store_true",
                        help="Include RAW files (CR2, NEF, ARW, etc.)")

    action = parser.add_mutually_exclusive_group()
    action.add_argument("--organize-to", metavar="DIR",
                        help="Organize photos into directory structure")
    action.add_argument("--rename", action="store_true",
                        help="Rename photos in place")
    action.add_argument("--summary", action="store_true",
                        help="Only show summary, don't modify files")

    parser.add_argument("--copy", action="store_true",
                        help="Copy files instead of moving (with --organize-to)")
    parser.add_argument("--format", default="{year}/{month:02d}",
                        help="Folder structure template (default: {year}/{month:02d})")
    parser.add_argument("--rename-format", default="{year}{month:02d}{day:02d}_{original}",
                        help="Rename template (default: {year}{month:02d}{day:02d}_{original})")
    parser.add_argument("--no-filename-date", action="store_true",
                        help="Don't try to parse date from filename")

    return parser.parse_args()


def main() -> None:
    """Main entry point."""
    args = parse_args()
    dry_run = not args.execute
    recursive = not args.no_recursive

    if not PILLOW_AVAILABLE:
        print("[WARNING] Pillow not installed. EXIF extraction disabled.")
        print("Install with: pip install Pillow\n")

    if not os.path.isdir(args.path):
        print(f"[ERROR] Not a directory: {args.path}")
        sys.exit(1)

    print(f"Scanning for photos: {args.path}")

    # Find photos
    photos = scan_photos(args.path, recursive, args.include_raw)

    if not photos:
        print("No photos found.")
        return

    print(f"Found {len(photos)} photo(s)\n")

    # Analyze photos
    use_filename = not args.no_filename_date
    analyzed = analyze_photos(photos, use_filename)

    # Print summary
    print_summary(analyzed)

    # Execute action
    if args.summary:
        return

    if args.organize_to:
        if dry_run:
            print("!!! DRY RUN MODE - NO CHANGES WILL BE MADE !!!\n")

        stats = organize_photos(
            analyzed,
            args.organize_to,
            args.format,
            copy=args.copy,
            dry_run=dry_run
        )

        print(f"\n{'=' * 40}")
        print(f"Processed: {stats['processed']}")
        print(f"Skipped:   {stats['skipped']}")
        print(f"Errors:    {stats['errors']}")
        if not dry_run and stats['processed'] > 0:
            print(f"\nBy date source:")
            for source, count in stats['by_source'].items():
                if count > 0:
                    print(f"  {source}: {count}")

    elif args.rename:
        if dry_run:
            print("!!! DRY RUN MODE - NO CHANGES WILL BE MADE !!!\n")

        stats = rename_photos(analyzed, args.rename_format, dry_run)

        print(f"\n{'=' * 40}")
        print(f"Renamed:   {stats['processed']}")
        print(f"Skipped:   {stats['skipped']}")
        print(f"Errors:    {stats['errors']}")

    else:
        print("No action specified. Use --organize-to, --rename, or --summary")
        print("Run with --help for options.")


if __name__ == "__main__":
    main()
