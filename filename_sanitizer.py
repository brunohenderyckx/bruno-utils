#!/usr/bin/env python3
"""
filename_sanitizer.py - Clean up problematic filenames.

Fixes common filename issues: special characters, encoding problems,
excessive length, leading/trailing spaces, and more.

Usage:
    python filename_sanitizer.py <target_path>
    python filename_sanitizer.py <target_path> --execute
    python filename_sanitizer.py <target_path> --aggressive
    python filename_sanitizer.py <target_path> --max-length 100
"""

import argparse
import os
import re
import sys
import unicodedata
from typing import Dict, List, Optional, Tuple


# Characters not allowed in Windows filenames
WINDOWS_INVALID = '<>:"/\\|?*'

# Characters that can cause issues across platforms
PROBLEMATIC_CHARS = '\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f'

# Reserved Windows filenames
WINDOWS_RESERVED = {
    'CON', 'PRN', 'AUX', 'NUL',
    'COM1', 'COM2', 'COM3', 'COM4', 'COM5', 'COM6', 'COM7', 'COM8', 'COM9',
    'LPT1', 'LPT2', 'LPT3', 'LPT4', 'LPT5', 'LPT6', 'LPT7', 'LPT8', 'LPT9'
}


def detect_issues(filename: str, max_length: int = 255) -> List[str]:
    """Detect issues with a filename."""
    issues = []
    name, ext = os.path.splitext(filename)

    # Check for invalid characters
    for char in WINDOWS_INVALID:
        if char in filename:
            issues.append(f"invalid_char:{repr(char)}")

    # Check for control characters
    for char in PROBLEMATIC_CHARS:
        if char in filename:
            issues.append("control_chars")
            break

    # Check for non-ASCII characters
    try:
        filename.encode('ascii')
    except UnicodeEncodeError:
        issues.append("non_ascii")

    # Check for leading/trailing spaces or dots
    if filename != filename.strip():
        issues.append("leading_trailing_spaces")
    if name.startswith('.') and len(name) > 1 and not name[1:].startswith('.'):
        pass  # Hidden files are OK
    elif name.endswith('.'):
        issues.append("trailing_dot")

    # Check for multiple consecutive spaces
    if '  ' in filename:
        issues.append("multiple_spaces")

    # Check for multiple consecutive dots
    if '..' in name:
        issues.append("multiple_dots")

    # Check for reserved names (Windows)
    name_upper = name.upper()
    if name_upper in WINDOWS_RESERVED:
        issues.append("reserved_name")

    # Check length
    if len(filename) > max_length:
        issues.append(f"too_long:{len(filename)}")

    # Check for problematic leading characters
    if filename.startswith('-'):
        issues.append("leading_dash")
    if filename.startswith(' '):
        issues.append("leading_space")

    # Check for URL-encoded characters
    if '%' in filename and re.search(r'%[0-9A-Fa-f]{2}', filename):
        issues.append("url_encoded")

    # Check for HTML entities
    if '&' in filename and re.search(r'&[a-zA-Z]+;|&#\d+;', filename):
        issues.append("html_entities")

    return issues


def sanitize_filename(
    filename: str,
    max_length: int = 255,
    aggressive: bool = False,
    preserve_unicode: bool = True,
    replacement: str = '_'
) -> str:
    """Sanitize a filename."""
    name, ext = os.path.splitext(filename)

    # Decode URL-encoded characters
    try:
        from urllib.parse import unquote
        name = unquote(name)
    except ImportError:
        pass

    # Decode HTML entities
    try:
        import html
        name = html.unescape(name)
    except ImportError:
        pass

    # Normalize unicode (NFC form)
    name = unicodedata.normalize('NFC', name)

    # Handle non-ASCII characters
    if aggressive or not preserve_unicode:
        # Transliterate to ASCII
        name = unicodedata.normalize('NFKD', name)
        name = name.encode('ascii', 'ignore').decode('ascii')
    else:
        # Just remove truly problematic unicode
        name = ''.join(c for c in name if unicodedata.category(c) != 'Cc')

    # Remove control characters
    name = ''.join(c for c in name if c not in PROBLEMATIC_CHARS)

    # Replace invalid characters
    for char in WINDOWS_INVALID:
        name = name.replace(char, replacement)

    # Replace multiple spaces with single space
    name = re.sub(r'\s+', ' ', name)

    # Replace multiple dots with single dot
    name = re.sub(r'\.{2,}', '.', name)

    # Replace multiple underscores/dashes with single
    if aggressive:
        name = re.sub(r'[_\-]{2,}', replacement, name)

    # Strip leading/trailing spaces and dots
    name = name.strip(' .')

    # Handle leading dash
    if name.startswith('-'):
        name = replacement + name[1:]

    # Handle reserved names
    if name.upper() in WINDOWS_RESERVED:
        name = replacement + name

    # Ensure we have a valid name
    if not name:
        name = 'unnamed'

    # Handle length (preserve extension)
    ext = ext[:10]  # Limit extension length too
    max_name_length = max_length - len(ext)
    if len(name) > max_name_length:
        name = name[:max_name_length].rstrip(' .')

    return name + ext


def scan_files(root_path: str, recursive: bool = True) -> List[Dict]:
    """Scan directory for files with problematic names."""
    files = []

    if recursive:
        for dirpath, dirnames, filenames in os.walk(root_path):
            # Also check directory names
            for dirname in dirnames:
                full_path = os.path.join(dirpath, dirname)
                issues = detect_issues(dirname)
                if issues:
                    files.append({
                        'path': full_path,
                        'name': dirname,
                        'is_dir': True,
                        'issues': issues
                    })

            for filename in filenames:
                full_path = os.path.join(dirpath, filename)
                issues = detect_issues(filename)
                if issues:
                    files.append({
                        'path': full_path,
                        'name': filename,
                        'is_dir': False,
                        'issues': issues
                    })
    else:
        for item in os.listdir(root_path):
            full_path = os.path.join(root_path, item)
            issues = detect_issues(item)
            if issues:
                files.append({
                    'path': full_path,
                    'name': item,
                    'is_dir': os.path.isdir(full_path),
                    'issues': issues
                })

    # Sort so deeper paths come first (for safe renaming)
    files.sort(key=lambda x: x['path'].count(os.sep), reverse=True)

    return files


def print_report(problematic: List[Dict]) -> None:
    """Print report of problematic filenames."""
    # Group by issue type
    by_issue = {}
    for item in problematic:
        for issue in item['issues']:
            issue_type = issue.split(':')[0]
            if issue_type not in by_issue:
                by_issue[issue_type] = []
            by_issue[issue_type].append(item)

    print(f"\n{'=' * 70}")
    print("FILENAME ISSUES REPORT")
    print(f"{'=' * 70}")
    print(f"Total problematic items: {len(problematic)}")
    print()

    print("Issues by type:")
    for issue_type, items in sorted(by_issue.items()):
        # Deduplicate items
        unique = len(set(i['path'] for i in items))
        print(f"  {issue_type}: {unique} items")

    print(f"\n{'=' * 70}")
    print("PROBLEMATIC FILES/FOLDERS")
    print(f"{'=' * 70}\n")

    for item in problematic[:30]:  # Limit output
        item_type = "[DIR] " if item['is_dir'] else "[FILE]"
        print(f"{item_type} {item['name']}")
        print(f"       Issues: {', '.join(item['issues'])}")
        print(f"       Path: {os.path.dirname(item['path'])}")
        print()

    if len(problematic) > 30:
        print(f"... and {len(problematic) - 30} more items")


def fix_filenames(
    problematic: List[Dict],
    max_length: int = 255,
    aggressive: bool = False,
    dry_run: bool = True
) -> Dict:
    """Fix problematic filenames."""
    stats = {
        'total': len(problematic),
        'fixed': 0,
        'skipped': 0,
        'errors': 0
    }

    for item in problematic:
        old_path = item['path']
        old_name = item['name']

        new_name = sanitize_filename(
            old_name,
            max_length=max_length,
            aggressive=aggressive
        )

        if new_name == old_name:
            stats['skipped'] += 1
            continue

        new_path = os.path.join(os.path.dirname(old_path), new_name)

        # Check for collision
        if os.path.exists(new_path) and new_path != old_path:
            base, ext = os.path.splitext(new_path)
            counter = 1
            while os.path.exists(new_path):
                new_path = f"{base}_{counter}{ext}"
                counter += 1
            new_name = os.path.basename(new_path)

        if dry_run:
            print(f"[DRY RUN] {old_name}")
            print(f"       -> {new_name}")
            print(f"          Issues: {', '.join(item['issues'])}")
        else:
            try:
                os.rename(old_path, new_path)
                print(f"[FIXED] {old_name} -> {new_name}")
                stats['fixed'] += 1
            except OSError as e:
                print(f"[ERROR] Cannot rename {old_name}: {e}")
                stats['errors'] += 1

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
    parser.add_argument("-r", "--recursive", action="store_true", default=True,
                        help="Scan subdirectories (default: True)")
    parser.add_argument("--no-recursive", action="store_true",
                        help="Only scan top-level directory")

    parser.add_argument("--fix", action="store_true",
                        help="Fix problematic filenames")
    parser.add_argument("--aggressive", action="store_true",
                        help="Aggressive sanitization (removes all non-ASCII)")
    parser.add_argument("--max-length", type=int, default=255,
                        help="Maximum filename length (default: 255)")
    parser.add_argument("--report-only", action="store_true",
                        help="Only show report, don't fix")

    return parser.parse_args()


def main() -> None:
    """Main entry point."""
    args = parse_args()
    dry_run = not args.execute
    recursive = not args.no_recursive

    if not os.path.isdir(args.path):
        print(f"[ERROR] Not a directory: {args.path}")
        sys.exit(1)

    print(f"Scanning for problematic filenames: {args.path}")
    if recursive:
        print("  (Including subdirectories)")

    # Scan for problems
    problematic = scan_files(args.path, recursive)

    if not problematic:
        print("\nNo problematic filenames found.")
        return

    # Print report
    print_report(problematic)

    # Fix if requested
    if args.report_only:
        return

    if args.fix:
        if dry_run:
            print("\n!!! DRY RUN MODE - NO CHANGES WILL BE MADE !!!\n")

        stats = fix_filenames(
            problematic,
            max_length=args.max_length,
            aggressive=args.aggressive,
            dry_run=dry_run
        )

        print(f"\n{'=' * 40}")
        print("SUMMARY")
        print(f"{'=' * 40}")
        print(f"Items found:   {stats['total']}")
        if not dry_run:
            print(f"Fixed:         {stats['fixed']}")
            print(f"Skipped:       {stats['skipped']}")
            if stats['errors']:
                print(f"Errors:        {stats['errors']}")
    else:
        print("\nUse --fix to sanitize problematic filenames.")
        print("Use --fix --execute to apply changes.")


if __name__ == "__main__":
    main()
