"""Tests for extract.py — covers URL helpers, Jina quality gates, and main() fallback flow."""

from unittest.mock import MagicMock, patch

import pytest

from extract import (
    extract_with_jina,
    is_ai_share_url,
    normalize_url,
)


# ---------------------------------------------------------------------------
# normalize_url
# ---------------------------------------------------------------------------

class TestNormalizeUrl:
    def test_plain_url(self):
        assert normalize_url("https://example.com") == "https://example.com"

    def test_prepends_https_when_no_scheme(self):
        assert normalize_url("example.com/page") == "https://example.com/page"

    def test_strips_surrounding_quotes_and_brackets(self):
        assert normalize_url('"https://example.com"') == "https://example.com"
        assert normalize_url("<https://example.com>") == "https://example.com"
        assert normalize_url("[https://example.com]") == "https://example.com"

    def test_rejects_empty(self):
        assert normalize_url("") is None
        assert normalize_url("   ") is None

    def test_rejects_non_http_scheme(self):
        assert normalize_url("ftp://example.com") is None
        assert normalize_url("file:///etc/passwd") is None

    def test_bare_word_gets_https_prepended(self):
        # urlparse treats "notaurl" as a valid netloc after https:// is added
        assert normalize_url("notaurl") == "https://notaurl"

    def test_http_scheme_accepted(self):
        assert normalize_url("http://example.com") == "http://example.com"


# ---------------------------------------------------------------------------
# is_ai_share_url
# ---------------------------------------------------------------------------

class TestIsAiShareUrl:
    @pytest.mark.parametrize(
        "url",
        [
            "https://claude.ai/share/abc-123",
            "https://chatgpt.com/share/abc-123",
            "https://chat.openai.com/share/abc-123",
            "https://gemini.google.com/share/abc-123",
            "https://poe.com/s/abc123",
            "https://perplexity.ai/share/abc-123",
            "https://perplexity.ai/thread/abc-123",
            "https://grok.com/share/abc-123",
        ],
    )
    def test_recognised_share_urls(self, url):
        assert is_ai_share_url(url) is True

    @pytest.mark.parametrize(
        "url",
        [
            "https://example.com/share/abc",
            "https://claude.ai/chat/abc",
            "https://chatgpt.com/c/abc",
            "https://google.com",
        ],
    )
    def test_non_share_urls(self, url):
        assert is_ai_share_url(url) is False


# ---------------------------------------------------------------------------
# extract_with_jina — quality gate tests
# ---------------------------------------------------------------------------

def _make_mock_response(text, status_code=200):
    """Build a minimal mock that quacks like requests.Response."""
    resp = MagicMock()
    resp.text = text
    resp.status_code = status_code
    resp.ok = status_code < 400
    resp.raise_for_status = MagicMock()
    resp.headers = {"content-type": "text/plain"}
    return resp


def _make_session_returning(text):
    """Return a mock session whose .get() yields the given text."""
    session = MagicMock()
    session.get.return_value = _make_mock_response(text)
    return session


class TestExtractWithJina:
    def test_rejects_empty_body(self):
        session = _make_session_returning("")
        assert extract_with_jina(session, "https://claude.ai/share/x") is None

    def test_rejects_short_body(self):
        session = _make_session_returning("Too short.")
        assert extract_with_jina(session, "https://claude.ai/share/x") is None

    def test_rejects_not_yet_fully_loaded_warning(self):
        body = (
            "Title: Test\n\n"
            "URL Source: https://claude.ai/share/x\n\n"
            "Warning: This page maybe not yet fully loaded, consider explicitly "
            "specify a timeout.\n\n"
            "Markdown Content:\nLoading...\n\nTest page | Claude"
        )
        session = _make_session_returning(body)
        assert extract_with_jina(session, "https://claude.ai/share/x") is None

    def test_rejects_loading_placeholder_in_markdown_content(self):
        body = (
            "Title: Test\n\n"
            "URL Source: https://claude.ai/share/x\n\n"
            "Markdown Content:\nLoading...\n"
        )
        session = _make_session_returning(body)
        assert extract_with_jina(session, "https://claude.ai/share/x") is None

    def test_rejects_please_wait_placeholder(self):
        body = (
            "Title: Test\n\n"
            "URL Source: https://claude.ai/share/x\n\n"
            "Markdown Content:\nPlease wait while we load the conversation.\n"
        )
        session = _make_session_returning(body)
        assert extract_with_jina(session, "https://claude.ai/share/x") is None

    def test_rejects_error_at_start(self):
        session = _make_session_returning(
            "Error: something went wrong " + "x" * 100
        )
        assert extract_with_jina(session, "https://claude.ai/share/x") is None

    def test_accepts_good_content(self):
        body = (
            "Title: My Chat\n\n"
            "URL Source: https://claude.ai/share/x\n\n"
            "Markdown Content:\n"
            + "This is the actual conversation content. " * 10
        )
        session = _make_session_returning(body)
        result = extract_with_jina(session, "https://claude.ai/share/x")
        assert result is not None
        assert result["method"] == "jina-ai-share"
        assert result["ext"] == "txt"

    def test_sends_jina_headers(self):
        session = _make_session_returning("Good content. " * 20)
        extract_with_jina(session, "https://claude.ai/share/x")
        call_kwargs = session.get.call_args
        hdrs = call_kwargs.kwargs.get("headers") or call_kwargs[1].get("headers")
        assert hdrs is not None
        assert hdrs["X-Timeout"] == "60"
        assert hdrs["X-No-Cache"] == "true"
        assert hdrs["X-Engine"] == "browser"

    def test_returns_none_on_request_failure(self):
        session = MagicMock()
        session.get.side_effect = Exception("connection refused")
        assert extract_with_jina(session, "https://claude.ai/share/x") is None


# ---------------------------------------------------------------------------
# main() — AI share fallback flow
# ---------------------------------------------------------------------------

class TestMainAiShareFallback:
    @patch("extract.save_result")
    @patch("extract.extract_with_jina")
    @patch("extract.get_input_url", return_value="https://claude.ai/share/abc")
    @patch("extract.create_session")
    def test_jina_success_saves_and_returns(
        self, mock_session, mock_url, mock_jina, mock_save
    ):
        mock_jina.return_value = {
            "content": "chat text",
            "ext": "txt",
            "source_url": "https://r.jina.ai/...",
            "method": "jina-ai-share",
        }
        from extract import main

        main()
        mock_save.assert_called_once()
        assert mock_save.call_args[0][0]["method"] == "jina-ai-share"

    @patch("extract.save_result")
    @patch("extract.extract_ai_share_with_playwright")
    @patch("extract.extract_with_jina", return_value=None)
    @patch("extract.get_input_url", return_value="https://claude.ai/share/abc")
    @patch("extract.create_session")
    def test_jina_fail_falls_through_to_playwright(
        self, mock_session, mock_url, mock_jina, mock_pw, mock_save
    ):
        mock_pw.return_value = {
            "content": "playwright text",
            "ext": "txt",
            "source_url": "https://claude.ai/share/abc",
            "method": "playwright-ai-share",
        }
        from extract import main

        main()
        mock_pw.assert_called_once()
        mock_save.assert_called_once()
        assert mock_save.call_args[0][0]["method"] == "playwright-ai-share"

    @patch("extract.save_result")
    @patch("extract.extract_ai_share_with_playwright", return_value=None)
    @patch("extract.extract_with_jina", return_value=None)
    @patch("extract.get_input_url", return_value="https://claude.ai/share/abc")
    @patch("extract.create_session")
    def test_both_fail_does_not_save(
        self, mock_session, mock_url, mock_jina, mock_pw, mock_save
    ):
        from extract import main

        main()
        mock_save.assert_not_called()

    @patch("extract.save_result")
    @patch("extract.extract_openapi_from_url")
    @patch("extract.get_input_url", return_value="https://example.com/api")
    @patch("extract.create_session")
    def test_non_share_url_skips_jina_entirely(
        self, mock_session, mock_url, mock_openapi, mock_save
    ):
        mock_openapi.return_value = {
            "content": "{}",
            "ext": "json",
            "source_url": "https://example.com/api",
            "method": "direct-openapi",
        }
        from extract import main

        main()
        mock_openapi.assert_called_once()
        mock_save.assert_called_once()
