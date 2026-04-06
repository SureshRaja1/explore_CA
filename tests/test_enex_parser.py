"""Tests for the ENEX parser module."""

from datetime import datetime
from pathlib import Path

import pytest

from evernote_to_apple_notes.enex_parser import (
    count_notes_in_enex,
    get_notebook_name,
    parse_enex_file,
)

FIXTURES = Path(__file__).parent / "fixtures"


class TestParseEnexFile:
    def test_parse_simple_notes(self):
        notes = list(parse_enex_file(FIXTURES / "sample_simple.enex"))
        assert len(notes) == 3

    def test_first_note_title(self):
        notes = list(parse_enex_file(FIXTURES / "sample_simple.enex"))
        assert notes[0].title == "My First Note"

    def test_first_note_dates(self):
        notes = list(parse_enex_file(FIXTURES / "sample_simple.enex"))
        assert notes[0].created == datetime(2023, 12, 1, 10, 0, 0)
        assert notes[0].updated == datetime(2023, 12, 10, 15, 0, 0)

    def test_first_note_tags(self):
        notes = list(parse_enex_file(FIXTURES / "sample_simple.enex"))
        assert notes[0].tags == ["test", "sample"]

    def test_first_note_author(self):
        notes = list(parse_enex_file(FIXTURES / "sample_simple.enex"))
        assert notes[0].author == "Test User"

    def test_first_note_content_contains_enml(self):
        notes = list(parse_enex_file(FIXTURES / "sample_simple.enex"))
        assert "<en-note>" in notes[0].content_enml
        assert "simple test note" in notes[0].content_enml

    def test_second_note_has_todo_content(self):
        notes = list(parse_enex_file(FIXTURES / "sample_simple.enex"))
        assert "en-todo" in notes[1].content_enml

    def test_third_note_source_url(self):
        notes = list(parse_enex_file(FIXTURES / "sample_simple.enex"))
        assert notes[2].source_url == "https://example.com/article"

    def test_note_with_resources(self):
        notes = list(parse_enex_file(FIXTURES / "sample_with_attachments.enex"))
        assert len(notes) == 1
        note = notes[0]
        assert len(note.resources) == 1
        assert note.resources[0].mime_type == "image/png"
        assert note.resources[0].filename == "test_image.png"
        assert note.resources[0].width == 100
        assert note.resources[0].height == 50

    def test_resource_data_decoded(self):
        notes = list(parse_enex_file(FIXTURES / "sample_with_attachments.enex"))
        # "dGVzdA==" decodes to "test"
        assert notes[0].resources[0].data == b"test"

    def test_resource_map(self):
        notes = list(parse_enex_file(FIXTURES / "sample_with_attachments.enex"))
        rmap = notes[0].resource_map
        assert len(rmap) == 1
        # The hash is the MD5 of b"test"
        assert "098f6bcd4621d373cade4e832627b4f6" in rmap


class TestCountNotes:
    def test_count_simple(self):
        count = count_notes_in_enex(FIXTURES / "sample_simple.enex")
        assert count == 3

    def test_count_with_attachments(self):
        count = count_notes_in_enex(FIXTURES / "sample_with_attachments.enex")
        assert count == 1


class TestGetNotebookName:
    def test_notebook_name_from_file(self):
        assert get_notebook_name(Path("/some/path/My Notebook.enex")) == "My Notebook"

    def test_notebook_name_simple(self):
        assert get_notebook_name(Path("notes.enex")) == "notes"
