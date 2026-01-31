#!/usr/bin/env python3
"""
incremental_backup.py - Copy only new or modified files to backup location.

Performs incremental backups by comparing file modification times and sizes.
Maintains a manifest file to track what's been backed up.

Usage:
    python incremental_backup.py <source> <backup_dest>
    python incremental_backup.py <source> <backup_dest> --execute
    python incremental_backup.py <source> <backup_dest> --full
    python incremental_backup.py <source> <backup_dest> --exclude "*.tmp" --exclude ".git"
"""

import argparse
import fnmatch
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime
from typing import Dict, List, Optional, Set


MANIFEST_FILE = '.backup_manifest.json'


def format_size(size_bytes: int) -> str:
    """Convert bytes to human-readable format."""
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} PB"


def load_manifest(backup_path: str) -> Dict:
    """Load backup manifest from previous run."""
    manifest_path = os.path.join(backup_path, MANIFEST_FILE)
    if os.path.exists(manifest_path):
        try:
            with open(manifest_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            pass
    return {'files': {}, 'last_backup': None}


def save_manifest(backup_path: str, manifest: Dict) -> None:
    """Save backup manifest."""
    manifest_path = os.path.join(backup_path, MANIFEST_FILE)
    manifest['last_backup'] = datetime.now().isoformat()
    with open(manifest_path, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=2)


def should_exclude(path: str, exclude_patterns: List[str]) -> bool:
    """Check if path matches any exclude pattern."""
    for pattern in exclude_patterns:
        # Check filename match
        if fnmatch.fnmatch(os.path.basename(path), pattern):
            return True
        # Check full path match
        if fnmatch.fnmatch(path, pattern):
            return True
        # Check if any path component matches
        parts = path.split(os.sep)
        for part in parts:
            if fnmatch.fnmatch(part, pattern):
                return True
    return False


def get_file_info(filepath: str) -> Optional[Dict]:
    """Get file info for comparison."""
    try:
        stat = os.stat(filepath)
        return {
            'size': stat.st_size,
            'mtime': stat.st_mtime
        }
    except (OSError, IOError):
        return None


def needs_backup(
    filepath: str,
    rel_path: str,
    manifest: Dict,
    force: bool = False
) -> bool:
    """Determine if file needs to be backed up."""
    if force:
        return True

    current_info = get_file_info(filepath)
    if not current_info:
        return False

    # Check if in manifest
    if rel_path not in manifest.get('files', {}):
        return True

    prev_info = manifest['files'][rel_path]

    # Compare size and modification time
    if current_info['size'] != prev_info.get('size', 0):
        return True
    if current_info['mtime'] > prev_info.get('mtime', 0):
        return True

    return False


def scan_source(
    source_path: str,
    exclude_patterns: List[str]
) -> List[Dict]:
    """Scan source directory for files."""
    files = []

    for dirpath, dirnames, filenames in os.walk(source_path):
        # Filter excluded directories
        dirnames[:] = [d for d in dirnames
                       if not should_exclude(d, exclude_patterns)]

        for filename in filenames:
            filepath = os.path.join(dirpath, filename)
            rel_path = os.path.relpath(filepath, source_path)

            if should_exclude(rel_path, exclude_patterns):
                continue

            info = get_file_info(filepath)
            if info:
                files.append({
                    'path': filepath,
                    'rel_path': rel_path,
                    'size': info['size'],
                    'mtime': info['mtime']
                })

    return files


def perform_backup(
    files_to_backup: List[Dict],
    source_path: str,
    backup_path: str,
    manifest: Dict,
    dry_run: bool = True
) -> Dict:
    """Perform the backup operation."""
    stats = {
        'total': len(files_to_backup),
        'copied': 0,
        'size_copied': 0,
        'errors': 0,
        'skipped': 0
    }

    for i, file_info in enumerate(files_to_backup, 1):
        src = file_info['path']
        rel_path = file_info['rel_path']
        dst = os.path.join(backup_path, rel_path)

        if dry_run:
            print(f"[DRY RUN] Would copy: {rel_path} ({format_size(file_info['size'])})")
            stats['size_copied'] += file_info['size']
        else:
            try:
                # Create directory structure
                os.makedirs(os.path.dirname(dst), exist_ok=True)

                # Copy file preserving metadata
                shutil.copy2(src, dst)

                # Update manifest
                manifest['files'][rel_path] = {
                    'size': file_info['size'],
                    'mtime': file_info['mtime'],
                    'backed_up': datetime.now().isoformat()
                }

                stats['copied'] += 1
                stats['size_copied'] += file_info['size']

                # Progress indicator
                if i % 10 == 0 or i == len(files_to_backup):
                    print(f"  [{i}/{len(files_to_backup)}] Copied: {rel_path}")

            except OSError as e:
                print(f"[ERROR] Cannot copy {rel_path}: {e}")
                stats['errors'] += 1

    return stats


def find_deleted_files(
    source_files: List[Dict],
    manifest: Dict
) -> List[str]:
    """Find files that were in previous backup but no longer exist in source."""
    current_paths = {f['rel_path'] for f in source_files}
    backed_up_paths = set(manifest.get('files', {}).keys())
    return sorted(backed_up_paths - current_paths)


def cleanup_deleted(
    deleted_files: List[str],
    backup_path: str,
    manifest: Dict,
    dry_run: bool = True
) -> int:
    """Remove files from backup that no longer exist in source."""
    removed = 0

    for rel_path in deleted_files:
        backup_file = os.path.join(backup_path, rel_path)

        if dry_run:
            print(f"[DRY RUN] Would remove deleted: {rel_path}")
            removed += 1
        else:
            if os.path.exists(backup_file):
                try:
                    os.remove(backup_file)
                    print(f"[REMOVED] {rel_path}")
                    removed += 1
                except OSError as e:
                    print(f"[ERROR] Cannot remove {rel_path}: {e}")

            # Remove from manifest
            manifest['files'].pop(rel_path, None)

    return removed


def print_summary(
    stats: Dict,
    deleted_count: int,
    dry_run: bool
) -> None:
    """Print backup summary."""
    print(f"\n{'=' * 50}")
    print("BACKUP SUMMARY")
    print(f"{'=' * 50}")

    if dry_run:
        print("(DRY RUN - No changes made)")

    print(f"Files to backup:    {stats['total']}")
    print(f"Files copied:       {stats['copied']}")
    print(f"Data copied:        {format_size(stats['size_copied'])}")

    if deleted_count > 0:
        print(f"Deleted removed:    {deleted_count}")

    if stats['errors'] > 0:
        print(f"Errors:             {stats['errors']}")


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("source", help="Source directory to backup")
    parser.add_argument("destination", help="Backup destination directory")

    parser.add_argument("-n", "--dry-run", action="store_true", default=True,
                        help="Preview changes without executing (default: True)")
    parser.add_argument("-x", "--execute", action="store_true",
                        help="Execute backup (disables dry-run)")

    parser.add_argument("--full", action="store_true",
                        help="Force full backup (ignore manifest)")
    parser.add_argument("--cleanup", action="store_true",
                        help="Remove files from backup that no longer exist in source")

    parser.add_argument("--exclude", action="append", default=[],
                        metavar="PATTERN",
                        help="Exclude files matching pattern (can use multiple times)")

    return parser.parse_args()


def main() -> None:
    """Main entry point."""
    args = parse_args()
    dry_run = not args.execute

    # Default exclusions
    default_excludes = [
        '*.tmp', '*.temp', '*.swp', '*.swo',
        '.DS_Store', 'Thumbs.db', 'desktop.ini',
        '__pycache__', '*.pyc',
        '.git', '.svn', '.hg',
        'node_modules', '.npm', '.yarn',
        MANIFEST_FILE
    ]
    exclude_patterns = default_excludes + args.exclude

    if not os.path.isdir(args.source):
        print(f"[ERROR] Source is not a directory: {args.source}")
        sys.exit(1)

    # Create destination if needed
    if not dry_run:
        os.makedirs(args.destination, exist_ok=True)
    elif not os.path.exists(args.destination):
        print(f"[NOTE] Destination will be created: {args.destination}")

    print(f"Source:      {args.source}")
    print(f"Destination: {args.destination}")
    if args.full:
        print("Mode:        Full backup")
    else:
        print("Mode:        Incremental backup")
    print()

    # Load manifest
    manifest = {} if args.full else load_manifest(args.destination)
    if manifest.get('last_backup'):
        print(f"Last backup: {manifest['last_backup']}")

    # Scan source
    print("\nScanning source directory...")
    source_files = scan_source(args.source, exclude_patterns)
    print(f"  Found {len(source_files)} files")

    total_size = sum(f['size'] for f in source_files)
    print(f"  Total size: {format_size(total_size)}")

    # Determine what needs backing up
    print("\nAnalyzing changes...")
    files_to_backup = []

    for file_info in source_files:
        if needs_backup(file_info['path'], file_info['rel_path'], manifest, force=args.full):
            files_to_backup.append(file_info)

    backup_size = sum(f['size'] for f in files_to_backup)
    print(f"  Files to backup: {len(files_to_backup)} ({format_size(backup_size)})")

    # Find deleted files
    deleted_files = []
    if args.cleanup:
        deleted_files = find_deleted_files(source_files, manifest)
        if deleted_files:
            print(f"  Files to remove: {len(deleted_files)}")

    # Nothing to do?
    if not files_to_backup and not deleted_files:
        print("\nBackup is already up to date.")
        return

    # Perform backup
    if dry_run:
        print("\n!!! DRY RUN MODE - NO CHANGES WILL BE MADE !!!\n")

    print("Starting backup...")
    stats = perform_backup(
        files_to_backup,
        args.source,
        args.destination,
        manifest,
        dry_run=dry_run
    )

    # Cleanup deleted files
    deleted_count = 0
    if args.cleanup and deleted_files:
        print("\nCleaning up deleted files...")
        deleted_count = cleanup_deleted(
            deleted_files,
            args.destination,
            manifest,
            dry_run=dry_run
        )

    # Save manifest
    if not dry_run and (stats['copied'] > 0 or deleted_count > 0):
        save_manifest(args.destination, manifest)
        print(f"\nManifest saved.")

    # Print summary
    print_summary(stats, deleted_count, dry_run)


if __name__ == "__main__":
    main()
