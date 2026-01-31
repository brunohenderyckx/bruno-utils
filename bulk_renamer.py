#!/usr/bin/env python3
"""
bulk_renamer.py - Rename multiple files using various patterns and rules.

Supports regex replacement, sequential numbering, case changes, date prefixes,
and text insertion/removal.

Usage:
    python bulk_renamer.py <target_path> --replace "old" "new"
    python bulk_renamer.py <target_path> --regex "IMG_(\\d+)" "Photo_\\1"
    python bulk_renamer.py <target_path> --sequential "image_" --start 1 --padding 3
    python bulk_renamer.py <target_path> --lowercase
    python bulk_renamer.py <target_path> --date-prefix
    python bulk_renamer.py <target_path> --remove-prefix "Copy of "
"""

import argparse
import os
import re
import sys
from datetime import datetime
from typing import List, Optional, Tuple


def get_files(
    root_path: str,
    extensions: Optional[List[str]] = None,
    recursive: bool = False
) -> List[str]:
    """Get list of files to rename."""
    files = []

    # Normalize extensions
    if extensions:
        extensions = [ext.lower() if ext.startswith('.') else f'.{ext.lower()}'
                      for ext in extensions]

    if recursive:
        for dirpath, _, filenames in os.walk(root_path):
            for filename in filenames:
                if extensions:
                    _, ext = os.path.splitext(filename)
                    if ext.lower() not in extensions:
                        continue
                files.append(os.path.join(dirpath, filename))
    else:
        for item in os.listdir(root_path):
            filepath = os.path.join(root_path, item)
            if os.path.isfile(filepath):
                if extensions:
                    _, ext = os.path.splitext(item)
                    if ext.lower() not in extensions:
                        continue
                files.append(filepath)

    files.sort()
    return files


def apply_replace(filename: str, old: str, new: str) -> str:
    """Simple string replacement."""
    return filename.replace(old, new)


def apply_regex(filename: str, pattern: str, replacement: str) -> str:
    """Regex-based replacement."""
    return re.sub(pattern, replacement, filename)


def apply_sequential(
    filename: str,
    prefix: str,
    number: int,
    padding: int = 3
) -> str:
    """Replace filename with sequential numbered name, keeping extension."""
    _, ext = os.path.splitext(filename)
    return f"{prefix}{str(number).zfill(padding)}{ext}"


def apply_case(filename: str, case: str) -> str:
    """Change filename case."""
    name, ext = os.path.splitext(filename)

    if case == "lower":
        name = name.lower()
    elif case == "upper":
        name = name.upper()
    elif case == "title":
        name = name.title()
    elif case == "capitalize":
        name = name.capitalize()

    # Optionally also change extension case
    return name + ext.lower()


def apply_date_prefix(filename: str, filepath: str, date_format: str = "%Y%m%d") -> str:
    """Add file modification date as prefix."""
    try:
        mtime = os.path.getmtime(filepath)
        date_str = datetime.fromtimestamp(mtime).strftime(date_format)
        return f"{date_str}_{filename}"
    except OSError:
        return filename


def apply_remove_prefix(filename: str, prefix: str) -> str:
    """Remove prefix from filename if present."""
    if filename.startswith(prefix):
        return filename[len(prefix):]
    return filename


def apply_remove_suffix(filename: str, suffix: str) -> str:
    """Remove suffix from filename (before extension) if present."""
    name, ext = os.path.splitext(filename)
    if name.endswith(suffix):
        name = name[:-len(suffix)]
    return name + ext


def apply_add_prefix(filename: str, prefix: str) -> str:
    """Add prefix to filename."""
    return prefix + filename


def apply_add_suffix(filename: str, suffix: str) -> str:
    """Add suffix to filename (before extension)."""
    name, ext = os.path.splitext(filename)
    return name + suffix + ext


def apply_spaces_to_underscores(filename: str) -> str:
    """Replace spaces with underscores."""
    return filename.replace(' ', '_')


def apply_underscores_to_spaces(filename: str) -> str:
    """Replace underscores with spaces."""
    return filename.replace('_', ' ')


def apply_strip_numbers(filename: str, position: str = "prefix") -> str:
    """Remove leading or trailing numbers from filename."""
    name, ext = os.path.splitext(filename)

    if position == "prefix":
        # Remove leading numbers and common separators
        name = re.sub(r'^[\d\s_\-\.]+', '', name)
    elif position == "suffix":
        # Remove trailing numbers and common separators
        name = re.sub(r'[\d\s_\-\.]+$', '', name)

    return name + ext if name else filename


def compute_renames(
    files: List[str],
    args: argparse.Namespace
) -> List[Tuple[str, str, str]]:
    """
    Compute new names for all files.
    Returns list of (old_path, new_path, new_name) tuples.
    """
    renames = []
    seq_counter = args.start if hasattr(args, 'start') and args.start else 1

    for filepath in files:
        dirpath = os.path.dirname(filepath)
        old_name = os.path.basename(filepath)
        new_name = old_name

        # Apply transformations in order
        if args.replace:
            new_name = apply_replace(new_name, args.replace[0], args.replace[1])

        if args.regex:
            new_name = apply_regex(new_name, args.regex[0], args.regex[1])

        if args.sequential:
            new_name = apply_sequential(
                new_name,
                args.sequential,
                seq_counter,
                args.padding
            )
            seq_counter += 1

        if args.lowercase:
            new_name = apply_case(new_name, "lower")
        elif args.uppercase:
            new_name = apply_case(new_name, "upper")
        elif args.titlecase:
            new_name = apply_case(new_name, "title")

        if args.date_prefix:
            new_name = apply_date_prefix(new_name, filepath, args.date_format)

        if args.remove_prefix:
            new_name = apply_remove_prefix(new_name, args.remove_prefix)

        if args.remove_suffix:
            new_name = apply_remove_suffix(new_name, args.remove_suffix)

        if args.add_prefix:
            new_name = apply_add_prefix(new_name, args.add_prefix)

        if args.add_suffix:
            new_name = apply_add_suffix(new_name, args.add_suffix)

        if args.spaces_to_underscores:
            new_name = apply_spaces_to_underscores(new_name)

        if args.underscores_to_spaces:
            new_name = apply_underscores_to_spaces(new_name)

        if args.strip_numbers:
            new_name = apply_strip_numbers(new_name, args.strip_numbers)

        # Only include if name actually changed
        if new_name != old_name:
            new_path = os.path.join(dirpath, new_name)
            renames.append((filepath, new_path, new_name))

    return renames


def check_conflicts(renames: List[Tuple[str, str, str]]) -> List[str]:
    """Check for naming conflicts."""
    conflicts = []
    new_paths = set()

    for old_path, new_path, _ in renames:
        # Check if new name already exists (and isn't the old file)
        if os.path.exists(new_path) and new_path != old_path:
            conflicts.append(f"Already exists: {new_path}")

        # Check for duplicate destinations
        if new_path in new_paths:
            conflicts.append(f"Duplicate target: {new_path}")
        new_paths.add(new_path)

    return conflicts


def execute_renames(
    renames: List[Tuple[str, str, str]],
    dry_run: bool = True
) -> dict:
    """Execute the file renames."""
    stats = {
        "total": len(renames),
        "renamed": 0,
        "errors": 0
    }

    for old_path, new_path, new_name in renames:
        old_name = os.path.basename(old_path)

        if dry_run:
            print(f"[DRY RUN] {old_name} -> {new_name}")
        else:
            try:
                os.rename(old_path, new_path)
                print(f"[RENAMED] {old_name} -> {new_name}")
                stats["renamed"] += 1
            except OSError as e:
                print(f"[ERROR] Cannot rename {old_name}: {e}")
                stats["errors"] += 1

    return stats


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("path", help="Target directory")
    parser.add_argument("-n", "--dry-run", action="store_true", default=True,
                        help="Preview changes without executing (default: True)")
    parser.add_argument("-x", "--execute", action="store_true",
                        help="Execute changes (disables dry-run)")
    parser.add_argument("-r", "--recursive", action="store_true",
                        help="Process subdirectories recursively")
    parser.add_argument("-e", "--extensions", nargs="+", metavar="EXT",
                        help="Filter by extensions (e.g., .jpg .png)")

    # Transformation options
    transform = parser.add_argument_group("Transformations (can combine multiple)")

    transform.add_argument("--replace", nargs=2, metavar=("OLD", "NEW"),
                           help="Replace OLD with NEW in filenames")
    transform.add_argument("--regex", nargs=2, metavar=("PATTERN", "REPL"),
                           help="Regex replacement (use \\1, \\2 for groups)")

    transform.add_argument("--sequential", metavar="PREFIX",
                           help="Rename to PREFIX001, PREFIX002, etc.")
    transform.add_argument("--start", type=int, default=1,
                           help="Starting number for sequential (default: 1)")
    transform.add_argument("--padding", type=int, default=3,
                           help="Zero-padding for sequential (default: 3)")

    transform.add_argument("--lowercase", action="store_true",
                           help="Convert to lowercase")
    transform.add_argument("--uppercase", action="store_true",
                           help="Convert to UPPERCASE")
    transform.add_argument("--titlecase", action="store_true",
                           help="Convert to Title Case")

    transform.add_argument("--date-prefix", action="store_true",
                           help="Add file date as prefix (YYYYMMDD_)")
    transform.add_argument("--date-format", default="%Y%m%d",
                           help="Date format for --date-prefix (default: %%Y%%m%%d)")

    transform.add_argument("--add-prefix", metavar="TEXT",
                           help="Add prefix to filenames")
    transform.add_argument("--add-suffix", metavar="TEXT",
                           help="Add suffix before extension")
    transform.add_argument("--remove-prefix", metavar="TEXT",
                           help="Remove prefix from filenames")
    transform.add_argument("--remove-suffix", metavar="TEXT",
                           help="Remove suffix before extension")

    transform.add_argument("--spaces-to-underscores", action="store_true",
                           help="Replace spaces with underscores")
    transform.add_argument("--underscores-to-spaces", action="store_true",
                           help="Replace underscores with spaces")

    transform.add_argument("--strip-numbers", choices=["prefix", "suffix"],
                           help="Remove leading/trailing numbers")

    return parser.parse_args()


def main() -> None:
    """Main entry point."""
    args = parse_args()
    dry_run = not args.execute

    if not os.path.isdir(args.path):
        print(f"[ERROR] Not a directory: {args.path}")
        sys.exit(1)

    # Check that at least one transformation is specified
    transforms = [
        args.replace, args.regex, args.sequential,
        args.lowercase, args.uppercase, args.titlecase,
        args.date_prefix, args.add_prefix, args.add_suffix,
        args.remove_prefix, args.remove_suffix,
        args.spaces_to_underscores, args.underscores_to_spaces,
        args.strip_numbers
    ]
    if not any(transforms):
        print("[ERROR] No transformation specified. Use --help for options.")
        sys.exit(1)

    # Get files
    files = get_files(args.path, args.extensions, args.recursive)

    if not files:
        print("No matching files found.")
        return

    print(f"Found {len(files)} file(s) to process")

    # Compute renames
    renames = compute_renames(files, args)

    if not renames:
        print("No files would be renamed (names unchanged).")
        return

    # Check for conflicts
    conflicts = check_conflicts(renames)
    if conflicts:
        print("\n[ERROR] Naming conflicts detected:")
        for conflict in conflicts:
            print(f"  - {conflict}")
        print("\nAborting to prevent data loss.")
        sys.exit(1)

    # Execute
    if dry_run:
        print(f"\n!!! DRY RUN MODE - NO CHANGES WILL BE MADE !!!\n")

    stats = execute_renames(renames, dry_run)

    # Summary
    print(f"\n{'=' * 50}")
    print("SUMMARY")
    print(f"{'=' * 50}")
    print(f"Files to rename: {stats['total']}")
    if not dry_run:
        print(f"Successfully renamed: {stats['renamed']}")
        if stats['errors'] > 0:
            print(f"Errors: {stats['errors']}")


if __name__ == "__main__":
    main()
