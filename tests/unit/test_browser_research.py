"""Unit tests for Browser Research Integration (OS-004)."""

import pytest
from app.config.settings import Settings
from app.research.browser import FetchedPage
from app.research.browser.obscura_client import ObscuraClient
from app.research.browser.playwright_client import PlaywrightClient
from app.research.fetchers import PageFetcher
from app.research.parsers import parse_html_page


def test_obscura_client_gated_when_unverified(tmp_path):
    settings = Settings(obscura_binary_path=str(tmp_path / "obscura.exe"))
    # Point repo_root to empty tmp_path (no .test-artifacts/obscura)
    client = ObscuraClient(settings=settings, repo_root=tmp_path)

    assert client.is_available() is False


@pytest.mark.asyncio
async def test_obscura_fetch_returns_unverified_error(tmp_path):
    settings = Settings(obscura_binary_path=str(tmp_path / "obscura.exe"))
    client = ObscuraClient(settings=settings, repo_root=tmp_path)

    result = await client.fetch_page("https://example.com")
    assert result.is_success is False
    assert result.error_code == "OBSCURA_UNVERIFIED_PENDING_POC"


def test_html_parser_text_and_links():
    html_sample = """
    <!DOCTYPE html>
    <html>
    <head><title>Hackathon 2026 Portal</title></head>
    <body>
        <h1>Welcome to Hack2Skill</h1>
        <p>Build AI projects and win prizes.</p>
        <a href="/hackathons/ai-build">Register Now</a>
        <a href="https://example.com/rules">Rules</a>
        <a href="javascript:alert(1)">Bad Link</a>
    </body>
    </html>
    """
    title, text, links = parse_html_page(html_sample, base_url="https://hack2skill.com")

    assert title == "Hackathon 2026 Portal"
    assert "Build AI projects and win prizes" in text
    assert "https://hack2skill.com/hackathons/ai-build" in links
    assert "https://example.com/rules" in links
    assert not any("javascript:" in link for link in links)


@pytest.mark.asyncio
async def test_page_fetcher_ssrf_rejection():
    fetcher = PageFetcher()
    # Unsafe local target
    result = await fetcher.fetch("http://localhost:8000/internal")
    assert result.is_success is False
    assert result.error_code == "UNSAFE_URL_REJECTED"

    # Private IP
    result_ip = await fetcher.fetch("http://192.168.1.1/admin")
    assert result_ip.is_success is False
    assert result_ip.error_code == "UNSAFE_URL_REJECTED"


@pytest.mark.asyncio
async def test_page_fetcher_playwright_fallback():
    async def mock_playwright(url: str) -> FetchedPage:
        return FetchedPage(
            url=url,
            title="Mocked Title",
            text="Mocked Page Content",
            links=["https://example.com/item1"],
            engine_used="playwright",
            is_success=True,
        )

    mock_pw_client = PlaywrightClient(mock_fetcher=mock_playwright)
    fetcher = PageFetcher(playwright_client=mock_pw_client)

    result = await fetcher.fetch("https://example.com/events")
    assert result.is_success is True
    assert result.engine_used == "playwright"
    assert result.title == "Mocked Title"
    assert "https://example.com/item1" in result.links
