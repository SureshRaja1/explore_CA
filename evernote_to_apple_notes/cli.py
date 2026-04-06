"""Command-line interface for the Evernote to Apple Notes migration tool."""

import argparse
import json
import logging
import sys
from pathlib import Path

from .migrator import MigrationConfig, Migrator


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="evernote-to-apple-notes",
        description="Migrate Evernote .enex exports to Apple Notes with full attachment support.",
    )

    parser.add_argument(
        "input",
        type=Path,
        help="Path to an .enex file or a directory containing .enex files.",
    )
    parser.add_argument(
        "--attachments-dir",
        type=Path,
        default=Path("./attachments"),
        help="Directory to save non-inline attachments (default: ./attachments).",
    )
    parser.add_argument(
        "--mapping",
        type=Path,
        default=None,
        help='JSON file mapping notebook names to Apple Notes folder names. Format: {"OldName": "New Name"}.',
    )
    parser.add_argument(
        "--tag-strategy",
        choices=["body", "skip"],
        default="body",
        help='How to handle Evernote tags. "body" appends as #hashtags (default), "skip" discards them.',
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=50,
        help="Number of notes to process per batch (default: 50).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.3,
        help="Delay in seconds between creating notes (default: 0.3).",
    )
    parser.add_argument(
        "--batch-delay",
        type=float,
        default=2.0,
        help="Delay in seconds between batches (default: 2.0).",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=3,
        help="Max retries for failed note creation (default: 3).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse and convert notes but write HTML to disk instead of Apple Notes.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("./dry_run_output"),
        help="Output directory for dry-run HTML files (default: ./dry_run_output).",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume a previous migration, skipping already-migrated notes.",
    )
    parser.add_argument(
        "--checkpoint-file",
        type=Path,
        default=Path("./migration_checkpoint.json"),
        help="Path to the checkpoint file for resume support (default: ./migration_checkpoint.json).",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("./migration_report.md"),
        help="Path for the migration report (default: ./migration_report.md).",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose logging.",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    # Configure logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stderr,
    )

    # Validate input path
    if not args.input.exists():
        print(f"Error: Input path does not exist: {args.input}", file=sys.stderr)
        return 1

    # Load notebook mapping if provided
    notebook_mapping: dict[str, str] = {}
    if args.mapping:
        if not args.mapping.exists():
            print(f"Error: Mapping file not found: {args.mapping}", file=sys.stderr)
            return 1
        try:
            notebook_mapping = json.loads(args.mapping.read_text())
        except (json.JSONDecodeError, OSError) as e:
            print(f"Error reading mapping file: {e}", file=sys.stderr)
            return 1

    # Build config
    config = MigrationConfig(
        input_path=args.input,
        attachments_dir=args.attachments_dir,
        output_dir=args.output_dir,
        notebook_mapping=notebook_mapping,
        tag_strategy=args.tag_strategy,
        batch_size=args.batch_size,
        delay_between_notes=args.delay,
        delay_between_batches=args.batch_delay,
        max_retries=args.max_retries,
        dry_run=args.dry_run,
        resume=args.resume,
        checkpoint_file=args.checkpoint_file,
        report_file=args.report,
    )

    # Run migration
    print("=" * 60, file=sys.stderr)
    print("Evernote to Apple Notes Migration", file=sys.stderr)
    print("=" * 60, file=sys.stderr)
    print(f"Input:       {config.input_path}", file=sys.stderr)
    print(f"Mode:        {'DRY RUN' if config.dry_run else 'LIVE MIGRATION'}", file=sys.stderr)
    print(f"Tags:        {config.tag_strategy}", file=sys.stderr)
    print(f"Batch size:  {config.batch_size}", file=sys.stderr)
    print(f"Resume:      {config.resume}", file=sys.stderr)
    print("=" * 60, file=sys.stderr)

    migrator = Migrator(config)
    report = migrator.run()

    # Print summary
    print("", file=sys.stderr)
    print("=" * 60, file=sys.stderr)
    print("Migration Complete", file=sys.stderr)
    print("=" * 60, file=sys.stderr)
    print(f"Total:     {report.total_notes}", file=sys.stderr)
    print(f"Migrated:  {report.succeeded}", file=sys.stderr)
    print(f"Failed:    {report.failed}", file=sys.stderr)
    print(f"Skipped:   {report.skipped}", file=sys.stderr)
    print(f"Report:    {config.report_file}", file=sys.stderr)
    print("=" * 60, file=sys.stderr)

    return 0 if report.failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
