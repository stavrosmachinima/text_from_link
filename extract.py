import datetime
import json
import os
import re
import sys
from urllib.parse import urljoin, urlparse

import pyperclip
import requests
import urllib3
import yaml
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

REQUEST_TIMEOUT = (10, 40)
PLAYWRIGHT_TIMEOUT_MS = 45000
COMMON_SPEC_PATHS = [
    "/v3/api-docs",
    "/v2/api-docs",
    "/openapi.json",
    "/swagger.json",
    "/api-docs",
    "/api/openapi.json",
    "/api/swagger.json",
]
AI_SHARE_RULES = [
    ("claude.ai", re.compile(r"^/share/", re.IGNORECASE)),
    ("chatgpt.com", re.compile(r"^/share/", re.IGNORECASE)),
    ("chat.openai.com", re.compile(r"^/share/", re.IGNORECASE)),
    ("gemini.google.com", re.compile(r"^/share/", re.IGNORECASE)),
    ("poe.com", re.compile(r"^/s/", re.IGNORECASE)),
    ("perplexity.ai", re.compile(r"/(share|thread)/", re.IGNORECASE)),
    ("grok.com", re.compile(r"^/share/", re.IGNORECASE)),
]


def normalize_url(raw_value):
    value = raw_value.strip().strip("\"'<>[]()")
    if not value:
        return None

    parsed = urlparse(value)
    if not parsed.scheme:
        value = f"https://{value}"
        parsed = urlparse(value)

    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None

    return value


def host_matches(host, domain):
    return host == domain or host.endswith(f".{domain}")


def is_ai_share_url(url):
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    path = parsed.path or "/"

    for domain, pattern in AI_SHARE_RULES:
        if host_matches(host, domain) and pattern.search(path):
            return True

    return False


def get_input_url():
    if len(sys.argv) > 1:
        candidate = normalize_url(sys.argv[1])
        if candidate:
            return candidate
        print(f"Error: '{sys.argv[1]}' is not a valid URL.")
        return None

    try:
        clipboard_value = pyperclip.paste().strip()
    except Exception as exc:
        print(f"Error reading clipboard: {exc}")
        return None

    candidate = normalize_url(clipboard_value)
    if not candidate:
        print(f"Error: Clipboard content '{clipboard_value}' does not look like a URL.")
        return None
    return candidate


def create_session():
    session = requests.Session()
    retries = Retry(
        total=3,
        connect=3,
        read=3,
        backoff_factor=0.6,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "HEAD"],
    )
    adapter = HTTPAdapter(max_retries=retries)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    session.headers.update(
        {
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            )
        }
    )
    return session


def fetch_response(session, url, quiet=False, headers=None):
    try:
        response = session.get(
            url,
            verify=False,
            timeout=REQUEST_TIMEOUT,
            allow_redirects=True,
            headers=headers,
        )
        response.raise_for_status()
        return response
    except Exception as exc:
        if not quiet:
            print(f"Request failed for {url}: {exc}")
        return None


def is_openapi_object(obj):
    return isinstance(obj, dict) and (
        "openapi" in obj or "swagger" in obj or ("paths" in obj and "info" in obj)
    )


def looks_like_swagger_page(text):
    lower = text.lower()
    markers = [
        "swagger-ui",
        "swagger ui",
        "openapi",
        "api-docs",
        "swagger-initializer",
    ]
    return any(marker in lower for marker in markers)


def parse_json_or_yaml(text):
    try:
        parsed = json.loads(text)
        pretty = json.dumps(parsed, indent=2, ensure_ascii=False)
        return parsed, pretty, "json"
    except Exception:
        pass

    try:
        parsed = yaml.safe_load(text)
        if parsed is None:
            return None, None, None
        pretty = yaml.safe_dump(parsed, sort_keys=False, allow_unicode=True)
        return parsed, pretty, "yaml"
    except Exception:
        return None, None, None


def extract_with_jina(session, url):
    print("Trying Jina extraction for AI share URL...")
    jina_url = f"https://r.jina.ai/{url}"
    jina_headers = {
        "X-Timeout": "60",
        "X-No-Cache": "true",
        "X-Engine": "browser",
    }
    response = fetch_response(session, jina_url, quiet=True, headers=jina_headers)
    if not response:
        return None

    text = response.text.strip()
    if not text:
        return None

    lower = text.lower()
    if len(text) < 80:
        return None
    if re.search(r"^(error|not found|forbidden|access denied)\b", lower):
        return None

    # Jina warns us when the page didn't fully render
    if "not yet fully loaded" in lower:
        print("Jina reported page not fully loaded, skipping.")
        return None

    # Check if the actual markdown content is just SPA loading placeholders
    md_match = re.search(r"Markdown Content:\s*(.+)", text, flags=re.DOTALL)
    if md_match:
        md_body = md_match.group(1).strip()
        if len(md_body) < 80 or re.match(
            r"^(loading|please wait|javascript required)",
            md_body.lower(),
        ):
            print("Jina returned placeholder content, skipping.")
            return None

    return {
        "content": text,
        "ext": "txt",
        "source_url": jina_url,
        "method": "jina-ai-share",
    }


def extract_candidates_from_text(text, base_url):
    candidates = []

    direct_patterns = [
        r"configUrl\s*:\s*['\"]([^'\"]+)['\"]",
        r"\burl\s*:\s*['\"]([^'\"]+)['\"]",
        r"['\"](\/[^'\"]*(?:openapi|swagger|api-docs)[^'\"]*)['\"]",
        r"['\"]([^'\"]+\.(?:json|ya?ml))['\"]",
    ]
    for pattern in direct_patterns:
        for match in re.findall(pattern, text, flags=re.IGNORECASE):
            candidates.append(urljoin(base_url, match.strip()))

    for script_src in re.findall(
        r"<script[^>]+src=['\"]([^'\"]+)['\"]", text, flags=re.IGNORECASE
    ):
        script_url = urljoin(base_url, script_src.strip())
        if "swagger" in script_url.lower() or "initializer" in script_url.lower():
            candidates.append(script_url)

    return dedupe(candidates)


def get_common_spec_urls(page_url):
    parsed = urlparse(page_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"

    base_path = parsed.path or "/"
    if not base_path.endswith("/"):
        base_path = f"{base_path.rsplit('/', 1)[0]}/"
    if not base_path.startswith("/"):
        base_path = f"/{base_path}"
    base_dir = f"{origin}{base_path}"

    candidates = []
    for path in COMMON_SPEC_PATHS:
        candidates.append(urljoin(origin, path))
        candidates.append(urljoin(base_dir, path.lstrip("/")))
    return dedupe(candidates)


def maybe_expand_swagger_config(session, candidate_url):
    if "config" not in candidate_url.lower() and "initializer" not in candidate_url.lower():
        return []

    response = fetch_response(session, candidate_url, quiet=True)
    if not response:
        return []

    text = response.text
    try:
        payload = response.json()
    except Exception:
        payload = None

    urls = []
    if isinstance(payload, dict):
        if isinstance(payload.get("url"), str):
            urls.append(urljoin(candidate_url, payload["url"]))
        if isinstance(payload.get("urls"), list):
            for item in payload["urls"]:
                if isinstance(item, dict) and isinstance(item.get("url"), str):
                    urls.append(urljoin(candidate_url, item["url"]))

    for match in re.findall(r"\burl\s*:\s*['\"]([^'\"]+)['\"]", text):
        urls.append(urljoin(candidate_url, match.strip()))

    return dedupe(urls)


def dedupe(items):
    seen = set()
    result = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    return result


def extract_openapi_from_url(session, url):
    response = fetch_response(session, url)
    if not response:
        return None

    text = response.text
    parsed, pretty, ext = parse_json_or_yaml(text)
    if parsed is not None:
        method = "direct-openapi" if is_openapi_object(parsed) else "direct-structured"
        return {
            "content": pretty,
            "ext": ext,
            "source_url": url,
            "method": method,
        }

    if not looks_like_swagger_page(text):
        content_type = response.headers.get("content-type", "")
        ext = "html" if "html" in content_type.lower() else "txt"
        return {
            "content": text,
            "ext": ext,
            "source_url": url,
            "method": "direct-raw",
        }

    candidates = extract_candidates_from_text(text, url)
    expanded_candidates = []
    for candidate in candidates:
        expanded_candidates.extend(maybe_expand_swagger_config(session, candidate))

    candidates = dedupe(candidates + expanded_candidates + get_common_spec_urls(url))

    for candidate in dedupe(candidates):
        if candidate.endswith(".js"):
            continue
        candidate_response = fetch_response(session, candidate, quiet=True)
        if not candidate_response:
            continue
        parsed, pretty, ext = parse_json_or_yaml(candidate_response.text)
        if parsed is not None and is_openapi_object(parsed):
            return {
                "content": pretty,
                "ext": ext,
                "source_url": candidate,
                "method": "swagger-spec-discovered",
            }

    content_type = response.headers.get("content-type", "")
    ext = "html" if "html" in content_type.lower() else "txt"
    return {
        "content": text,
        "ext": ext,
        "source_url": url,
        "method": "direct-raw",
    }


def extract_ai_share_with_playwright(url):
    print("Falling back to Playwright for AI share page...")
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(ignore_https_errors=True)
            page = context.new_page()
            page.goto(url, wait_until="networkidle", timeout=60000)

            # Poll until body text stabilises (4 consecutive 1s checks with no growth)
            prev_len = 0
            stable_count = 0
            for _ in range(15):
                page.wait_for_timeout(1000)
                current_text = page.inner_text("body")
                current_len = len(current_text)
                if current_len > 100 and current_len == prev_len:
                    stable_count += 1
                    if stable_count >= 4:
                        break
                else:
                    stable_count = 0
                prev_len = current_len

            text = page.inner_text("body").strip()
            base_url = page.url
            browser.close()

            if not text or len(text) < 80:
                return None

            return {
                "content": text,
                "ext": "txt",
                "source_url": base_url,
                "method": "playwright-ai-share",
            }
    except PlaywrightTimeoutError as exc:
        print(f"Playwright timed out: {exc}")
    except Exception as exc:
        print(f"Playwright extraction failed: {exc}")
    return None


def extract_with_playwright(session, url):
    print("Falling back to Playwright for dynamic pages...")
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(ignore_https_errors=True)
            page = context.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=PLAYWRIGHT_TIMEOUT_MS)
            page.wait_for_timeout(1500)

            html = page.content()
            base_url = page.url
            browser.close()

            candidates = extract_candidates_from_text(html, base_url)
            candidates.extend(get_common_spec_urls(base_url))
            for candidate in dedupe(candidates):
                if candidate.endswith(".js"):
                    continue
                candidate_response = fetch_response(session, candidate, quiet=True)
                if not candidate_response:
                    continue
                parsed, pretty, ext = parse_json_or_yaml(candidate_response.text)
                if parsed is not None and is_openapi_object(parsed):
                    return {
                        "content": pretty,
                        "ext": ext,
                        "source_url": candidate,
                        "method": "playwright-swagger-discovered",
                    }

            text = re.sub(r"<[^>]+>", " ", html)
            text = re.sub(r"\s+", " ", text).strip()
            return {
                "content": text,
                "ext": "txt",
                "source_url": base_url,
                "method": "playwright-rendered-text",
            }
    except PlaywrightTimeoutError as exc:
        print(f"Playwright timed out: {exc}")
    except Exception as exc:
        print(f"Playwright extraction failed: {exc}")
    return None


def save_result(result):
    downloads_dir = os.path.expanduser("~/Downloads")
    os.makedirs(downloads_dir, exist_ok=True)

    timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filename = f"extracted_{timestamp}.{result['ext']}"
    filepath = os.path.join(downloads_dir, filename)

    with open(filepath, "w", encoding="utf-8") as output_file:
        if result["ext"] in ("json", "yaml"):
            output_file.write(result["content"])
        else:
            output_file.write(f"Source: {result['source_url']}\n")
            output_file.write(f"Method: {result['method']}\n\n")
            output_file.write(result["content"])

    try:
        pyperclip.copy(result["content"])
        print("Copied extracted content to clipboard.")
    except Exception as exc:
        print(f"Clipboard copy skipped: {exc}")

    print(f"Successfully saved to: {filepath}")
    print(f"Source URL used: {result['source_url']}")
    print(f"Extraction method: {result['method']}")
    return filepath


def main():
    url = get_input_url()
    if not url:
        return

    session = create_session()

    if is_ai_share_url(url):
        jina_result = extract_with_jina(session, url)
        if jina_result:
            save_result(jina_result)
            return
        print("Jina extraction failed, trying Playwright for AI share page...")
        pw_result = extract_ai_share_with_playwright(url)
        if pw_result:
            save_result(pw_result)
            return
        print("AI share extraction failed with all methods.")
        return

    print("Trying direct extraction...")
    result = extract_openapi_from_url(session, url)

    if result and result["method"] in ("direct-openapi", "swagger-spec-discovered"):
        save_result(result)
        return

    browser_result = extract_with_playwright(session, url)
    if browser_result and browser_result["method"] in (
        "playwright-swagger-discovered",
        "playwright-rendered-text",
    ):
        save_result(browser_result)
        return

    if result:
        save_result(result)
        return

    print("Failed to extract content from all methods.")


if __name__ == "__main__":
    main()
