"""Main migration orchestrator.

Coordinates parsing, conversion, attachment handling, and Apple Notes
import with batch processing, checkpointing, and retry logic.
"""

import json
import logging
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .applescript_bridge import (
    AppleScriptError,
    create_folder,
    create_note,
    create_note_dry_run,
)
from .attachment_handler import save_all_resources, verify_resource_integrity
from .enex_parser import EvernoteNote, get_notebook_name, parse_enex_file
from .enml_converter import build_note_html, convert_enml_to_html

logger = logging.getLogger(__name__)


@dataclass
class MigrationConfig:
    """Configuration for the migration process."""

    input_path: Path
    attachments_dir: Path = Path("./attachments")
    output_dir: Path = Path("./dry_run_output")
    notebook_mapping: dict[str, str] = field(default_factory=dict)
    tag_strategy: str = "body"  # "body" or "skip"
    batch_size: int = 50
    delay_between_notes: float = 0.3
    delay_between_batches: float = 2.0
    max_retries: int = 3
    dry_run: bool = False
    resume: bool = False
    checkpoint_file: Path = Path("./migration_checkpoint.json")
    report_file: Path = Path("./migration_report.md")


@dataclass
class NoteResult:
    """Result of migrating a single note."""

    title: str
    notebook: str
    success: bool
    error: str | None = None
    has_attachments: bool = False
    attachment_count: int = 0
    has_encrypted: bool = False
    saved_attachments: int = 0


@dataclass
class MigrationReport:
    """Aggregated migration report."""

    start_time: datetime = field(default_factory=datetime.now)
    end_time: datetime | None = None
    total_notes: int = 0
    succeeded: int = 0
    failed: int = 0
    skipped: int = 0
    total_attachments_saved: int = 0
    results: list[NoteResult] = field(default_factory=list)
    notebooks_processed: list[str] = field(default_factory=list)

    def add_result(self, result: NoteResult) -> None:
        self.results.append(result)
        self.total_notes += 1
        if result.success:
            self.succeeded += 1
        else:
            self.failed += 1
        self.total_attachments_saved += result.saved_attachments

    def add_skip(self) -> None:
        self.skipped += 1
        self.total_notes += 1


class Checkpoint:
    """Track migrated notes for resume capability."""

    def __init__(self, path: Path):
        self.path = path
        self.migrated: set[str] = set()
        if path.exists():
            self._load()

    def _load(self) -> None:
        try:
            data = json.loads(self.path.read_text())
            self.migrated = set(data.get("migrated", []))
        except (json.JSONDecodeError, OSError):
            self.migrated = set()

    def save(self) -> None:
        data = {"migrated": sorted(self.migrated), "updated": datetime.now().isoformat()}
        self.path.write_text(json.dumps(data, indent=2))

    def note_key(self, note: EvernoteNote, notebook: str) -> str:
        created_str = note.created.isoformat() if note.created else "unknown"
        return f"{notebook}::{note.title}::{created_str}"

    def is_migrated(self, note: EvernoteNote, notebook: str) -> bool:
        return self.note_key(note, notebook) in self.migrated

    def mark_migrated(self, note: EvernoteNote, notebook: str) -> None:
        self.migrated.add(self.note_key(note, notebook))


class Migrator:
    """Main migration engine."""

    def __init__(self, config: MigrationConfig):
        self.config = config
        self.report = MigrationReport()
        self.checkpoint = Checkpoint(config.checkpoint_file) if config.resume else None
        self._created_folders: set[str] = set()

    def run(self) -> MigrationReport:
        """Execute the full migration."""
        self.report.start_time = datetime.now()

        enex_files = self._discover_enex_files()
        if not enex_files:
            logger.error("No .enex files found at %s", self.config.input_path)
            return self.report

        logger.info("Found %d .enex file(s) to process", len(enex_files))

        for enex_file in enex_files:
            self._process_enex_file(enex_file)

        self.report.end_time = datetime.now()
        self._write_report()

        return self.report

    def _discover_enex_files(self) -> list[Path]:
        """Find all .enex files to process."""
        path = self.config.input_path
        if path.is_file() and path.suffix == ".enex":
            return [path]
        elif path.is_dir():
            files = sorted(path.glob("*.enex"))
            return files
        else:
            return []

    def _get_folder_name(self, enex_file: Path) -> str:
        """Determine the Apple Notes folder name for an .enex file."""
        notebook_name = get_notebook_name(enex_file)
        return self.config.notebook_mapping.get(notebook_name, notebook_name)

    def _ensure_folder(self, folder_name: str) -> None:
        """Create the Apple Notes folder if needed."""
        if folder_name in self._created_folders:
            return

        if not self.config.dry_run:
            try:
                create_folder(folder_name)
            except AppleScriptError as e:
                logger.warning("Could not create folder '%s': %s", folder_name, e)

        self._created_folders.add(folder_name)

    def _process_enex_file(self, enex_file: Path) -> None:
        """Process a single .enex file."""
        folder_name = self._get_folder_name(enex_file)
        logger.info("Processing notebook '%s' from %s", folder_name, enex_file.name)
        self.report.notebooks_processed.append(folder_name)

        self._ensure_folder(folder_name)

        batch: list[EvernoteNote] = []
        note_index = 0

        for note in parse_enex_file(enex_file):
            note_index += 1

            # Check if already migrated (resume mode)
            if self.checkpoint and self.checkpoint.is_migrated(note, folder_name):
                self.report.add_skip()
                self._print_progress(f"[SKIP] ({note_index}) {note.title}")
                continue

            batch.append(note)

            if len(batch) >= self.config.batch_size:
                self._process_batch(batch, folder_name, note_index)
                batch = []
                if self.config.delay_between_batches > 0:
                    time.sleep(self.config.delay_between_batches)

        # Process remaining notes
        if batch:
            self._process_batch(batch, folder_name, note_index)

    def _process_batch(
        self, batch: list[EvernoteNote], folder_name: str, current_index: int
    ) -> None:
        """Process a batch of notes."""
        for note in batch:
            result = self._migrate_single_note(note, folder_name)
            self.report.add_result(result)

            status = "OK" if result.success else f"FAIL: {result.error}"
            self._print_progress(
                f"[{self.report.succeeded + self.report.failed}/{self.report.total_notes}] "
                f"{note.title} - {status}"
            )

            if result.success and self.checkpoint:
                self.checkpoint.mark_migrated(note, folder_name)
                # Save checkpoint periodically
                if self.report.total_notes % 10 == 0:
                    self.checkpoint.save()

        # Save checkpoint after each batch
        if self.checkpoint:
            self.checkpoint.save()

    def _migrate_single_note(
        self, note: EvernoteNote, folder_name: str
    ) -> NoteResult:
        """Migrate a single note with retry logic."""
        result = NoteResult(
            title=note.title,
            notebook=folder_name,
            success=False,
            has_attachments=len(note.resources) > 0,
            attachment_count=len(note.resources),
        )

        for attempt in range(1, self.config.max_retries + 1):
            try:
                # Convert ENML to HTML
                html_body, saved_resources = convert_enml_to_html(
                    note.content_enml,
                    note.resource_map,
                    str(self.config.attachments_dir),
                    note.title,
                )

                # Check for encrypted content
                if "[Encrypted content" in html_body:
                    result.has_encrypted = True

                # Save non-inline attachments to disk
                if saved_resources:
                    saved = save_all_resources(
                        saved_resources,
                        self.config.attachments_dir,
                        folder_name,
                        note.title,
                    )
                    result.saved_attachments = len(saved)

                # Build final HTML with metadata
                created_str = note.created.strftime("%Y-%m-%d %H:%M") if note.created else None
                final_html = build_note_html(
                    title=note.title,
                    body_html=html_body,
                    tags=note.tags,
                    created_str=created_str,
                    source_url=note.source_url,
                    tag_strategy=self.config.tag_strategy,
                )

                # Create in Apple Notes or dry-run
                if self.config.dry_run:
                    create_note_dry_run(
                        note.title,
                        final_html,
                        folder_name,
                        self.config.output_dir,
                    )
                else:
                    create_note(
                        note.title,
                        final_html,
                        folder_name,
                        delay_after=self.config.delay_between_notes,
                    )

                result.success = True
                return result

            except AppleScriptError as e:
                if attempt < self.config.max_retries:
                    wait = 2 ** attempt
                    logger.warning(
                        "Attempt %d failed for '%s': %s. Retrying in %ds...",
                        attempt, note.title, e, wait,
                    )
                    time.sleep(wait)
                else:
                    result.error = str(e)
                    logger.error("Failed to migrate '%s' after %d attempts: %s",
                                 note.title, self.config.max_retries, e)

            except Exception as e:
                result.error = str(e)
                logger.error("Unexpected error migrating '%s': %s", note.title, e)
                break

        return result

    def _print_progress(self, message: str) -> None:
        """Print progress to stderr."""
        print(message, file=sys.stderr)

    def _write_report(self) -> None:
        """Generate the migration report as Markdown."""
        r = self.report
        duration = (r.end_time - r.start_time).total_seconds() if r.end_time else 0

        lines = [
            "# Evernote to Apple Notes Migration Report",
            "",
            f"**Date:** {r.start_time.strftime('%Y-%m-%d %H:%M:%S')}",
            f"**Duration:** {duration:.1f} seconds",
            f"**Mode:** {'Dry Run' if self.config.dry_run else 'Live Migration'}",
            "",
            "## Summary",
            "",
            f"| Metric | Count |",
            f"|--------|-------|",
            f"| Total notes processed | {r.total_notes} |",
            f"| Successfully migrated | {r.succeeded} |",
            f"| Failed | {r.failed} |",
            f"| Skipped (already migrated) | {r.skipped} |",
            f"| Attachments saved to disk | {r.total_attachments_saved} |",
            f"| Notebooks processed | {len(r.notebooks_processed)} |",
            "",
        ]

        # Per-notebook breakdown
        if r.notebooks_processed:
            lines.append("## Notebooks")
            lines.append("")
            for nb in r.notebooks_processed:
                nb_results = [x for x in r.results if x.notebook == nb]
                ok = sum(1 for x in nb_results if x.success)
                fail = sum(1 for x in nb_results if not x.success)
                lines.append(f"- **{nb}**: {ok} migrated, {fail} failed")
            lines.append("")

        # Failed notes
        failed = [x for x in r.results if not x.success]
        if failed:
            lines.append("## Failed Notes")
            lines.append("")
            for f_note in failed:
                lines.append(f"- **{f_note.title}** ({f_note.notebook}): {f_note.error}")
            lines.append("")

        # Encrypted content
        encrypted = [x for x in r.results if x.has_encrypted]
        if encrypted:
            lines.append("## Notes with Encrypted Content")
            lines.append("")
            for enc in encrypted:
                lines.append(f"- {enc.title} ({enc.notebook})")
            lines.append("")

        # Notes with saved attachments
        with_attachments = [x for x in r.results if x.saved_attachments > 0]
        if with_attachments:
            lines.append("## Notes with Disk-Saved Attachments")
            lines.append("")
            for att in with_attachments:
                lines.append(
                    f"- {att.title} ({att.notebook}): {att.saved_attachments} attachment(s)"
                )
            lines.append("")

        report_text = "\n".join(lines)
        self.config.report_file.write_text(report_text, encoding="utf-8")
        logger.info("Report written to %s", self.config.report_file)
