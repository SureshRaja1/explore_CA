---
name: notebooklm
description: Prepare repo content as a NotebookLM source bundle, or organize NotebookLM exports (audio overviews, notes) back into the repo. Use when the user mentions NotebookLM, "source bundle", "audio overview", or wants to sync notes/sources between this repo and NotebookLM.
---

# NotebookLM bundle helper

NotebookLM has no public API, so this skill works file-side only. It supports
two directions: exporting repo content for NotebookLM ingestion, and importing
NotebookLM exports back into the repo.

## Export: build a source bundle for NotebookLM

NotebookLM accepts these source types: PDF, `.txt`, `.md`, Google Docs/Slides,
URLs, YouTube links, and pasted text. Per-source size cap is ~500k words and
a notebook holds up to 300 sources (check current limits before relying on
them).

When the user asks to build a bundle:

1. Ask which subtree(s) of the repo to include (default: everything tracked
   by git, excluding `node_modules`, build output, and binary assets).
2. Write the bundle to `notebooklm/bundle-<YYYY-MM-DD>/` at the repo root.
3. For each included file:
   - `.md`, `.txt`, `.mdx` → copy as-is.
   - Source code → copy with a `.md` extension and wrap in a fenced code block
     so NotebookLM treats it as text. Prepend the original path as a header.
   - Files >450k words → split at heading boundaries into `part-1`, `part-2`.
   - Skip binaries, lockfiles, minified bundles, and anything in `.gitignore`.
4. Write `notebooklm/bundle-<DATE>/INDEX.md` listing every source file with
   its original repo path, so the user can trace anything back.
5. Also write `notebooklm/bundle-<DATE>/urls.txt` — one URL per line, pulled
   from markdown links in the included content. NotebookLM accepts these as
   web sources.
6. Tell the user the bundle path and how to upload (NotebookLM → Add sources
   → Upload, drag the folder contents in).

## Import: file NotebookLM exports into the repo

NotebookLM lets users export audio overviews (`.wav`/`.mp3`), study guides
(text), and notes. When the user drops these in:

1. Ask for a topic slug (kebab-case).
2. Move files into `notebooklm/exports/<slug>/` with predictable names:
   - audio overview → `audio-overview.<ext>`
   - study guide → `study-guide.md`
   - notes → `notes.md`
3. Generate `notebooklm/exports/<slug>/README.md` with frontmatter
   (`title`, `created`, `source_bundle` if known) so the content can later
   feed a static site.

## Things this skill does NOT do

- Log into NotebookLM. There's no API and browser automation violates Google's
  ToS — refuse if asked.
- Generate audio overviews. Only NotebookLM itself can do that.
- Sync incrementally. Each export is a fresh dated bundle; diffing is the
  user's job.

## Conventions

- All generated paths live under `notebooklm/` at the repo root. Add this
  directory to `.gitignore` if the user doesn't want bundles checked in
  (ask once, then remember the answer for the session).
- Date stamps use ISO `YYYY-MM-DD` in the user's local timezone.
- When word-counting for the 500k cap, count whitespace-separated tokens —
  NotebookLM's exact tokenizer isn't published, so leave a 10% margin.
