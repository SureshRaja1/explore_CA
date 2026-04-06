"""Convert ENML (Evernote Markup Language) to clean HTML for Apple Notes.

ENML is a subset of XHTML with custom elements:
- <en-note> replaces <body>
- <en-media hash="md5" type="mime/type"> references attachments
- <en-todo checked="true|false"> represents checkboxes
- <en-crypt> contains encrypted content blocks
"""

import re
from xml.etree import ElementTree as ET

from .enex_parser import Resource


# Unicode checkbox characters
CHECKBOX_CHECKED = "\u2611"
CHECKBOX_UNCHECKED = "\u2610"

# Max size for inline data URI images (5 MB)
MAX_INLINE_IMAGE_SIZE = 5 * 1024 * 1024


def _escape_html(text: str) -> str:
    """Escape HTML special characters."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _resource_to_data_uri(resource: Resource) -> str:
    """Convert a resource to a base64 data URI string."""
    import base64

    b64 = base64.b64encode(resource.data).decode("ascii")
    return f"data:{resource.mime_type};base64,{b64}"


def _is_image(mime_type: str) -> bool:
    return mime_type.startswith("image/")


def convert_enml_to_html(
    enml_content: str,
    resource_map: dict[str, Resource],
    attachments_dir: str | None = None,
    note_title: str = "",
) -> tuple[str, list[Resource]]:
    """Convert ENML content to Apple Notes-compatible HTML.

    Args:
        enml_content: Raw ENML string from the note.
        resource_map: Dict mapping MD5 hashes to Resource objects.
        attachments_dir: Path where non-inline attachments are saved.
        note_title: Title of the note (for attachment folder naming).

    Returns:
        Tuple of (html_string, list of resources saved to disk).
    """
    saved_resources: list[Resource] = []

    if not enml_content.strip():
        return "", saved_resources

    # Clean up the ENML - strip XML declaration and DOCTYPE
    enml_content = re.sub(r'<\?xml[^?]*\?>', '', enml_content)
    enml_content = re.sub(r'<!DOCTYPE[^>]*>', '', enml_content)
    enml_content = enml_content.strip()

    if not enml_content:
        return "", saved_resources

    # Parse ENML as XML
    try:
        root = ET.fromstring(enml_content)
    except ET.ParseError:
        # If parsing fails, try wrapping in a root element
        try:
            root = ET.fromstring(f"<en-note>{enml_content}</en-note>")
        except ET.ParseError:
            # Last resort: return as plain text
            return f"<p>{_escape_html(enml_content)}</p>", saved_resources

    # Process the tree
    _process_element(root, resource_map, saved_resources, attachments_dir, note_title)

    # Convert back to string
    if root.tag == "en-note":
        root.tag = "div"

    html = ET.tostring(root, encoding="unicode", method="html")

    # Clean up empty divs and normalize whitespace
    html = re.sub(r'<div\s*/>', '', html)

    return html, saved_resources


def _process_element(
    elem: ET.Element,
    resource_map: dict[str, Resource],
    saved_resources: list[Resource],
    attachments_dir: str | None,
    note_title: str,
) -> None:
    """Recursively process ENML elements, converting custom tags in-place."""
    # Process children first (iterate over a copy to allow modification)
    children = list(elem)
    for child in children:
        _process_element(child, resource_map, saved_resources, attachments_dir, note_title)

    # Handle en-media tags
    if elem.tag == "en-media":
        _convert_en_media(elem, resource_map, saved_resources, attachments_dir, note_title)

    # Handle en-todo tags
    elif elem.tag == "en-todo":
        _convert_en_todo(elem)

    # Handle en-crypt tags
    elif elem.tag == "en-crypt":
        _convert_en_crypt(elem)


def _convert_en_media(
    elem: ET.Element,
    resource_map: dict[str, Resource],
    saved_resources: list[Resource],
    attachments_dir: str | None,
    note_title: str,
) -> None:
    """Convert <en-media> to appropriate HTML (img, link, etc.)."""
    hash_val = elem.get("hash", "")
    resource = resource_map.get(hash_val)

    if resource is None:
        # Resource not found - replace with placeholder
        elem.tag = "p"
        elem.text = f"[Missing attachment: {hash_val[:8]}...]"
        elem.attrib.clear()
        return

    if _is_image(resource.mime_type) and len(resource.data) <= MAX_INLINE_IMAGE_SIZE:
        # Inline image as data URI
        elem.tag = "img"
        elem.attrib.clear()
        elem.set("src", _resource_to_data_uri(resource))
        if resource.width:
            elem.set("width", str(resource.width))
        if resource.height:
            elem.set("height", str(resource.height))
        elem.set("alt", resource.filename)
    else:
        # Non-image or large image: reference as saved file
        saved_resources.append(resource)
        elem.tag = "p"
        elem.attrib.clear()

        icon = _get_file_icon(resource.mime_type)
        elem.text = f"{icon} [Attachment: {resource.filename}]"

        if attachments_dir:
            elem.text += f" (saved to attachments folder)"


def _convert_en_todo(elem: ET.Element) -> None:
    """Convert <en-todo> to a Unicode checkbox character."""
    checked = elem.get("checked", "false").lower() == "true"
    elem.tag = "span"
    elem.attrib.clear()
    elem.text = CHECKBOX_CHECKED if checked else CHECKBOX_UNCHECKED
    elem.text += " "


def _convert_en_crypt(elem: ET.Element) -> None:
    """Convert <en-crypt> to a placeholder."""
    elem.tag = "p"
    elem.attrib.clear()
    elem.text = "[Encrypted content - not migrated]"
    # Remove all children
    for child in list(elem):
        elem.remove(child)


def _get_file_icon(mime_type: str) -> str:
    """Return a text icon based on MIME type."""
    if mime_type.startswith("image/"):
        return "[IMG]"
    elif mime_type == "application/pdf":
        return "[PDF]"
    elif mime_type.startswith("audio/"):
        return "[AUDIO]"
    elif mime_type.startswith("video/"):
        return "[VIDEO]"
    elif "word" in mime_type or "document" in mime_type:
        return "[DOC]"
    elif "excel" in mime_type or "spreadsheet" in mime_type:
        return "[XLS]"
    else:
        return "[FILE]"


def build_note_html(
    title: str,
    body_html: str,
    tags: list[str],
    created_str: str | None = None,
    source_url: str | None = None,
    tag_strategy: str = "body",
) -> str:
    """Build the final HTML content for an Apple Notes note.

    Args:
        title: Note title.
        body_html: Converted HTML body content.
        tags: List of Evernote tags.
        created_str: Human-readable creation date.
        source_url: Original web clip URL.
        tag_strategy: How to handle tags ("body", "skip").

    Returns:
        Complete HTML string for Apple Notes.
    """
    parts = []

    # Body content
    if body_html:
        parts.append(body_html)

    # Metadata footer
    metadata_lines = []

    if tags and tag_strategy == "body":
        tag_str = " ".join(f"#{tag.replace(' ', '_')}" for tag in tags)
        metadata_lines.append(f"Tags: {tag_str}")

    if source_url:
        metadata_lines.append(f'Source: <a href="{_escape_html(source_url)}">{_escape_html(source_url)}</a>')

    if created_str:
        metadata_lines.append(f"Originally created: {created_str}")

    if metadata_lines:
        parts.append("<hr>")
        parts.append("<p><small>" + "<br>".join(metadata_lines) + "</small></p>")

    return "\n".join(parts)
