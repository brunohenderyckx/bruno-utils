#!/usr/bin/env python3
"""
video_metadata_renamer.py - Rename videos based on metadata (resolution, codec, etc.).

Extracts video information using ffprobe (if available) or file analysis and
renames files to include resolution, codec, or other metadata.

Optional: ffprobe (part of ffmpeg) for detailed metadata extraction.

Usage:
    python video_metadata_renamer.py <target_path>
    python video_metadata_renamer.py <target_path> --format "{original} [{resolution}]"
    python video_metadata_renamer.py <target_path> --format "{original} [{resolution} {codec}]" --execute
    python video_metadata_renamer.py <target_path> --organize-by resolution --organize-to ./Videos
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from typing import Dict, List, Optional, Tuple


# Supported video extensions
VIDEO_EXTENSIONS = {'.mp4', '.mkv', '.avi', '.mov', '.wmv', '.flv', '.webm', '.m4v', '.mpg', '.mpeg', '.3gp'}


# Resolution labels
RESOLUTION_LABELS = {
    (7680, 4320): '8K',
    (3840, 2160): '4K',
    (2560, 1440): '1440p',
    (1920, 1080): '1080p',
    (1280, 720): '720p',
    (854, 480): '480p',
    (640, 360): '360p',
    (426, 240): '240p',
}


def get_resolution_label(width: int, height: int) -> str:
    """Get human-readable resolution label."""
    # Check for exact matches first
    for (w, h), label in RESOLUTION_LABELS.items():
        if width >= w and height >= h:
            return label

    # Generate custom label
    return f"{height}p"


def run_ffprobe(filepath: str) -> Optional[Dict]:
    """Run ffprobe to get video metadata."""
    try:
        cmd = [
            'ffprobe',
            '-v', 'quiet',
            '-print_format', 'json',
            '-show_format',
            '-show_streams',
            filepath
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode == 0:
            return json.loads(result.stdout)
    except (subprocess.TimeoutExpired, FileNotFoundError, json.JSONDecodeError):
        pass
    return None


def parse_video_metadata(filepath: str) -> Dict:
    """Extract video metadata using ffprobe or fallback methods."""
    metadata = {
        'width': 0,
        'height': 0,
        'resolution': 'Unknown',
        'codec': 'Unknown',
        'audio_codec': 'Unknown',
        'duration': 0,
        'bitrate': 0,
        'fps': 0,
        'has_audio': False,
        'source': 'none'
    }

    # Try ffprobe first
    probe_data = run_ffprobe(filepath)
    if probe_data:
        metadata['source'] = 'ffprobe'

        # Find video stream
        for stream in probe_data.get('streams', []):
            if stream.get('codec_type') == 'video':
                metadata['width'] = stream.get('width', 0)
                metadata['height'] = stream.get('height', 0)
                metadata['codec'] = stream.get('codec_name', 'Unknown').upper()

                # Parse FPS
                fps_str = stream.get('r_frame_rate', '0/1')
                if '/' in fps_str:
                    num, den = fps_str.split('/')
                    try:
                        metadata['fps'] = round(int(num) / int(den), 2)
                    except (ValueError, ZeroDivisionError):
                        pass

            elif stream.get('codec_type') == 'audio':
                metadata['has_audio'] = True
                metadata['audio_codec'] = stream.get('codec_name', 'Unknown').upper()

        # Get format info
        fmt = probe_data.get('format', {})
        try:
            metadata['duration'] = float(fmt.get('duration', 0))
            metadata['bitrate'] = int(fmt.get('bit_rate', 0))
        except (ValueError, TypeError):
            pass

        if metadata['width'] and metadata['height']:
            metadata['resolution'] = get_resolution_label(metadata['width'], metadata['height'])

        return metadata

    # Fallback: Try to parse from filename
    filename = os.path.basename(filepath)
    metadata['source'] = 'filename'

    # Common resolution patterns in filenames
    res_patterns = [
        (r'(\d{3,4})x(\d{3,4})', lambda m: (int(m.group(1)), int(m.group(2)))),
        (r'(\d{3,4})p', lambda m: (0, int(m.group(1)))),
        (r'4K|UHD', lambda m: (3840, 2160)),
        (r'1080p?|FHD', lambda m: (1920, 1080)),
        (r'720p?|HD', lambda m: (1280, 720)),
        (r'480p?|SD', lambda m: (854, 480)),
    ]

    for pattern, extractor in res_patterns:
        match = re.search(pattern, filename, re.IGNORECASE)
        if match:
            try:
                w, h = extractor(match)
                if h > 0:
                    metadata['height'] = h
                    metadata['width'] = w if w > 0 else int(h * 16 / 9)
                    metadata['resolution'] = get_resolution_label(metadata['width'], metadata['height'])
                    break
            except (ValueError, AttributeError):
                continue

    # Codec patterns
    codec_patterns = [
        (r'[xh]\.?264', 'H264'),
        (r'[xh]\.?265|HEVC', 'H265'),
        (r'XVID', 'XVID'),
        (r'DIVX', 'DIVX'),
        (r'VP9', 'VP9'),
        (r'AV1', 'AV1'),
    ]

    for pattern, codec in codec_patterns:
        if re.search(pattern, filename, re.IGNORECASE):
            metadata['codec'] = codec
            break

    return metadata


def format_duration(seconds: float) -> str:
    """Format duration in human-readable format."""
    if seconds <= 0:
        return ""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    if hours > 0:
        return f"{hours}h{minutes}m"
    return f"{minutes}m"


def sanitize_filename(name: str) -> str:
    """Remove invalid characters from filename."""
    invalid_chars = '<>:"/\\|?*'
    for char in invalid_chars:
        name = name.replace(char, '_')
    return name.strip(' .')


def format_filename(template: str, metadata: Dict, original_name: str, extension: str) -> str:
    """Format filename using template and metadata."""
    name_without_ext = os.path.splitext(original_name)[0]

    replacements = {
        '{original}': name_without_ext,
        '{resolution}': metadata['resolution'],
        '{width}': str(metadata['width']),
        '{height}': str(metadata['height']),
        '{codec}': metadata['codec'],
        '{audio}': metadata['audio_codec'],
        '{fps}': str(int(metadata['fps'])) if metadata['fps'] else '',
        '{bitrate}': f"{metadata['bitrate'] // 1000}kbps" if metadata['bitrate'] else '',
        '{duration}': format_duration(metadata['duration']),
    }

    result = template
    for placeholder, value in replacements.items():
        result = result.replace(placeholder, value)

    # Clean up empty brackets and extra spaces
    result = re.sub(r'\[\s*\]', '', result)
    result = re.sub(r'\(\s*\)', '', result)
    result = re.sub(r'\s+', ' ', result)
    result = result.strip(' -_')

    result = sanitize_filename(result)

    if not result.lower().endswith(extension.lower()):
        result += extension

    return result


def scan_videos(root_path: str, recursive: bool = True) -> List[str]:
    """Find all video files in directory."""
    videos = []

    if recursive:
        for dirpath, _, filenames in os.walk(root_path):
            for filename in filenames:
                _, ext = os.path.splitext(filename)
                if ext.lower() in VIDEO_EXTENSIONS:
                    videos.append(os.path.join(dirpath, filename))
    else:
        for item in os.listdir(root_path):
            filepath = os.path.join(root_path, item)
            if os.path.isfile(filepath):
                _, ext = os.path.splitext(item)
                if ext.lower() in VIDEO_EXTENSIONS:
                    videos.append(filepath)

    return sorted(videos)


def analyze_videos(files: List[str]) -> List[Dict]:
    """Analyze video files and extract metadata."""
    results = []

    for i, filepath in enumerate(files, 1):
        print(f"  Analyzing {i}/{len(files)}...", end='\r')

        metadata = parse_video_metadata(filepath)
        _, ext = os.path.splitext(filepath)

        results.append({
            'path': filepath,
            'filename': os.path.basename(filepath),
            'extension': ext.lower(),
            'metadata': metadata
        })

    print(f"  Analyzed {len(files)} files.          ")
    return results


def rename_videos(
    analyzed: List[Dict],
    template: str,
    dry_run: bool = True
) -> Dict:
    """Rename videos based on metadata."""
    stats = {
        'total': len(analyzed),
        'processed': 0,
        'skipped': 0,
        'errors': 0
    }

    for item in analyzed:
        new_name = format_filename(
            template,
            item['metadata'],
            item['filename'],
            item['extension']
        )

        if new_name == item['filename']:
            stats['skipped'] += 1
            continue

        dirpath = os.path.dirname(item['path'])
        new_path = os.path.join(dirpath, new_name)

        # Handle collision
        if os.path.exists(new_path) and new_path != item['path']:
            base, ext = os.path.splitext(new_path)
            counter = 1
            while os.path.exists(new_path):
                new_path = f"{base}_{counter}{ext}"
                counter += 1
            new_name = os.path.basename(new_path)

        if dry_run:
            print(f"[DRY RUN] {item['filename']}")
            print(f"       -> {new_name}")
        else:
            try:
                os.rename(item['path'], new_path)
                print(f"[RENAMED] {item['filename']} -> {new_name}")
                stats['processed'] += 1
            except OSError as e:
                print(f"[ERROR] {item['filename']}: {e}")
                stats['errors'] += 1

    return stats


def organize_videos(
    analyzed: List[Dict],
    dest_path: str,
    organize_by: str,
    copy: bool = False,
    dry_run: bool = True
) -> Dict:
    """Organize videos into folders by resolution/codec."""
    stats = {
        'total': len(analyzed),
        'processed': 0,
        'skipped': 0,
        'errors': 0
    }

    for item in analyzed:
        # Determine subfolder
        if organize_by == 'resolution':
            subfolder = item['metadata']['resolution']
        elif organize_by == 'codec':
            subfolder = item['metadata']['codec']
        else:
            subfolder = 'Other'

        if subfolder in ('Unknown', ''):
            subfolder = 'Unknown'

        dest_file = os.path.join(dest_path, subfolder, item['filename'])

        # Handle collision
        if os.path.exists(dest_file):
            base, ext = os.path.splitext(dest_file)
            counter = 1
            while os.path.exists(dest_file):
                dest_file = f"{base}_{counter}{ext}"
                counter += 1

        rel_path = os.path.relpath(dest_file, dest_path)

        if dry_run:
            action = "copy" if copy else "move"
            print(f"[DRY RUN] Would {action}: {item['filename']} -> {rel_path}")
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


def print_summary(analyzed: List[Dict]) -> None:
    """Print summary of scanned videos."""
    by_resolution = {}
    by_codec = {}
    by_source = {'ffprobe': 0, 'filename': 0, 'none': 0}

    for item in analyzed:
        meta = item['metadata']
        res = meta['resolution']
        codec = meta['codec']

        by_resolution[res] = by_resolution.get(res, 0) + 1
        by_codec[codec] = by_codec.get(codec, 0) + 1
        by_source[meta['source']] += 1

    print(f"\n{'=' * 60}")
    print("VIDEO LIBRARY SUMMARY")
    print(f"{'=' * 60}")
    print(f"Total videos:       {len(analyzed)}")
    print(f"\nMetadata source:")
    print(f"  ffprobe:          {by_source['ffprobe']}")
    print(f"  filename:         {by_source['filename']}")
    print(f"  none:             {by_source['none']}")
    print(f"\nBy resolution:")
    for res in sorted(by_resolution.keys(), key=lambda x: by_resolution[x], reverse=True):
        print(f"  {res}: {by_resolution[res]}")
    print(f"\nBy codec:")
    for codec in sorted(by_codec.keys(), key=lambda x: by_codec[x], reverse=True):
        print(f"  {codec}: {by_codec[codec]}")
    print(f"{'=' * 60}\n")


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("path", help="Source directory containing videos")
    parser.add_argument("-n", "--dry-run", action="store_true", default=True,
                        help="Preview changes without executing (default: True)")
    parser.add_argument("-x", "--execute", action="store_true",
                        help="Execute changes (disables dry-run)")
    parser.add_argument("-r", "--recursive", action="store_true", default=True,
                        help="Scan subdirectories (default: True)")
    parser.add_argument("--no-recursive", action="store_true",
                        help="Only scan top-level directory")

    parser.add_argument("--rename", action="store_true",
                        help="Rename videos based on metadata")
    parser.add_argument("--format", default="{original} [{resolution}]",
                        help="Rename template (default: {original} [{resolution}])")

    parser.add_argument("--organize-to", metavar="DIR",
                        help="Organize videos into directory")
    parser.add_argument("--organize-by", choices=['resolution', 'codec'],
                        default='resolution',
                        help="Organize by resolution or codec (default: resolution)")
    parser.add_argument("--copy", action="store_true",
                        help="Copy files instead of moving")

    parser.add_argument("--summary", action="store_true",
                        help="Only show summary, don't modify files")

    return parser.parse_args()


def main() -> None:
    """Main entry point."""
    args = parse_args()
    dry_run = not args.execute
    recursive = not args.no_recursive

    if not os.path.isdir(args.path):
        print(f"[ERROR] Not a directory: {args.path}")
        sys.exit(1)

    # Check for ffprobe
    try:
        subprocess.run(['ffprobe', '-version'], capture_output=True, timeout=5)
        print("Using ffprobe for metadata extraction")
    except (FileNotFoundError, subprocess.TimeoutExpired):
        print("[WARNING] ffprobe not found. Using filename-based detection.")
        print("Install ffmpeg for better metadata extraction.\n")

    print(f"Scanning for videos: {args.path}")

    # Find videos
    videos = scan_videos(args.path, recursive)

    if not videos:
        print("No video files found.")
        return

    print(f"Found {len(videos)} video(s)\n")

    # Analyze videos
    analyzed = analyze_videos(videos)

    # Print summary
    print_summary(analyzed)

    # Execute action
    if args.summary:
        return

    if args.rename:
        if dry_run:
            print("!!! DRY RUN MODE - NO CHANGES WILL BE MADE !!!\n")

        stats = rename_videos(analyzed, args.format, dry_run)

        print(f"\n{'=' * 40}")
        print(f"Renamed:   {stats['processed']}")
        print(f"Skipped:   {stats['skipped']}")
        print(f"Errors:    {stats['errors']}")

    elif args.organize_to:
        if dry_run:
            print("!!! DRY RUN MODE - NO CHANGES WILL BE MADE !!!\n")

        stats = organize_videos(
            analyzed,
            args.organize_to,
            args.organize_by,
            copy=args.copy,
            dry_run=dry_run
        )

        print(f"\n{'=' * 40}")
        print(f"Processed: {stats['processed']}")
        print(f"Skipped:   {stats['skipped']}")
        print(f"Errors:    {stats['errors']}")

    else:
        print("No action specified. Use --rename, --organize-to, or --summary")
        print("Run with --help for options.")


if __name__ == "__main__":
    main()
