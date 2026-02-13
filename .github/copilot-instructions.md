# Copilot instructions for text_from_link

## Project overview
- Single-purpose CLI automation to extract text from a URL in the clipboard and save it to ~/Downloads.
- Core flow is in [extract.py](extract.py): read clipboard URL → try fast extraction via r.jina.ai → fallback to Playwright browser → write timestamped file.

## Key components and data flow
- Clipboard input: `get_url_from_clipboard()` uses `pyperclip` and validates URL prefix.
- Fast path: `extract_with_jina()` calls https://r.jina.ai/<url> via `requests`.
- Robust path: `extract_with_playwright()` launches Chromium via Playwright and uses `page.inner_text("body")`.
- Output: `save_to_file()` writes `Source: <url>` + content to ~/Downloads as `extracted_YYYY-MM-DD_HH-MM-SS.txt`.

## Developer workflows
- Setup (creates venv + installs deps + Playwright Chromium): run [setup.sh](setup.sh).
- Run locally with venv: use [run_extraction.sh](run_extraction.sh) (activates venv and runs `extract.py`).
- Shortcut integration is described in [README.md](README.md).

## Project-specific conventions
- Prefer small, single-file changes in [extract.py](extract.py); no package structure.
- Keep stdout messages user-friendly (these are shown when invoked by a keyboard shortcut).
- Fallback logic relies on content length check (<100 chars) before Playwright.

## External dependencies and integration points
- `pyperclip` for clipboard access; requires a valid URL in the clipboard.
- `requests` to call r.jina.ai for fast extraction.
- `playwright` + Chromium for robust extraction (installed by `playwright install chromium`).
- Output path is hardcoded to `~/Downloads`.

## Files to reference when updating behavior
- Main logic: [extract.py](extract.py)
- Setup and run scripts: [setup.sh](setup.sh), [run_extraction.sh](run_extraction.sh)
- Usage and shortcut setup: [README.md](README.md)