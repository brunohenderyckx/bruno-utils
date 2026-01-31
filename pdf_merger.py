#!/usr/bin/env python3
"""
pdf_merger.py - Merge multiple PDFs into a single document.

Combines PDF files from a folder or specified list into one PDF.

Usage:
    python pdf_merger.py <folder> -o combined.pdf
    python pdf_merger.py <folder> -o combined.pdf --sort name
    python pdf_merger.py file1.pdf file2.pdf file3.pdf -o merged.pdf

Requires: pypdf (pip install pypdf)
"""

import argparse
import os
import sys
from typing import List

try:
    from pypdf import PdfReader, PdfWriter
except ImportError:
    print("[ERROR] pypdf is required. Install with: pip install pypdf")
    sys.exit(1)


def get_pdf_files(path: str, sort_by: str = 'name') -> List[str]:
    """Get all PDF files from a directory."""
    if os.path.isfile(path):
        return [path] if path.lower().endswith('.pdf') else []

    pdf_files = []
    for filename in os.listdir(path):
        if filename.lower().endswith('.pdf'):
            pdf_files.append(os.path.join(path, filename))

    if sort_by == 'name':
        pdf_files.sort(key=lambda x: os.path.basename(x).lower())
    elif sort_by == 'date':
        pdf_files.sort(key=lambda x: os.path.getmtime(x))
    elif sort_by == 'size':
        pdf_files.sort(key=lambda x: os.path.getsize(x))

    return pdf_files


def merge_pdfs(pdf_files: List[str], output_path: str) -> int:
    """
    Merge multiple PDFs into one.
    Returns total page count.
    """
    writer = PdfWriter()
    total_pages = 0

    for pdf_path in pdf_files:
        try:
            reader = PdfReader(pdf_path)
            page_count = len(reader.pages)
            print(f"  Adding: {os.path.basename(pdf_path)} ({page_count} pages)")

            for page in reader.pages:
                writer.add_page(page)

            total_pages += page_count
        except Exception as e:
            print(f"  [WARN] Skipping {os.path.basename(pdf_path)}: {e}")
            continue

    with open(output_path, 'wb') as output_file:
        writer.write(output_file)

    return total_pages


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("inputs", nargs="+",
                        help="Folder containing PDFs or individual PDF files")
    parser.add_argument("--output", "-o", required=True,
                        help="Output PDF filename")
    parser.add_argument("--sort", "-s", choices=['name', 'date', 'size'],
                        default='name', help="Sort order for PDFs (default: name)")
    return parser.parse_args()


def main() -> None:
    """Main entry point."""
    args = parse_args()

    # Collect all PDF files
    pdf_files = []
    for input_path in args.inputs:
        if os.path.isdir(input_path):
            pdf_files.extend(get_pdf_files(input_path, args.sort))
        elif os.path.isfile(input_path) and input_path.lower().endswith('.pdf'):
            pdf_files.append(input_path)
        else:
            print(f"[WARN] Skipping: {input_path}")

    if not pdf_files:
        print("[ERROR] No PDF files found")
        sys.exit(1)

    print(f"Merging {len(pdf_files)} PDFs...")

    total_pages = merge_pdfs(pdf_files, args.output)

    print(f"\n[SUCCESS] Created: {args.output}")
    print(f"  Total pages: {total_pages}")
    print(f"  File size: {os.path.getsize(args.output) / 1024:.1f} KB")


if __name__ == "__main__":
    main()
