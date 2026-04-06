"""AppleScript bridge for creating notes and folders in Apple Notes.

Uses subprocess to call osascript on macOS. Provides fallback to
writing HTML to temp files for large notes that exceed AppleScript
string length limits.
"""

import subprocess
import tempfile
import time
from pathlib import Path


# Maximum AppleScript string length before we use temp file approach
MAX_APPLESCRIPT_STRING_LENGTH = 50_000


class AppleScriptError(Exception):
    """Raised when an AppleScript execution fails."""

    pass


def _escape_applescript_string(text: str) -> str:
    """Escape a string for safe embedding in AppleScript."""
    return text.replace("\\", "\\\\").replace('"', '\\"')


def _run_applescript(script: str, timeout: int = 60) -> str:
    """Execute an AppleScript and return stdout."""
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if result.returncode != 0:
            raise AppleScriptError(
                f"AppleScript failed (exit {result.returncode}): {result.stderr.strip()}"
            )
        return result.stdout.strip()
    except FileNotFoundError:
        raise AppleScriptError(
            "osascript not found. This tool requires macOS with Apple Notes."
        )
    except subprocess.TimeoutExpired:
        raise AppleScriptError(f"AppleScript timed out after {timeout}s")


def _run_applescript_from_file(script: str, timeout: int = 120) -> str:
    """Execute an AppleScript from a temporary file (for large scripts)."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".applescript", delete=False) as f:
        f.write(script)
        f.flush()
        script_path = f.name

    try:
        result = subprocess.run(
            ["osascript", script_path],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if result.returncode != 0:
            raise AppleScriptError(
                f"AppleScript failed (exit {result.returncode}): {result.stderr.strip()}"
            )
        return result.stdout.strip()
    except subprocess.TimeoutExpired:
        raise AppleScriptError(f"AppleScript timed out after {timeout}s")
    finally:
        Path(script_path).unlink(missing_ok=True)


def create_folder(folder_name: str) -> None:
    """Create a folder in Apple Notes if it doesn't exist."""
    escaped_name = _escape_applescript_string(folder_name)
    script = f'''
tell application "Notes"
    if not (exists folder "{escaped_name}") then
        make new folder with properties {{name:"{escaped_name}"}}
    end if
end tell
'''
    _run_applescript(script)


def create_note(
    title: str,
    html_body: str,
    folder_name: str,
    delay_after: float = 0.3,
) -> None:
    """Create a note in Apple Notes.

    For large HTML bodies, writes to a temp file and reads it in AppleScript
    to avoid string length limits.
    """
    escaped_title = _escape_applescript_string(title)
    escaped_folder = _escape_applescript_string(folder_name)

    if len(html_body) <= MAX_APPLESCRIPT_STRING_LENGTH:
        escaped_body = _escape_applescript_string(html_body)
        script = f'''
tell application "Notes"
    tell folder "{escaped_folder}"
        make new note with properties {{name:"{escaped_title}", body:"{escaped_body}"}}
    end tell
end tell
'''
        _run_applescript(script)
    else:
        # Write HTML to temp file and read in AppleScript
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".html", delete=False, encoding="utf-8"
        ) as f:
            f.write(html_body)
            html_path = f.name

        script = f'''
set htmlFile to POSIX file "{html_path}"
set htmlContent to read htmlFile as «class utf8»
tell application "Notes"
    tell folder "{escaped_folder}"
        make new note with properties {{name:"{escaped_title}", body:htmlContent}}
    end tell
end tell
'''
        try:
            _run_applescript_from_file(script)
        finally:
            Path(html_path).unlink(missing_ok=True)

    # Rate limiting to avoid overwhelming Apple Notes
    if delay_after > 0:
        time.sleep(delay_after)


def create_note_dry_run(
    title: str,
    html_body: str,
    folder_name: str,
    output_dir: Path,
) -> Path:
    """Dry-run mode: write the HTML to disk instead of Apple Notes.

    Returns the path to the written HTML file.
    """
    import re

    slug = re.sub(r'[^\w\s-]', '', title.lower())
    slug = re.sub(r'[\s]+', '_', slug)[:80]

    folder_dir = output_dir / folder_name
    folder_dir.mkdir(parents=True, exist_ok=True)

    html_path = folder_dir / f"{slug}.html"
    counter = 1
    while html_path.exists():
        html_path = folder_dir / f"{slug}_{counter}.html"
        counter += 1

    full_html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>{title}</title>
    <style>
        body {{ font-family: -apple-system, Helvetica, Arial, sans-serif; padding: 20px; max-width: 800px; margin: 0 auto; }}
        img {{ max-width: 100%; height: auto; }}
        hr {{ border: none; border-top: 1px solid #ccc; margin: 20px 0; }}
    </style>
</head>
<body>
<h1>{title}</h1>
{html_body}
</body>
</html>"""

    html_path.write_text(full_html, encoding="utf-8")
    return html_path


def check_apple_notes_available() -> bool:
    """Check if Apple Notes is available on this system."""
    try:
        _run_applescript('tell application "System Events" to get name of every process', timeout=10)
        return True
    except AppleScriptError:
        return False
