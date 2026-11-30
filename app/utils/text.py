"""Text cleaning, truncation, and normalization utilities for Opportunity Scout."""

from __future__ import annotations

import html
import re

_HTML_TAG_PATTERN = re.compile(r"<[^>]+>")
_MULTIPLE_SPACES_PATTERN = re.compile(r"\s+")


def clean_whitespace(text: str) -> str:
    """Normalize internal and external whitespace."""
    if not text:
        return ""
    return _MULTIPLE_SPACES_PATTERN.sub(" ", text).strip()


def strip_html_tags(text: str) -> str:
    """Remove HTML markup and unescape HTML entities."""
    if not text:
        return ""
    stripped = _HTML_TAG_PATTERN.sub(" ", text)
    unescaped = html.unescape(stripped)
    return clean_whitespace(unescaped)


def truncate_text(text: str, max_length: int = 100, suffix: str = "...") -> str:
    """Truncate text to max_length respecting word boundaries where possible."""
    if not text or len(text) <= max_length:
        return text or ""

    limit = max(0, max_length - len(suffix))
    truncated = text[:limit].rstrip()
    return truncated + suffix


def normalize_query(query: str) -> str:
    """Normalize user search query or keyword."""
    if not query:
        return ""
    return clean_whitespace(query.lower())
