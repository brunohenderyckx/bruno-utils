#!/usr/bin/env python3
"""
symlink_finder.py - Find and analyze symbolic links.

Identifies broken symlinks, circular references, and provides options to
fix or remove problematic links.

Usage:
    python symlink_finder.py <target_path>
    python symlink_finder.py <target_path> --broken-only
    python symlink_finder.py <target_path> --delete-broken --execute
    python symlink_finder.py <target_path> --export links.json
"""

import argparse
import json
import os
import sys
from datetime import datetime
from typing import Dict, List, Optional, Set


def get_link_info(link_path: str) -> Dict:
    """Get detailed information about a symlink."""
    info = {
        'path': link_path,
        'name': os.path.basename(link_path),
        'target': None,
        'target_abs': None,
        'status': 'unknown',
        'is_dir': False,
        'target_type': None,
        'issues': []
    }

    try:
        # Get the target (may be relative)
        target = os.readlink(link_path)
        info['target'] = target

        # Resolve to absolute path
        if os.path.isabs(target):
            target_abs = target
        else:
            target_abs = os.path.normpath(
                os.path.join(os.path.dirname(link_path), target)
            )
        info['target_abs'] = target_abs

        # Check if target exists
        if os.path.exists(link_path):  # follows symlinks
            info['status'] = 'valid'
            info['is_dir'] = os.path.isdir(link_path)
            info['target_type'] = 'directory' if info['is_dir'] else 'file'
        else:
            info['status'] = 'broken'
            info['issues'].append('target_missing')

    except OSError as e:
        info['status'] = 'error'
        info['issues'].append(f'read_error: {e}')

    return info


def detect_circular_links(links: List[Dict]) -> Set[str]:
    """Detect circular symlink references."""
    circular = set()

    for link_info in links:
        if link_info['status'] != 'valid':
            continue

        visited = set()
        current = link_info['path']

        while True:
            if current in visited:
                circular.add(link_info['path'])
                break

            visited.add(current)

            if not os.path.islink(current):
                break

            try:
                target = os.readlink(current)
                if not os.path.isabs(target):
                    target = os.path.normpath(
                        os.path.join(os.path.dirname(current), target)
                    )
                current = target
            except OSError:
                break

            # Safety limit
            if len(visited) > 100:
                circular.add(link_info['path'])
                break

    return circular


def scan_symlinks(root_path: str, recursive: bool = True) -> List[Dict]:
    """Scan directory for symbolic links."""
    links = []

    if recursive:
        for dirpath, dirnames, filenames in os.walk(root_path, followlinks=False):
            # Check directories
            for dirname in dirnames:
                full_path = os.path.join(dirpath, dirname)
                if os.path.islink(full_path):
                    links.append(get_link_info(full_path))

            # Check files
            for filename in filenames:
                full_path = os.path.join(dirpath, filename)
                if os.path.islink(full_path):
                    links.append(get_link_info(full_path))
    else:
        for item in os.listdir(root_path):
            full_path = os.path.join(root_path, item)
            if os.path.islink(full_path):
                links.append(get_link_info(full_path))

    return links


def print_report(
    links: List[Dict],
    circular: Set[str],
    show_all: bool = True
) -> None:
    """Print symlink analysis report."""
    valid = [l for l in links if l['status'] == 'valid']
    broken = [l for l in links if l['status'] == 'broken']
    errors = [l for l in links if l['status'] == 'error']

    print(f"\n{'=' * 70}")
    print("SYMBOLIC LINK REPORT")
    print(f"{'=' * 70}")
    print(f"Total symlinks found: {len(links)}")
    print(f"  Valid:              {len(valid)}")
    print(f"  Broken:             {len(broken)}")
    print(f"  Errors:             {len(errors)}")
    print(f"  Circular:           {len(circular)}")
    print(f"{'=' * 70}\n")

    # Show broken links
    if broken:
        print("BROKEN SYMLINKS:")
        print("-" * 70)
        for link in broken:
            print(f"  {link['path']}")
            print(f"    -> {link['target']} (MISSING)")
        print()

    # Show circular links
    if circular:
        print("CIRCULAR SYMLINKS:")
        print("-" * 70)
        for path in sorted(circular):
            print(f"  {path}")
        print()

    # Show errors
    if errors:
        print("ERROR READING SYMLINKS:")
        print("-" * 70)
        for link in errors:
            print(f"  {link['path']}")
            print(f"    Issues: {', '.join(link['issues'])}")
        print()

    # Show valid links if requested
    if show_all and valid:
        print("VALID SYMLINKS:")
        print("-" * 70)
        for link in valid[:20]:  # Limit output
            target_type = f"[{link['target_type']}]" if link['target_type'] else ""
            print(f"  {link['path']}")
            print(f"    -> {link['target']} {target_type}")
        if len(valid) > 20:
            print(f"  ... and {len(valid) - 20} more")
        print()


def delete_links(
    links: List[Dict],
    dry_run: bool = True
) -> Dict:
    """Delete specified symlinks."""
    stats = {
        'total': len(links),
        'deleted': 0,
        'errors': 0
    }

    for link in links:
        if dry_run:
            print(f"[DRY RUN] Would delete: {link['path']}")
            print(f"          Target was: {link['target']}")
        else:
            try:
                os.unlink(link['path'])
                print(f"[DELETED] {link['path']}")
                stats['deleted'] += 1
            except OSError as e:
                print(f"[ERROR] Cannot delete {link['path']}: {e}")
                stats['errors'] += 1

    return stats


def fix_relative_links(
    links: List[Dict],
    make_absolute: bool = False,
    dry_run: bool = True
) -> Dict:
    """Convert between relative and absolute symlinks."""
    stats = {
        'total': 0,
        'fixed': 0,
        'errors': 0
    }

    for link in links:
        if link['status'] != 'valid':
            continue

        current_is_abs = os.path.isabs(link['target'])

        if make_absolute and not current_is_abs:
            new_target = link['target_abs']
            stats['total'] += 1
        elif not make_absolute and current_is_abs:
            # Convert to relative
            try:
                new_target = os.path.relpath(
                    link['target_abs'],
                    os.path.dirname(link['path'])
                )
                stats['total'] += 1
            except ValueError:
                continue
        else:
            continue

        if dry_run:
            print(f"[DRY RUN] {link['path']}")
            print(f"          {link['target']} -> {new_target}")
        else:
            try:
                os.unlink(link['path'])
                os.symlink(new_target, link['path'])
                print(f"[FIXED] {link['path']}")
                print(f"        {link['target']} -> {new_target}")
                stats['fixed'] += 1
            except OSError as e:
                print(f"[ERROR] {link['path']}: {e}")
                stats['errors'] += 1

    return stats


def export_report(
    links: List[Dict],
    circular: Set[str],
    output_file: str
) -> None:
    """Export report to JSON."""
    report = {
        'scan_date': datetime.now().isoformat(),
        'summary': {
            'total': len(links),
            'valid': len([l for l in links if l['status'] == 'valid']),
            'broken': len([l for l in links if l['status'] == 'broken']),
            'errors': len([l for l in links if l['status'] == 'error']),
            'circular': len(circular)
        },
        'circular_links': sorted(circular),
        'links': links
    }

    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=2)

    print(f"[SUCCESS] Report exported to: {output_file}")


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

    filter_group = parser.add_argument_group("Filtering")
    filter_group.add_argument("--broken-only", action="store_true",
                              help="Only show broken symlinks")
    filter_group.add_argument("--valid-only", action="store_true",
                              help="Only show valid symlinks")

    action_group = parser.add_argument_group("Actions")
    action_group.add_argument("--delete-broken", action="store_true",
                              help="Delete broken symlinks")
    action_group.add_argument("--make-absolute", action="store_true",
                              help="Convert relative symlinks to absolute")
    action_group.add_argument("--make-relative", action="store_true",
                              help="Convert absolute symlinks to relative")

    parser.add_argument("--export", metavar="FILE",
                        help="Export report to JSON file")

    return parser.parse_args()


def main() -> None:
    """Main entry point."""
    args = parse_args()
    dry_run = not args.execute
    recursive = not args.no_recursive

    if not os.path.isdir(args.path):
        print(f"[ERROR] Not a directory: {args.path}")
        sys.exit(1)

    print(f"Scanning for symbolic links: {args.path}")
    if recursive:
        print("  (Including subdirectories)")

    # Scan for symlinks
    links = scan_symlinks(args.path, recursive)

    if not links:
        print("\nNo symbolic links found.")
        return

    # Detect circular references
    circular = detect_circular_links(links)

    # Mark circular links
    for link in links:
        if link['path'] in circular:
            link['issues'].append('circular_reference')

    # Filter if requested
    if args.broken_only:
        links = [l for l in links if l['status'] == 'broken']
    elif args.valid_only:
        links = [l for l in links if l['status'] == 'valid']

    # Print report
    show_all = not (args.broken_only or args.delete_broken)
    print_report(links, circular, show_all=show_all)

    # Execute actions
    if args.delete_broken:
        broken = [l for l in links if l['status'] == 'broken']
        if broken:
            if dry_run:
                print("!!! DRY RUN MODE - NO CHANGES WILL BE MADE !!!\n")

            stats = delete_links(broken, dry_run)

            if not dry_run:
                print(f"\nDeleted: {stats['deleted']}")
                if stats['errors']:
                    print(f"Errors: {stats['errors']}")
        else:
            print("No broken symlinks to delete.")

    if args.make_absolute or args.make_relative:
        if dry_run:
            print("!!! DRY RUN MODE - NO CHANGES WILL BE MADE !!!\n")

        stats = fix_relative_links(
            links,
            make_absolute=args.make_absolute,
            dry_run=dry_run
        )

        if stats['total'] > 0:
            if not dry_run:
                print(f"\nConverted: {stats['fixed']}")
                if stats['errors']:
                    print(f"Errors: {stats['errors']}")
        else:
            print("No symlinks need conversion.")

    # Export if requested
    if args.export:
        export_report(links, circular, args.export)


if __name__ == "__main__":
    main()
