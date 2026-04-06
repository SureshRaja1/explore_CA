# Evernote to Apple Notes Migration Tool

Automated migration of Evernote `.enex` exports to Apple Notes on macOS, with full support for attachments, tags, notebooks, batch processing, and resume capability.

## Features

- **Full ENEX parsing** — Streams large `.enex` files efficiently using iterparse
- **ENML to HTML conversion** — Converts Evernote's markup to Apple Notes-compatible HTML
- **Attachment handling** — Inline images as data URIs, save PDFs/audio/docs to disk
- **Notebook → Folder mapping** — Each `.enex` file becomes an Apple Notes folder (customizable)
- **Tag preservation** — Appends Evernote tags as `#hashtags` in the note body
- **Checkbox conversion** — Converts `en-todo` elements to Unicode checkboxes
- **Batch processing** — Configurable batch sizes with delays to avoid overwhelming Apple Notes
- **Resume support** — Checkpoint file tracks progress; restart without re-migrating notes
- **Retry with backoff** — Failed notes are retried with exponential backoff
- **Dry-run mode** — Preview converted HTML without touching Apple Notes
- **Migration report** — Detailed Markdown report of successes, failures, and edge cases

## Requirements

- **macOS** (Apple Notes + osascript required for live migration)
- **Python 3.11+**
- No external dependencies for core functionality

## Quick Start

### 1. Export from Evernote

In Evernote desktop, export each notebook:
- Select a notebook → **File > Export Notes**
- Choose **ENEX format** (.enex)
- Save to a directory (e.g., `~/evernote_exports/`)

### 2. Run the migration

```bash
# Clone and install
git clone <repo-url>
cd explore_CA
pip install -e .

# Dry run first (writes HTML to disk, doesn't touch Apple Notes)
evernote-to-apple-notes ~/evernote_exports/ --dry-run --output-dir ./preview

# Review the output in ./preview, then run for real
evernote-to-apple-notes ~/evernote_exports/
```

### 3. Or run directly with Python

```bash
python -m evernote_to_apple_notes ~/evernote_exports/ --dry-run
```

## CLI Options

```
usage: evernote-to-apple-notes [-h] [--attachments-dir DIR] [--mapping FILE]
                                [--tag-strategy {body,skip}] [--batch-size N]
                                [--delay SECS] [--batch-delay SECS]
                                [--max-retries N] [--dry-run] [--output-dir DIR]
                                [--resume] [--checkpoint-file FILE]
                                [--report FILE] [--verbose]
                                input

positional arguments:
  input                 Path to .enex file or directory of .enex files

options:
  --attachments-dir     Directory for non-inline attachments (default: ./attachments)
  --mapping FILE        JSON file mapping notebook names to folder names
  --tag-strategy        "body" (append as #hashtags) or "skip" (default: body)
  --batch-size N        Notes per batch (default: 50)
  --delay SECS          Delay between notes in seconds (default: 0.3)
  --batch-delay SECS    Delay between batches in seconds (default: 2.0)
  --max-retries N       Retry attempts for failed notes (default: 3)
  --dry-run             Convert to HTML files without importing to Apple Notes
  --output-dir DIR      Output directory for dry-run (default: ./dry_run_output)
  --resume              Resume from checkpoint, skip already-migrated notes
  --checkpoint-file     Path to checkpoint file (default: ./migration_checkpoint.json)
  --report FILE         Path for migration report (default: ./migration_report.md)
  --verbose, -v         Enable verbose logging
```

## Examples

**Migrate a single notebook:**
```bash
evernote-to-apple-notes ~/exports/Work.enex
```

**Migrate all notebooks with custom folder names:**
```bash
# Create mapping file
echo '{"Work": "Work Notes", "Personal": "My Notes"}' > mapping.json

evernote-to-apple-notes ~/exports/ --mapping mapping.json
```

**Resume an interrupted migration:**
```bash
evernote-to-apple-notes ~/exports/ --resume
```

**Large archive with conservative settings:**
```bash
evernote-to-apple-notes ~/exports/ \
  --batch-size 25 \
  --delay 0.5 \
  --batch-delay 5.0 \
  --resume \
  --verbose
```

## How It Works

1. **Parse** — Streams `.enex` XML files, extracting notes with metadata and base64-decoded attachments
2. **Convert** — Transforms ENML to clean HTML:
   - `<en-note>` → `<div>`
   - `<en-media>` → `<img>` (inline data URI) or disk-saved attachment reference
   - `<en-todo>` → Unicode checkboxes (☑/☐)
   - `<en-crypt>` → `[Encrypted content - not migrated]` placeholder
3. **Enrich** — Adds metadata footer with tags, source URL, and creation date
4. **Import** — Creates Apple Notes folders and notes via AppleScript/osascript
5. **Report** — Generates a Markdown summary of the migration

## Architecture

```
evernote_to_apple_notes/
├── __init__.py              # Package metadata
├── __main__.py              # python -m entry point
├── cli.py                   # CLI argument parsing
├── enex_parser.py           # .enex XML streaming parser
├── enml_converter.py        # ENML → HTML conversion
├── attachment_handler.py    # Attachment decode/save logic
├── applescript_bridge.py    # Apple Notes AppleScript integration
└── migrator.py              # Orchestrator with batch/retry/checkpoint
```

## Limitations

- **Encrypted content** (`<en-crypt>`) cannot be decrypted without the original passphrase
- **Internal Evernote links** between notes will not work in Apple Notes
- **Ink notes** (handwritten) are not supported
- **Apple Notes formatting** is more limited than Evernote's — some complex layouts may simplify
- **Requires macOS** for live migration (dry-run works anywhere)

## Testing

```bash
pip install -r requirements.txt
pytest -v
```

## License

MIT
