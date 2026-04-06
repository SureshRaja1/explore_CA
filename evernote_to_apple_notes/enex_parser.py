"""Parser for Evernote .enex export files.

The .enex format is XML containing notes with ENML content,
metadata, and base64-encoded attachments (resources).
"""

import base64
import hashlib
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Generator


@dataclass
class Resource:
    """An attachment/resource embedded in an Evernote note."""

    filename: str
    mime_type: str
    data: bytes
    hash_md5: str
    width: int | None = None
    height: int | None = None

    @property
    def extension(self) -> str:
        ext_map = {
            "image/png": ".png",
            "image/jpeg": ".jpg",
            "image/gif": ".gif",
            "image/svg+xml": ".svg",
            "application/pdf": ".pdf",
            "audio/mpeg": ".mp3",
            "audio/wav": ".wav",
            "audio/amr": ".amr",
            "video/mp4": ".mp4",
            "application/msword": ".doc",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
            "application/vnd.ms-excel": ".xls",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
        }
        return ext_map.get(self.mime_type, ".bin")


@dataclass
class EvernoteNote:
    """A single parsed Evernote note."""

    title: str
    content_enml: str
    created: datetime | None = None
    updated: datetime | None = None
    tags: list[str] = field(default_factory=list)
    resources: list[Resource] = field(default_factory=list)
    source_url: str | None = None
    author: str | None = None
    latitude: float | None = None
    longitude: float | None = None

    @property
    def resource_map(self) -> dict[str, Resource]:
        """Map MD5 hashes to resources for en-media tag replacement."""
        return {r.hash_md5: r for r in self.resources}


def _parse_datetime(dt_str: str | None) -> datetime | None:
    """Parse Evernote datetime format: 20231215T143022Z."""
    if not dt_str:
        return None
    try:
        return datetime.strptime(dt_str.strip(), "%Y%m%dT%H%M%SZ")
    except ValueError:
        return None


def _parse_resource(resource_elem: ET.Element) -> Resource | None:
    """Parse a <resource> element into a Resource object."""
    data_elem = resource_elem.find("data")
    if data_elem is None or not data_elem.text:
        return None

    try:
        raw_data = base64.b64decode(data_elem.text.strip())
    except Exception:
        return None

    mime_elem = resource_elem.find("mime")
    mime_type = mime_elem.text.strip() if mime_elem is not None and mime_elem.text else "application/octet-stream"

    # Compute MD5 hash for matching with en-media tags
    hash_md5 = hashlib.md5(raw_data).hexdigest()

    # Try to get filename from resource-attributes
    filename = None
    attrs = resource_elem.find("resource-attributes")
    if attrs is not None:
        fn_elem = attrs.find("file-name")
        if fn_elem is not None and fn_elem.text:
            filename = fn_elem.text.strip()

    if not filename:
        filename = f"resource_{hash_md5[:8]}"

    # Get dimensions if available
    width = None
    height = None
    w_elem = resource_elem.find("width")
    h_elem = resource_elem.find("height")
    if w_elem is not None and w_elem.text:
        try:
            width = int(w_elem.text.strip())
        except ValueError:
            pass
    if h_elem is not None and h_elem.text:
        try:
            height = int(h_elem.text.strip())
        except ValueError:
            pass

    return Resource(
        filename=filename,
        mime_type=mime_type,
        data=raw_data,
        hash_md5=hash_md5,
        width=width,
        height=height,
    )


def _parse_note(note_elem: ET.Element) -> EvernoteNote:
    """Parse a <note> element into an EvernoteNote object."""
    title_elem = note_elem.find("title")
    title = title_elem.text.strip() if title_elem is not None and title_elem.text else "Untitled"

    content_elem = note_elem.find("content")
    content_enml = content_elem.text or "" if content_elem is not None else ""

    created = _parse_datetime(
        note_elem.findtext("created")
    )
    updated = _parse_datetime(
        note_elem.findtext("updated")
    )

    tags = []
    for tag_elem in note_elem.findall("tag"):
        if tag_elem.text:
            tags.append(tag_elem.text.strip())

    resources = []
    for res_elem in note_elem.findall("resource"):
        resource = _parse_resource(res_elem)
        if resource:
            resources.append(resource)

    # Optional metadata
    attrs = note_elem.find("note-attributes")
    source_url = None
    author = None
    latitude = None
    longitude = None
    if attrs is not None:
        source_url = attrs.findtext("source-url")
        author = attrs.findtext("author")
        lat_text = attrs.findtext("latitude")
        lon_text = attrs.findtext("longitude")
        if lat_text:
            try:
                latitude = float(lat_text)
            except ValueError:
                pass
        if lon_text:
            try:
                longitude = float(lon_text)
            except ValueError:
                pass

    return EvernoteNote(
        title=title,
        content_enml=content_enml,
        created=created,
        updated=updated,
        tags=tags,
        resources=resources,
        source_url=source_url,
        author=author,
        latitude=latitude,
        longitude=longitude,
    )


def parse_enex_file(file_path: Path) -> Generator[EvernoteNote, None, None]:
    """Parse an .enex file and yield EvernoteNote objects.

    Uses iterparse for memory efficiency with large files.
    """
    context = ET.iterparse(str(file_path), events=("end",))
    for event, elem in context:
        if elem.tag == "note":
            yield _parse_note(elem)
            elem.clear()


def get_notebook_name(file_path: Path) -> str:
    """Derive notebook name from .enex filename."""
    return file_path.stem


def count_notes_in_enex(file_path: Path) -> int:
    """Count the number of notes in an .enex file without fully parsing."""
    count = 0
    context = ET.iterparse(str(file_path), events=("end",))
    for event, elem in context:
        if elem.tag == "note":
            count += 1
            elem.clear()
    return count
