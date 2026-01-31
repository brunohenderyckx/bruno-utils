#!/usr/bin/env python3
"""
extension_fixer.py - Detect and fix files with wrong or missing extensions.

Uses file signatures (magic bytes) to identify true file types and correct
mismatched extensions. Can also add extensions to files without them.

Usage:
    python extension_fixer.py <target_path>
    python extension_fixer.py <target_path> --fix --execute
    python extension_fixer.py <target_path> --missing-only
    python extension_fixer.py <target_path> --wrong-only
"""

import argparse
import json
import os
import sys
from typing import Dict, List, Optional, Tuple


# File signatures (magic bytes) mapped to extensions
# Format: (bytes_to_read, {signature_hex: extension})
FILE_SIGNATURES: Dict[bytes, str] = {
    # Images
    b'\xFF\xD8\xFF': '.jpg',
    b'\x89PNG\r\n\x1a\n': '.png',
    b'GIF87a': '.gif',
    b'GIF89a': '.gif',
    b'RIFF': '.webp',  # Need additional check for WEBP
    b'BM': '.bmp',
    b'\x00\x00\x01\x00': '.ico',
    b'\x00\x00\x02\x00': '.cur',
    b'II*\x00': '.tif',  # TIFF little-endian
    b'MM\x00*': '.tif',  # TIFF big-endian

    # Documents
    b'%PDF': '.pdf',
    b'PK\x03\x04': '.zip',  # Also docx, xlsx, pptx, epub, jar
    b'\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1': '.doc',  # OLE2 (doc, xls, ppt)

    # Audio
    b'ID3': '.mp3',
    b'\xFF\xFB': '.mp3',
    b'\xFF\xFA': '.mp3',
    b'fLaC': '.flac',
    b'OggS': '.ogg',
    b'FORM': '.aiff',

    # Video
    b'\x00\x00\x00\x1c\x66\x74\x79\x70': '.mp4',  # ftyp
    b'\x00\x00\x00\x20\x66\x74\x79\x70': '.mp4',
    b'\x00\x00\x00\x18\x66\x74\x79\x70': '.mp4',
    b'\x1A\x45\xDF\xA3': '.mkv',  # Also webm
    b'RIFF....AVI ': '.avi',

    # Archives
    b'\x1f\x8b': '.gz',
    b'BZh': '.bz2',
    b'\xfd7zXZ\x00': '.xz',
    b'Rar!\x1a\x07': '.rar',
    b'7z\xbc\xaf\x27\x1c': '.7z',

    # Executables
    b'MZ': '.exe',
    b'\x7fELF': '.elf',

    # Other
    b'SQLite format 3': '.db',
    b'{\n': '.json',  # Weak signature
    b'<?xml': '.xml',
    b'<!DOCTYPE': '.html',
    b'<html': '.html',
}

# Extensions that share signatures (need secondary checks)
AMBIGUOUS_SIGNATURES = {
    b'PK\x03\x04': ['.zip', '.docx', '.xlsx', '.pptx', '.epub', '.jar', '.apk'],
    b'RIFF': ['.wav', '.avi', '.webp'],
}

# Map of common extension variations to canonical form
EXTENSION_ALIASES = {
    '.jpeg': '.jpg',
    '.tiff': '.tif',
    '.htm': '.html',
    '.mpeg': '.mpg',
}


def read_file_header(filepath: str, num_bytes: int = 32) -> Optional[bytes]:
    """Read the first N bytes of a file."""
    try:
        with open(filepath, 'rb') as f:
            return f.read(num_bytes)
    except (IOError, OSError):
        return None


def detect_file_type(filepath: str) -> Optional[str]:
    """
    Detect file type from magic bytes.
    Returns the detected extension or None if unknown.
    """
    header = read_file_header(filepath)
    if not header:
        return None

    # Check each signature
    for signature, extension in FILE_SIGNATURES.items():
        if header.startswith(signature):
            # Handle RIFF container (could be WAV, AVI, or WEBP)
            if signature == b'RIFF' and len(header) >= 12:
                format_id = header[8:12]
                if format_id == b'WAVE':
                    return '.wav'
                elif format_id == b'AVI ':
                    return '.avi'
                elif format_id == b'WEBP':
                    return '.webp'
                return None  # Unknown RIFF format

            # Handle ZIP-based formats
            if signature == b'PK\x03\x04':
                return detect_zip_type(filepath)

            return extension

    # Check for MP4/MOV variants (ftyp box can be at different offsets)
    if b'ftyp' in header[:32]:
        return '.mp4'

    return None


def detect_zip_type(filepath: str) -> str:
    """
    Detect specific type of ZIP-based file.
    Checks for Office documents, EPUB, etc.
    """
    try:
        import zipfile
        with zipfile.ZipFile(filepath, 'r') as zf:
            names = zf.namelist()

            # Office documents
            if '[Content_Types].xml' in names:
                if any('word/' in n for n in names):
                    return '.docx'
                elif any('xl/' in n for n in names):
                    return '.xlsx'
                elif any('ppt/' in n for n in names):
                    return '.pptx'

            # EPUB
            if 'META-INF/container.xml' in names:
                return '.epub'

            # JAR/APK
            if 'META-INF/MANIFEST.MF' in names:
                if 'AndroidManifest.xml' in names:
                    return '.apk'
                return '.jar'

    except Exception:
        pass

    return '.zip'


def normalize_extension(ext: str) -> str:
    """Normalize extension to canonical form."""
    ext = ext.lower()
    return EXTENSION_ALIASES.get(ext, ext)


def analyze_file(filepath: str) -> Dict:
    """
    Analyze a single file for extension issues.
    Returns dict with analysis results.
    """
    filename = os.path.basename(filepath)
    _, current_ext = os.path.splitext(filename)
    current_ext = current_ext.lower()

    detected_ext = detect_file_type(filepath)

    result = {
        "path": filepath,
        "filename": filename,
        "current_extension": current_ext if current_ext else "(none)",
        "detected_extension": detected_ext if detected_ext else "(unknown)",
        "status": "ok",
        "issue": None
    }

    # No extension
    if not current_ext:
        if detected_ext:
            result["status"] = "missing"
            result["issue"] = f"Missing extension, should be {detected_ext}"
        else:
            result["status"] = "unknown"
            result["issue"] = "No extension and type could not be detected"

    # Has extension, check if correct
    elif detected_ext:
        normalized_current = normalize_extension(current_ext)
        normalized_detected = normalize_extension(detected_ext)

        if normalized_current != normalized_detected:
            result["status"] = "wrong"
            result["issue"] = f"Extension {current_ext} should be {detected_ext}"

    return result


def scan_directory(
    root_path: str,
    recursive: bool = True
) -> List[Dict]:
    """Scan directory and analyze all files."""
    results = []

    if recursive:
        for dirpath, _, filenames in os.walk(root_path):
            for filename in filenames:
                filepath = os.path.join(dirpath, filename)
                results.append(analyze_file(filepath))
    else:
        for item in os.listdir(root_path):
            filepath = os.path.join(root_path, item)
            if os.path.isfile(filepath):
                results.append(analyze_file(filepath))

    return results


def fix_extension(filepath: str, new_ext: str, dry_run: bool = True) -> bool:
    """Fix a file's extension."""
    dirpath = os.path.dirname(filepath)
    filename = os.path.basename(filepath)
    name, _ = os.path.splitext(filename)

    new_filename = name + new_ext
    new_path = os.path.join(dirpath, new_filename)

    # Check for collision
    if os.path.exists(new_path):
        print(f"[WARNING] Cannot rename, target exists: {new_path}")
        return False

    if dry_run:
        print(f"[DRY RUN] {filename} -> {new_filename}")
        return True
    else:
        try:
            os.rename(filepath, new_path)
            print(f"[FIXED] {filename} -> {new_filename}")
            return True
        except OSError as e:
            print(f"[ERROR] Cannot rename {filename}: {e}")
            return False


def print_report(results: List[Dict], show_ok: bool = False) -> None:
    """Print analysis report."""
    issues = [r for r in results if r["status"] != "ok"]
    missing = [r for r in results if r["status"] == "missing"]
    wrong = [r for r in results if r["status"] == "wrong"]
    unknown = [r for r in results if r["status"] == "unknown"]

    print(f"\n{'=' * 70}")
    print("EXTENSION ANALYSIS REPORT")
    print(f"{'=' * 70}")
    print(f"Total files scanned: {len(results)}")
    print(f"Files with issues:   {len(issues)}")
    print(f"  - Missing extension: {len(missing)}")
    print(f"  - Wrong extension:   {len(wrong)}")
    print(f"  - Unknown type:      {len(unknown)}")
    print(f"{'=' * 70}\n")

    if missing:
        print("MISSING EXTENSIONS:")
        print("-" * 70)
        for r in missing:
            print(f"  {r['filename']}")
            print(f"    -> Should be: {r['detected_extension']}")
        print()

    if wrong:
        print("WRONG EXTENSIONS:")
        print("-" * 70)
        for r in wrong:
            print(f"  {r['filename']}")
            print(f"    -> Current: {r['current_extension']}, Detected: {r['detected_extension']}")
        print()

    if unknown:
        print("UNKNOWN FILE TYPES:")
        print("-" * 70)
        for r in unknown:
            print(f"  {r['filename']}")
        print()


def export_report(results: List[Dict], output_file: str) -> None:
    """Export report to JSON file."""
    from datetime import datetime

    report = {
        "scan_date": datetime.now().isoformat(),
        "total_files": len(results),
        "issues": {
            "missing": len([r for r in results if r["status"] == "missing"]),
            "wrong": len([r for r in results if r["status"] == "wrong"]),
            "unknown": len([r for r in results if r["status"] == "unknown"])
        },
        "files": results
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

    parser.add_argument("--fix", action="store_true",
                        help="Fix detected issues (rename files)")
    parser.add_argument("--missing-only", action="store_true",
                        help="Only show/fix files with missing extensions")
    parser.add_argument("--wrong-only", action="store_true",
                        help="Only show/fix files with wrong extensions")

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

    print(f"Scanning for extension issues: {args.path}")
    if recursive:
        print("  (Including subdirectories)")

    # Scan directory
    results = scan_directory(args.path, recursive)

    # Filter results if requested
    if args.missing_only:
        results = [r for r in results if r["status"] in ("missing", "ok")]
    elif args.wrong_only:
        results = [r for r in results if r["status"] in ("wrong", "ok")]

    # Print report
    print_report(results)

    # Fix issues if requested
    if args.fix:
        fixable = [r for r in results if r["status"] in ("missing", "wrong")]

        if not fixable:
            print("No fixable issues found.")
            return

        if dry_run:
            print("!!! DRY RUN MODE - NO CHANGES WILL BE MADE !!!\n")

        print(f"Fixing {len(fixable)} file(s):\n")
        fixed = 0
        for r in fixable:
            if fix_extension(r["path"], r["detected_extension"], dry_run):
                fixed += 1

        if not dry_run:
            print(f"\nFixed {fixed} file(s).")

    # Export if requested
    if args.export:
        export_report(results, args.export)


if __name__ == "__main__":
    main()
