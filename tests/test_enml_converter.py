"""Tests for the ENML to HTML converter."""

import pytest

from evernote_to_apple_notes.enex_parser import Resource
from evernote_to_apple_notes.enml_converter import (
    build_note_html,
    convert_enml_to_html,
)


def _make_resource(hash_md5: str = "abc123", mime_type: str = "image/png", data: bytes = b"fake") -> Resource:
    return Resource(
        filename="test.png",
        mime_type=mime_type,
        data=data,
        hash_md5=hash_md5,
        width=100,
        height=50,
    )


class TestConvertEnml:
    def test_simple_paragraph(self):
        enml = '<en-note><p>Hello world</p></en-note>'
        html, saved = convert_enml_to_html(enml, {})
        assert "Hello world" in html
        assert saved == []

    def test_en_note_becomes_div(self):
        enml = '<en-note><p>Test</p></en-note>'
        html, _ = convert_enml_to_html(enml, {})
        assert "<en-note>" not in html

    def test_en_todo_unchecked(self):
        enml = '<en-note><div><en-todo checked="false"/>Buy milk</div></en-note>'
        html, _ = convert_enml_to_html(enml, {})
        assert "\u2610" in html  # Unchecked box

    def test_en_todo_checked(self):
        enml = '<en-note><div><en-todo checked="true"/>Done item</div></en-note>'
        html, _ = convert_enml_to_html(enml, {})
        assert "\u2611" in html  # Checked box

    def test_en_crypt_placeholder(self):
        enml = '<en-note><en-crypt>secret stuff</en-crypt></en-note>'
        html, _ = convert_enml_to_html(enml, {})
        assert "Encrypted content" in html
        assert "secret stuff" not in html

    def test_en_media_image_inline(self):
        resource = _make_resource(hash_md5="abc123", mime_type="image/png", data=b"imgdata")
        enml = '<en-note><en-media hash="abc123" type="image/png"/></en-note>'
        html, saved = convert_enml_to_html(enml, {"abc123": resource})
        assert "<img" in html
        assert "data:image/png;base64," in html
        assert saved == []

    def test_en_media_missing_resource(self):
        enml = '<en-note><en-media hash="missing123" type="image/png"/></en-note>'
        html, _ = convert_enml_to_html(enml, {})
        assert "Missing attachment" in html

    def test_en_media_pdf_saved(self):
        resource = _make_resource(hash_md5="pdf123", mime_type="application/pdf", data=b"pdfdata")
        resource.filename = "document.pdf"
        enml = '<en-note><en-media hash="pdf123" type="application/pdf"/></en-note>'
        html, saved = convert_enml_to_html(enml, {"pdf123": resource})
        assert "document.pdf" in html
        assert len(saved) == 1

    def test_empty_content(self):
        html, saved = convert_enml_to_html("", {})
        assert html == ""
        assert saved == []

    def test_preserves_formatting(self):
        enml = '<en-note><p><b>Bold</b> and <i>italic</i></p></en-note>'
        html, _ = convert_enml_to_html(enml, {})
        assert "<b>Bold</b>" in html
        assert "<i>italic</i>" in html


class TestBuildNoteHtml:
    def test_body_only(self):
        html = build_note_html("Title", "<p>Content</p>", [])
        assert "<p>Content</p>" in html

    def test_tags_in_body(self):
        html = build_note_html("Title", "<p>Content</p>", ["tag1", "tag2"], tag_strategy="body")
        assert "#tag1" in html
        assert "#tag2" in html

    def test_tags_skipped(self):
        html = build_note_html("Title", "<p>Content</p>", ["tag1"], tag_strategy="skip")
        assert "#tag1" not in html

    def test_source_url(self):
        html = build_note_html("Title", "<p>Content</p>", [], source_url="https://example.com")
        assert "https://example.com" in html

    def test_created_date(self):
        html = build_note_html("Title", "<p>Content</p>", [], created_str="2023-12-01 10:00")
        assert "2023-12-01 10:00" in html

    def test_tags_with_spaces(self):
        html = build_note_html("Title", "", ["my tag"], tag_strategy="body")
        assert "#my_tag" in html
