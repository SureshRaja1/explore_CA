"""Tests for the attachment handler module."""

from pathlib import Path

import pytest

from evernote_to_apple_notes.attachment_handler import (
    save_resource,
    slugify,
    verify_resource_integrity,
)
from evernote_to_apple_notes.enex_parser import Resource


def _make_resource(data: bytes = b"test data", filename: str = "file.txt") -> Resource:
    import hashlib
    return Resource(
        filename=filename,
        mime_type="application/octet-stream",
        data=data,
        hash_md5=hashlib.md5(data).hexdigest(),
    )


class TestSlugify:
    def test_simple(self):
        assert slugify("Hello World") == "hello_world"

    def test_special_chars(self):
        assert slugify("My Note (2023)!") == "my_note_2023"

    def test_long_string(self):
        result = slugify("a" * 200)
        assert len(result) <= 100

    def test_empty(self):
        assert slugify("") == ""


class TestSaveResource:
    def test_save_creates_file(self, tmp_path):
        resource = _make_resource(b"hello world", "greeting.txt")
        path = save_resource(resource, tmp_path, "notebook", "My Note")
        assert path.exists()
        assert path.read_bytes() == b"hello world"

    def test_save_creates_directory_structure(self, tmp_path):
        resource = _make_resource()
        path = save_resource(resource, tmp_path, "Work Notes", "Important Meeting")
        assert "work_notes" in str(path)
        assert "important_meeting" in str(path)

    def test_save_handles_duplicate_filenames(self, tmp_path):
        resource = _make_resource(b"first", "doc.txt")
        path1 = save_resource(resource, tmp_path, "nb", "note")

        resource2 = _make_resource(b"second", "doc.txt")
        path2 = save_resource(resource2, tmp_path, "nb", "note")

        assert path1 != path2
        assert path1.exists()
        assert path2.exists()


class TestVerifyIntegrity:
    def test_valid_resource(self):
        resource = _make_resource(b"test data")
        assert verify_resource_integrity(resource) is True

    def test_invalid_resource(self):
        resource = _make_resource(b"test data")
        resource.hash_md5 = "0000000000000000000000000000000"
        assert verify_resource_integrity(resource) is False
