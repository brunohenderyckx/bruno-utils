#!/usr/bin/env python3
"""
markdown_table_generator.py - Convert CSV files to Markdown tables.

Useful for quickly generating documentation tables from spreadsheet data.

Usage:
    python markdown_table_generator.py data.csv
    python markdown_table_generator.py data.csv -o table.md
    python markdown_table_generator.py data.csv --align left,center,right
    python markdown_table_generator.py data.csv --no-header
"""

import argparse
import csv
import os
import sys
from typing import List, Optional


def read_csv(filepath: str, delimiter: str = ',') -> List[List[str]]:
    """Read CSV file and return rows as list of lists."""
    rows = []
    with open(filepath, 'r', encoding='utf-8', newline='') as f:
        reader = csv.reader(f, delimiter=delimiter)
        for row in reader:
            rows.append(row)
    return rows


def generate_markdown_table(
    rows: List[List[str]],
    has_header: bool = True,
    alignments: Optional[List[str]] = None
) -> str:
    """Convert rows to a Markdown table string."""
    if not rows:
        return ""

    # Determine column count and widths
    col_count = max(len(row) for row in rows)
    col_widths = [0] * col_count

    for row in rows:
        for i, cell in enumerate(row):
            col_widths[i] = max(col_widths[i], len(cell))

    # Minimum width of 3 for separator
    col_widths = [max(w, 3) for w in col_widths]

    # Default alignments
    if not alignments:
        alignments = ['left'] * col_count
    while len(alignments) < col_count:
        alignments.append('left')

    def format_row(row: List[str]) -> str:
        cells = []
        for i in range(col_count):
            cell = row[i] if i < len(row) else ""
            cells.append(cell.ljust(col_widths[i]))
        return "| " + " | ".join(cells) + " |"

    def make_separator() -> str:
        seps = []
        for i in range(col_count):
            width = col_widths[i]
            align = alignments[i] if i < len(alignments) else 'left'

            if align == 'center':
                seps.append(':' + '-' * (width - 2) + ':')
            elif align == 'right':
                seps.append('-' * (width - 1) + ':')
            else:  # left
                seps.append('-' * width)
        return "| " + " | ".join(seps) + " |"

    lines = []

    if has_header and len(rows) > 1:
        lines.append(format_row(rows[0]))
        lines.append(make_separator())
        for row in rows[1:]:
            lines.append(format_row(row))
    else:
        # No header - create a generic one
        if has_header:
            lines.append(format_row(rows[0]))
            lines.append(make_separator())
        else:
            header = [f"Col{i+1}" for i in range(col_count)]
            lines.append(format_row(header))
            lines.append(make_separator())
            for row in rows:
                lines.append(format_row(row))

    return "\n".join(lines)


def parse_alignments(align_str: str) -> List[str]:
    """Parse alignment string into list."""
    valid = {'left', 'center', 'right', 'l', 'c', 'r'}
    alignments = []

    for a in align_str.split(','):
        a = a.strip().lower()
        if a in ('l', 'left'):
            alignments.append('left')
        elif a in ('c', 'center'):
            alignments.append('center')
        elif a in ('r', 'right'):
            alignments.append('right')
        else:
            alignments.append('left')

    return alignments


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("input", help="Input CSV file")
    parser.add_argument("--output", "-o",
                        help="Output file (default: print to stdout)")
    parser.add_argument("--delimiter", "-d", default=',',
                        help="CSV delimiter (default: comma)")
    parser.add_argument("--align", "-a",
                        help="Column alignments: left,center,right (or l,c,r)")
    parser.add_argument("--no-header", action="store_true",
                        help="CSV has no header row, generate column names")
    return parser.parse_args()


def main() -> None:
    """Main entry point."""
    args = parse_args()

    if not os.path.isfile(args.input):
        print(f"[ERROR] File not found: {args.input}")
        sys.exit(1)

    try:
        rows = read_csv(args.input, args.delimiter)
    except Exception as e:
        print(f"[ERROR] Cannot read CSV: {e}")
        sys.exit(1)

    if not rows:
        print("[ERROR] CSV file is empty")
        sys.exit(1)

    alignments = parse_alignments(args.align) if args.align else None

    table = generate_markdown_table(
        rows,
        has_header=not args.no_header,
        alignments=alignments
    )

    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(table + "\n")
        print(f"[SUCCESS] Written to: {args.output}")
    else:
        print(table)


if __name__ == "__main__":
    main()
