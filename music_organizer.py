#!/usr/bin/env python3
"""
music_organizer.py - Organize music files by ID3 tags (artist, album, etc.).

Reads metadata from MP3, FLAC, M4A, and OGG files and organizes them into
Artist/Album folder structure or renames them to "Artist - Title" format.

Requires: pip install mutagen

Usage:
    python music_organizer.py <source_path> --organize-to ./Music
    python music_organizer.py <source_path> --rename
    python music_organizer.py <source_path> --organize-to ./Music --format "{artist}/{album}/{track:02d} - {title}"
"""

import argparse
import os
import re
import shutil
import sys
from typing import Dict, List, Optional, Tuple

try:
    from mutagen import File as MutagenFile
    from mutagen.easyid3 import EasyID3
    from mutagen.id3 import ID3NoHeaderError
    MUTAGEN_AVAILABLE = True
except ImportError:
    MUTAGEN_AVAILABLE = False


# Supported audio extensions
AUDIO_EXTENSIONS = {'.mp3', '.flac', '.m4a', '.ogg', '.opus', '.wma', '.wav', '.aac'}


def sanitize_filename(name: str, max_length: int = 200) -> str:
    """Remove invalid characters from filename."""
    if not name:
        return "Unknown"

    # Replace invalid characters
    invalid_chars = '<>:"/\\|?*'
    for char in invalid_chars:
        name = name.replace(char, '_')

    # Remove leading/trailing spaces and dots
    name = name.strip(' .')

    # Truncate if too long
    if len(name) > max_length:
        name = name[:max_length].rstrip(' .')

    return name if name else "Unknown"


def get_audio_metadata(filepath: str) -> Optional[Dict[str, str]]:
    """Extract metadata from audio file using mutagen."""
    if not MUTAGEN_AVAILABLE:
        return None

    try:
        audio = MutagenFile(filepath, easy=True)
        if audio is None:
            return None

        # Extract common tags
        metadata = {
            'artist': 'Unknown Artist',
            'album': 'Unknown Album',
            'title': os.path.splitext(os.path.basename(filepath))[0],
            'track': '0',
            'year': '',
            'genre': '',
            'albumartist': ''
        }

        if audio.tags:
            # Get values, handling list returns
            for key in metadata.keys():
                if key in audio.tags:
                    value = audio.tags[key]
                    if isinstance(value, list) and value:
                        metadata[key] = str(value[0])
                    elif value:
                        metadata[key] = str(value)

            # Fallback albumartist to artist
            if metadata['albumartist']:
                metadata['artist'] = metadata['albumartist']

        # Parse track number (handle "1/12" format)
        track = metadata['track']
        if '/' in track:
            track = track.split('/')[0]
        try:
            metadata['track_num'] = int(track)
        except ValueError:
            metadata['track_num'] = 0

        return metadata

    except Exception as e:
        print(f"[WARNING] Cannot read metadata from {filepath}: {e}")
        return None


def format_path(template: str, metadata: Dict[str, str], extension: str) -> str:
    """Format path using metadata and template."""
    # Available placeholders
    replacements = {
        '{artist}': sanitize_filename(metadata.get('artist', 'Unknown Artist')),
        '{album}': sanitize_filename(metadata.get('album', 'Unknown Album')),
        '{title}': sanitize_filename(metadata.get('title', 'Unknown')),
        '{track}': str(metadata.get('track_num', 0)),
        '{track:02d}': str(metadata.get('track_num', 0)).zfill(2),
        '{track:03d}': str(metadata.get('track_num', 0)).zfill(3),
        '{year}': sanitize_filename(metadata.get('year', '')),
        '{genre}': sanitize_filename(metadata.get('genre', '')),
    }

    result = template
    for placeholder, value in replacements.items():
        result = result.replace(placeholder, value)

    # Add extension if not present
    if not result.endswith(extension):
        result += extension

    return result


def scan_music_files(root_path: str, recursive: bool = True) -> List[str]:
    """Find all music files in directory."""
    music_files = []

    if recursive:
        for dirpath, _, filenames in os.walk(root_path):
            for filename in filenames:
                _, ext = os.path.splitext(filename)
                if ext.lower() in AUDIO_EXTENSIONS:
                    music_files.append(os.path.join(dirpath, filename))
    else:
        for item in os.listdir(root_path):
            filepath = os.path.join(root_path, item)
            if os.path.isfile(filepath):
                _, ext = os.path.splitext(item)
                if ext.lower() in AUDIO_EXTENSIONS:
                    music_files.append(filepath)

    return sorted(music_files)


def analyze_music_files(files: List[str]) -> List[Dict]:
    """Analyze music files and extract metadata."""
    results = []

    for i, filepath in enumerate(files, 1):
        print(f"  Analyzing {i}/{len(files)}...", end='\r')

        metadata = get_audio_metadata(filepath)
        _, ext = os.path.splitext(filepath)

        results.append({
            'path': filepath,
            'filename': os.path.basename(filepath),
            'extension': ext.lower(),
            'metadata': metadata,
            'has_metadata': metadata is not None and metadata['artist'] != 'Unknown Artist'
        })

    print(f"  Analyzed {len(files)} files.          ")
    return results


def organize_files(
    analyzed: List[Dict],
    dest_path: str,
    template: str,
    copy: bool = False,
    dry_run: bool = True
) -> Dict:
    """Organize files into folder structure."""
    stats = {
        'total': len(analyzed),
        'processed': 0,
        'skipped': 0,
        'errors': 0
    }

    for item in analyzed:
        if not item['metadata']:
            print(f"[SKIP] No metadata: {item['filename']}")
            stats['skipped'] += 1
            continue

        # Generate destination path
        rel_path = format_path(template, item['metadata'], item['extension'])
        dest_file = os.path.join(dest_path, rel_path)

        # Check if already exists
        if os.path.exists(dest_file):
            print(f"[SKIP] Already exists: {rel_path}")
            stats['skipped'] += 1
            continue

        if dry_run:
            action = "copy" if copy else "move"
            print(f"[DRY RUN] Would {action}: {item['filename']}")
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
            except OSError as e:
                print(f"[ERROR] {item['filename']}: {e}")
                stats['errors'] += 1

    return stats


def rename_files(
    analyzed: List[Dict],
    template: str,
    dry_run: bool = True
) -> Dict:
    """Rename files in place based on metadata."""
    stats = {
        'total': len(analyzed),
        'processed': 0,
        'skipped': 0,
        'errors': 0
    }

    for item in analyzed:
        if not item['metadata']:
            print(f"[SKIP] No metadata: {item['filename']}")
            stats['skipped'] += 1
            continue

        # Generate new filename (no directory structure)
        new_name = format_path(template, item['metadata'], item['extension'])
        new_name = os.path.basename(new_name)  # Strip any directory components

        if new_name == item['filename']:
            stats['skipped'] += 1
            continue

        dirpath = os.path.dirname(item['path'])
        new_path = os.path.join(dirpath, new_name)

        # Check collision
        if os.path.exists(new_path):
            print(f"[SKIP] Target exists: {new_name}")
            stats['skipped'] += 1
            continue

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
    """Print summary of scanned music files."""
    with_meta = [a for a in analyzed if a['has_metadata']]
    without_meta = [a for a in analyzed if not a['has_metadata']]

    # Count unique artists and albums
    artists = set()
    albums = set()
    for a in with_meta:
        if a['metadata']:
            artists.add(a['metadata']['artist'])
            albums.add((a['metadata']['artist'], a['metadata']['album']))

    print(f"\n{'=' * 60}")
    print("MUSIC LIBRARY SUMMARY")
    print(f"{'=' * 60}")
    print(f"Total files:        {len(analyzed)}")
    print(f"With metadata:      {len(with_meta)}")
    print(f"Without metadata:   {len(without_meta)}")
    print(f"Unique artists:     {len(artists)}")
    print(f"Unique albums:      {len(albums)}")
    print(f"{'=' * 60}\n")


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("path", help="Source directory containing music files")
    parser.add_argument("-n", "--dry-run", action="store_true", default=True,
                        help="Preview changes without executing (default: True)")
    parser.add_argument("-x", "--execute", action="store_true",
                        help="Execute changes (disables dry-run)")
    parser.add_argument("-r", "--recursive", action="store_true", default=True,
                        help="Scan subdirectories (default: True)")
    parser.add_argument("--no-recursive", action="store_true",
                        help="Only scan top-level directory")

    action = parser.add_mutually_exclusive_group()
    action.add_argument("--organize-to", metavar="DIR",
                        help="Organize files into directory structure")
    action.add_argument("--rename", action="store_true",
                        help="Rename files in place")
    action.add_argument("--summary", action="store_true",
                        help="Only show summary, don't modify files")

    parser.add_argument("--copy", action="store_true",
                        help="Copy files instead of moving (with --organize-to)")
    parser.add_argument("--format", default="{artist}/{album}/{track:02d} - {title}",
                        help="Output format template (default: {artist}/{album}/{track:02d} - {title})")
    parser.add_argument("--rename-format", default="{artist} - {title}",
                        help="Rename format template (default: {artist} - {title})")

    return parser.parse_args()


def main() -> None:
    """Main entry point."""
    args = parse_args()
    dry_run = not args.execute
    recursive = not args.no_recursive

    if not MUTAGEN_AVAILABLE:
        print("[ERROR] mutagen library not installed.")
        print("Install with: pip install mutagen")
        sys.exit(1)

    if not os.path.isdir(args.path):
        print(f"[ERROR] Not a directory: {args.path}")
        sys.exit(1)

    print(f"Scanning for music files: {args.path}")

    # Find music files
    music_files = scan_music_files(args.path, recursive)

    if not music_files:
        print("No music files found.")
        return

    print(f"Found {len(music_files)} music file(s)\n")

    # Analyze files
    analyzed = analyze_music_files(music_files)

    # Print summary
    print_summary(analyzed)

    # Execute action
    if args.summary:
        return

    if args.organize_to:
        if dry_run:
            print("!!! DRY RUN MODE - NO CHANGES WILL BE MADE !!!\n")

        stats = organize_files(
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

    elif args.rename:
        if dry_run:
            print("!!! DRY RUN MODE - NO CHANGES WILL BE MADE !!!\n")

        stats = rename_files(analyzed, args.rename_format, dry_run)

        print(f"\n{'=' * 40}")
        print(f"Renamed:   {stats['processed']}")
        print(f"Skipped:   {stats['skipped']}")
        print(f"Errors:    {stats['errors']}")

    else:
        print("No action specified. Use --organize-to, --rename, or --summary")
        print("Run with --help for options.")


if __name__ == "__main__":
    main()
