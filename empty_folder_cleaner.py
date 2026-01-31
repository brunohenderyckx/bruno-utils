#!/usr/bin/env python3
"""
empty_folder_cleaner.py - Find and remove empty directories recursively.

Scans from the deepest level up, so nested empty folders are cleaned properly.
Optionally ignores hidden files/folders or system files when determining emptiness.

Usage:
    python empty_folder_cleaner.py <target_path>
    python empty_folder_cleaner.py <target_path> --execute
    python empty_folder_cleaner.py <target_path> --ignore-hidden --execute
"""

import argparse
import os
import sys
from typing import List, Set


# Common system/hidden files to optionally ignore
IGNORABLE_FILES = {
    '.DS_Store',
    'Thumbs.db',
    'desktop.ini',
    '.gitkeep',
    '.keep',
    '.placeholder'
}


def is_effectively_empty(
    dirpath: str,
    ignore_hidden: bool = False,
    ignore_system: bool = False
) -> bool:
    """
    Check if a directory is empty or contains only ignorable files.
    """
    try:
        entries = os.listdir(dirpath)
    except PermissionError:
        return False

    if not entries:
        return True

    for entry in entries:
        # Check if we should ignore hidden files
        if ignore_hidden and entry.startswith('.'):
            continue

        # Check if we should ignore system files
        if ignore_system and entry in IGNORABLE_FILES:
            continue

        # Found a non-ignorable entry
        return False

    return True


def find_empty_folders(
    root_path: str,
    ignore_hidden: bool = False,
    ignore_system: bool = False
) -> List[str]:
    """
    Find all empty directories, processing deepest first.
    Returns list of empty folder paths sorted deepest-first.
    """
    empty_folders = []

    # Walk bottom-up so we can detect newly-empty parent folders
    for dirpath, dirnames, filenames in os.walk(root_path, topdown=False):
        if is_effectively_empty(dirpath, ignore_hidden, ignore_system):
            # Don't include the root path itself
            if os.path.normpath(dirpath) != os.path.normpath(root_path):
                empty_folders.append(dirpath)

    # Sort by depth (deepest first) to ensure proper deletion order
    empty_folders.sort(key=lambda x: x.count(os.sep), reverse=True)

    return empty_folders


def clean_ignorable_files(dirpath: str, dry_run: bool = True) -> int:
    """
    Remove ignorable system files from a directory.
    Returns count of files removed.
    """
    removed = 0
    try:
        for entry in os.listdir(dirpath):
            if entry in IGNORABLE_FILES:
                filepath = os.path.join(dirpath, entry)
                if os.path.isfile(filepath):
                    if dry_run:
                        print(f"  [DRY RUN] Would delete system file: {filepath}")
                    else:
                        try:
                            os.remove(filepath)
                            print(f"  [DELETED] System file: {filepath}")
                            removed += 1
                        except OSError as e:
                            print(f"  [ERROR] Cannot delete {filepath}: {e}")
    except PermissionError:
        pass
    return removed


def remove_empty_folders(
    folders: List[str],
    clean_system_files: bool = False,
    dry_run: bool = True
) -> dict:
    """
    Remove the given empty folders.
    Returns statistics dict.
    """
    stats = {
        "folders_found": len(folders),
        "folders_removed": 0,
        "system_files_removed": 0,
        "errors": 0
    }

    for folder in folders:
        # Optionally clean system files first
        if clean_system_files:
            removed = clean_ignorable_files(folder, dry_run)
            if not dry_run:
                stats["system_files_removed"] += removed

        if dry_run:
            print(f"[DRY RUN] Would remove: {folder}")
        else:
            try:
                os.rmdir(folder)
                print(f"[REMOVED] {folder}")
                stats["folders_removed"] += 1
            except OSError as e:
                print(f"[ERROR] Cannot remove {folder}: {e}")
                stats["errors"] += 1

    return stats


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("path", help="Target directory to scan")
    parser.add_argument("-n", "--dry-run", action="store_true", default=True,
                        help="Preview changes without executing (default: True)")
    parser.add_argument("-x", "--execute", action="store_true",
                        help="Execute changes (disables dry-run)")
    parser.add_argument("--ignore-hidden", action="store_true",
                        help="Treat folders with only hidden files as empty")
    parser.add_argument("--ignore-system", action="store_true",
                        help="Treat folders with only system files (.DS_Store, etc.) as empty")
    parser.add_argument("--clean-system-files", action="store_true",
                        help="Delete system files (Thumbs.db, .DS_Store) before removing folders")
    return parser.parse_args()


def main() -> None:
    """Main entry point."""
    args = parse_args()
    dry_run = not args.execute

    if not os.path.isdir(args.path):
        print(f"[ERROR] Not a directory: {args.path}")
        sys.exit(1)

    print(f"Scanning for empty folders: {args.path}")

    if args.ignore_hidden:
        print("  (Ignoring hidden files)")
    if args.ignore_system:
        print("  (Ignoring system files: {})".format(", ".join(sorted(IGNORABLE_FILES))))

    # Find empty folders
    empty_folders = find_empty_folders(
        args.path,
        ignore_hidden=args.ignore_hidden,
        ignore_system=args.ignore_system
    )

    if not empty_folders:
        print("\nNo empty folders found.")
        return

    print(f"\nFound {len(empty_folders)} empty folder(s):\n")

    if dry_run:
        print("!!! DRY RUN MODE - NO CHANGES WILL BE MADE !!!\n")

    # Remove empty folders
    stats = remove_empty_folders(
        empty_folders,
        clean_system_files=args.clean_system_files,
        dry_run=dry_run
    )

    # Print summary
    print(f"\n{'=' * 50}")
    print("SUMMARY")
    print(f"{'=' * 50}")
    print(f"Empty folders found:    {stats['folders_found']}")
    if not dry_run:
        print(f"Folders removed:        {stats['folders_removed']}")
        if args.clean_system_files:
            print(f"System files removed:   {stats['system_files_removed']}")
        if stats['errors'] > 0:
            print(f"Errors encountered:     {stats['errors']}")


if __name__ == "__main__":
    main()
