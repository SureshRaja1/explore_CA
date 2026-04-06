"""Handle saving and organizing note attachments to disk."""

import hashlib
import re
from pathlib import Path

from .enex_parser import Resource


def slugify(text: str) -> str:
    """Convert text to a filesystem-safe slug."""
    text = text.lower().strip()
    text = re.sub(r'[^\w\s-]', '', text)
    text = re.sub(r'[\s_]+', '_', text)
    text = re.sub(r'-+', '-', text)
    return text[:100]  # Limit length


def save_resource(
    resource: Resource,
    output_dir: Path,
    notebook_name: str,
    note_title: str,
) -> Path:
    """Save a resource to disk in an organized folder structure.

    Structure: output_dir/notebook_name/note_title_slug/filename

    Returns the path where the file was saved.
    """
    note_slug = slugify(note_title) or "untitled"
    notebook_slug = slugify(notebook_name) or "default"

    dest_dir = output_dir / notebook_slug / note_slug
    dest_dir.mkdir(parents=True, exist_ok=True)

    # Ensure unique filename
    filename = resource.filename
    if not filename:
        filename = f"attachment_{resource.hash_md5[:8]}{resource.extension}"

    dest_path = dest_dir / filename
    counter = 1
    while dest_path.exists():
        stem = Path(filename).stem
        suffix = Path(filename).suffix
        dest_path = dest_dir / f"{stem}_{counter}{suffix}"
        counter += 1

    dest_path.write_bytes(resource.data)
    return dest_path


def verify_resource_integrity(resource: Resource) -> bool:
    """Verify that a resource's data matches its MD5 hash."""
    computed = hashlib.md5(resource.data).hexdigest()
    return computed == resource.hash_md5


def save_all_resources(
    resources: list[Resource],
    output_dir: Path,
    notebook_name: str,
    note_title: str,
) -> list[tuple[Resource, Path]]:
    """Save multiple resources and return list of (resource, saved_path) tuples."""
    results = []
    for resource in resources:
        path = save_resource(resource, output_dir, notebook_name, note_title)
        results.append((resource, path))
    return results
