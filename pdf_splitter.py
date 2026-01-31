#!/usr/bin/env python3
"""
pdf_splitter.py - Split a PDF into individual pages or page ranges.

Extract specific pages or split into individual page files.

Usage:
    python pdf_splitter.py document.pdf --all                    # Split into individual pages
    python pdf_splitter.py document.pdf --pages 1-5              # Extract pages 1-5
    python pdf_splitter.py document.pdf --pages 1,3,5-10         # Extract specific pages
    python pdf_splitter.py document.pdf --all -o ./output_folder

Requires: pypdf (pip install pypdf)
"""

import argparse
import os
import re
import sys
from typing import List, Set

try:
    from pypdf import PdfReader, PdfWriter
except ImportError:
    print("[ERROR] pypdf is required. Install with: pip install pypdf")
    sys.exit(1)


def parse_page_ranges(page_spec: str, max_pages: int) -> List[int]:
    """
    Parse page specification into list of page numbers (0-indexed).
    Supports: "1,3,5" or "1-10" or "1-5,8,10-12"
    """
    pages: Set[int] = set()

    for part in page_spec.split(','):
        part = part.strip()
        if '-' in part:
            match = re.match(r'(\d+)-(\d+)', part)
            if match:
                start = int(match.group(1))
                end = int(match.group(2))
                for p in range(start, end + 1):
                    if 1 <= p <= max_pages:
                        pages.add(p - 1)  # Convert to 0-indexed
        else:
            p = int(part)
            if 1 <= p <= max_pages:
                pages.add(p - 1)

    return sorted(pages)


def split_all_pages(reader: PdfReader, output_dir: str, base_name: str) -> int:
    """Split PDF into individual page files."""
    total_pages = len(reader.pages)
    padding = len(str(total_pages))

    for i, page in enumerate(reader.pages):
        writer = PdfWriter()
        writer.add_page(page)

        page_num = str(i + 1).zfill(padding)
        output_path = os.path.join(output_dir, f"{base_name}_page{page_num}.pdf")

        with open(output_path, 'wb') as f:
            writer.write(f)

        print(f"  Created: {os.path.basename(output_path)}")

    return total_pages


def extract_pages(reader: PdfReader, pages: List[int], output_path: str) -> int:
    """Extract specific pages to a new PDF."""
    writer = PdfWriter()

    for page_idx in pages:
        writer.add_page(reader.pages[page_idx])

    with open(output_path, 'wb') as f:
        writer.write(f)

    return len(pages)


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("input", help="Input PDF file")

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all", "-a", action="store_true",
                       help="Split into individual pages")
    group.add_argument("--pages", "-p",
                       help="Page ranges to extract (e.g., 1-5 or 1,3,5-10)")

    parser.add_argument("--output", "-o",
                        help="Output folder (for --all) or output file (for --pages)")
    return parser.parse_args()


def main() -> None:
    """Main entry point."""
    args = parse_args()

    if not os.path.isfile(args.input):
        print(f"[ERROR] File not found: {args.input}")
        sys.exit(1)

    try:
        reader = PdfReader(args.input)
    except Exception as e:
        print(f"[ERROR] Cannot read PDF: {e}")
        sys.exit(1)

    total_pages = len(reader.pages)
    base_name = os.path.splitext(os.path.basename(args.input))[0]

    print(f"Input: {args.input} ({total_pages} pages)")

    if args.all:
        # Split into individual pages
        output_dir = args.output or os.path.dirname(args.input) or '.'
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)

        print(f"Splitting into individual pages...")
        count = split_all_pages(reader, output_dir, base_name)
        print(f"\n[SUCCESS] Created {count} PDF files in: {output_dir}")

    else:
        # Extract specific pages
        pages = parse_page_ranges(args.pages, total_pages)
        if not pages:
            print(f"[ERROR] No valid pages in range: {args.pages}")
            sys.exit(1)

        output_path = args.output or f"{base_name}_extracted.pdf"
        print(f"Extracting pages: {', '.join(str(p+1) for p in pages)}")

        count = extract_pages(reader, pages, output_path)
        print(f"\n[SUCCESS] Created: {output_path} ({count} pages)")


if __name__ == "__main__":
    main()
