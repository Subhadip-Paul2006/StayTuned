"""Unit tests for app.utils (dates, text, urls) (OS-001)."""

import datetime
from app.utils.dates import get_current_time, is_expired, parse_date
from app.utils.text import clean_whitespace, normalize_query, strip_html_tags, truncate_text
from app.utils.urls import is_safe_url, normalize_url


def test_dates_parsing_and_expiration():
    parsed = parse_date("2026-11-30")
    assert parsed is not None
    assert parsed.year == 2026
    assert parsed.month == 11
    assert parsed.day == 30

    assert parse_date("Unknown") is None
    assert parse_date(None) is None

    # Expiration: a date far in the past must be expired
    assert is_expired("2020-01-01") is True

    # A date far in the future must not be expired
    assert is_expired("2099-01-01") is False

    # Unknown date is not expired
    assert is_expired("Unknown") is False


def test_text_utilities():
    assert clean_whitespace("  hello   world  \n\t") == "hello world"
    assert strip_html_tags("<h3>Hackathon <b>2026</b></h3>") == "Hackathon 2026"
    assert truncate_text("A very long title that needs truncation", max_length=20) == "A very long title..."
    assert normalize_query("  HACKATHONS in AI  ") == "hackathons in ai"


def test_url_safety_and_normalization():
    # Safe public URLs
    assert is_safe_url("https://devpost.com/hackathons") is True
    assert is_safe_url("http://example.com/events") is True

    # Dangerous schemes
    assert is_safe_url("file:///etc/passwd") is False
    assert is_safe_url("javascript:alert(1)") is False
    assert is_safe_url("data:text/html;base64,PHNjcmlwdD4=") is False

    # SSRF targets
    assert is_safe_url("http://localhost:8000") is False
    assert is_safe_url("http://127.0.0.1:8080") is False
    assert is_safe_url("http://169.254.169.254/latest/meta-data/") is False
    assert is_safe_url("http://192.168.1.1") is False
    assert is_safe_url("http://10.0.0.1") is False

    # Normalization
    raw = "https://example.com/event/?utm_source=twitter&utm_medium=social#overview"
    normalized = normalize_url(raw)
    assert "utm_source" not in normalized
    assert "#overview" not in normalized
    assert normalized == "https://example.com/event"
