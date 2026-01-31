# bruno-utils

A bunch of Python scripts I use for managing files. Nothing fancy, just tools that solve problems I kept running into.

## What's in here

- **backup_diff.py** - Compare backup folders to find what's different
- **bulk_renamer.py** - Rename multiple files at once with patterns
- **download_sorter.py** - Sort messy downloads folder by file type
- **duplicate_finder.py** - Find duplicate files wasting disk space
- **empty_folder_cleaner.py** - Clean up empty folders
- **extension_fixer.py** - Fix wrong/missing file extensions
- **file_age_report.py** - See how old your files are
- **file_finder.py** - Find files by extension recursively
- **filename_sanitizer.py** - Clean up bad characters in filenames
- **incremental_backup.py** - Backup only changed files
- **large_file_finder.py** - Find what's eating your disk space
- **music_organizer.py** - Organize music by artist/album
- **photo_organizer.py** - Organize photos by date
- **symlink_finder.py** - Find symbolic links
- **video_metadata_renamer.py** - Rename videos using metadata

### PDF & Document Tools

- **pdf_merger.py** - Combine multiple PDFs into one
- **pdf_splitter.py** - Split a PDF into pages or extract page ranges
- **markdown_table_generator.py** - Convert CSV to Markdown tables

## Usage

Each script is standalone. Run with `--help` to see options:

```
python file_finder.py --help
python large_file_finder.py /path/to/scan --min-size 500MB
python duplicate_finder.py ~/Downloads
```

## Requirements

Python 3.6+ for most scripts.

PDF tools need pypdf:
```
pip install pypdf
```
