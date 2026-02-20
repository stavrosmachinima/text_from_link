# Copilot instructions for text_from_link

## Project overview
- Single-file CLI tool ([extract.py](extract.py)) that extracts text or API specs from a URL and saves to `~/Downloads`.
- Input: URL from CLI argument (`sys.argv[1]`) or system clipboard via `pyperclip`.
- Output: timestamped file (`extracted_YYYY-MM-DD_HH-MM-SS.<ext>`) where ext is `json`, `yaml`, `html`, or `txt`. Content is also copied back to clipboard.

## Extraction pipeline (order matters)
1. **AI share shortcut** — URLs matching `AI_SHARE_RULES` (Claude, ChatGPT, Gemini, Poe, Perplexity, Grok share links) go through `extract_with_jina()` via `r.jina.ai` with rendering headers (`X-Timeout: 60`, `X-No-Cache`, `X-Engine: browser`). Quality gates reject "Loading..." placeholders and Jina's "not yet fully loaded" warning.
2. **AI share Playwright fallback** — if Jina fails quality checks, `extract_ai_share_with_playwright()` renders the page with `networkidle` + a body-text stabilization poll (1s intervals, 4 consecutive stable checks = 4s no growth, up to 15s total extra wait). This is a dedicated path — it does NOT fall through to the generic pipeline.
3. **Direct fetch + Swagger discovery** — `extract_openapi_from_url()` fetches the URL with `requests`. If JSON/YAML looks like an OpenAPI spec, saved directly. If HTML looks like Swagger UI, scrapes for spec URLs (configUrl, common paths like `/v3/api-docs`).
4. **Generic Playwright fallback** — `extract_with_playwright()` renders with `domcontentloaded` + 1.5s fixed wait, retries Swagger spec discovery on rendered HTML, falls back to stripped text.
5. **Raw fallback** — if Playwright finds nothing better, the direct-fetch result from step 3 is saved as-is.

## Result dict pattern
Every extraction function returns `{"content", "ext", "source_url", "method"}` or `None`. The `method` string (e.g. `"jina-ai-share"`, `"playwright-ai-share"`, `"swagger-spec-discovered"`) is written into the output file header and printed to stdout.

## Key conventions
- **Single-file architecture**: all logic lives in [extract.py](extract.py). No package structure; avoid splitting into modules.
- **User-facing stdout**: print messages are shown via keyboard shortcut notifications — keep them concise and helpful.
- **TLS disabled**: `verify=False` on all requests; Playwright uses `ignore_https_errors=True`. Intentional for internal/test endpoints.
- **Retry policy**: `create_session()` configures 3 retries with 0.6s backoff on 429/5xx via `HTTPAdapter`.
- **URL normalization**: `normalize_url()` strips quotes/brackets, auto-prepends `https://`, rejects non-http(s) schemes.
- **`fetch_response()` accepts optional `headers`** dict for per-call header overrides (used by Jina path).

## Testing
- Tests are in [test_extract.py](test_extract.py) using `pytest` with `unittest.mock`.
- Run: `./venv/bin/python -m pytest test_extract.py -v`
- Tests mock HTTP responses and function calls — no network or browser needed.
- Cover: `normalize_url()` edge cases, `is_ai_share_url()` matching, Jina quality gate rejections, `main()` fallback flow (Jina → Playwright → give up).

## Developer workflows
- **Setup**: `bash setup.sh` (creates venv, installs deps from [requirements.txt](requirements.txt), runs `playwright install chromium`).
- **Run**: `./run_extraction.sh` or `./venv/bin/python extract.py [optional-url]`.
- **Test**: `./venv/bin/python -m pytest test_extract.py -v`
- **Dependencies**: `playwright`, `pyperclip`, `requests`, `PyYAML`, `pytest` (dev).

## When modifying extraction logic
- Swagger spec candidate URLs are built by `extract_candidates_from_text()` (regex on HTML) + `get_common_spec_urls()` (well-known paths) + `maybe_expand_swagger_config()` (follows config/initializer URLs).
- The `dedupe()` helper preserves insertion order — use it when combining candidate lists.
- `parse_json_or_yaml()` tries JSON first, then YAML; returns `(parsed_obj, pretty_string, ext)`.
- `is_openapi_object()` checks for `openapi`, `swagger`, or `paths`+`info` keys to identify specs.
- AI share pages have a dedicated pipeline (Jina → `extract_ai_share_with_playwright`). Do not route them through the generic Swagger/Playwright path.