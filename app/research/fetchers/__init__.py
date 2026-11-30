"""High-level page fetcher with dual-browser fallback routing and SSRF protection."""

from __future__ import annotations

import asyncio
import logging
import urllib.request
from typing import Optional

from app.config.settings import Settings, get_settings
from app.research.browser import FetchedPage
from app.research.browser.obscura_client import ObscuraClient
from app.research.browser.playwright_client import PlaywrightClient
from app.research.parsers import parse_html_page
from app.utils.urls import is_safe_url

logger = logging.getLogger("opportunity_scout.research.fetchers")


class PageFetcher:
    """Coordinates SSRF-safe page fetching across Obscura and Playwright fallback engines."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        obscura_client: Optional[ObscuraClient] = None,
        playwright_client: Optional[PlaywrightClient] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.obscura = obscura_client or ObscuraClient(self.settings)
        self.playwright = playwright_client or PlaywrightClient(self.settings)

    async def fetch(self, url: str) -> FetchedPage:
        """Fetch a single URL with SSRF guard, engine fallback, and timeout isolation."""
        # 1. SSRF and scheme validation
        if not is_safe_url(url):
            logger.warning("SSRF_GUARD_REJECTED: Unsafe or disallowed URL scheme/target: %s", url)
            return FetchedPage(
                url=url,
                is_success=False,
                error_code="UNSAFE_URL_REJECTED",
            )

        timeout = float(self.settings.research_request_timeout_seconds)

        try:
            return await asyncio.wait_for(self._fetch_with_fallback(url), timeout=timeout)
        except asyncio.TimeoutError:
            logger.warning("FETCH_TIMEOUT: Request for %s timed out after %.1fs", url, timeout)
            return FetchedPage(url=url, is_success=False, error_code="FETCH_TIMEOUT")

    async def _fetch_with_fallback(self, url: str) -> FetchedPage:
        # Step 1: Attempt Obscura if available and verified
        if self.obscura.is_available():
            result = await self.obscura.fetch_page(url)
            if result.is_success:
                return result
            logger.info("Obscura failed for %s. Attempting Playwright fallback.", url)

        # Step 2: Attempt Playwright fallback
        if self.playwright.is_available():
            result = await self.playwright.fetch_page(url)
            if result.is_success or result.error_code != "PLAYWRIGHT_UNAVAILABLE":
                return result

        # Step 3: Lightweight in-memory HTTP fallback for simple HTML pages
        return await asyncio.to_thread(self._fetch_http_lightweight, url)

    def _fetch_http_lightweight(self, url: str) -> FetchedPage:
        """Lightweight HTTP fetch for environments without headless browser binaries."""
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "OpportunityScoutBot/1.0 (+https://github.com/epicsagas/opportunity-scout)"},
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                status = resp.status
                raw_html = resp.read().decode("utf-8", errors="replace")

            title, text, links = parse_html_page(raw_html, base_url=url)
            return FetchedPage(
                url=url,
                status_code=status,
                title=title,
                text=text,
                links=links,
                engine_used="http_lightweight",
                is_success=True,
            )
        except Exception as err:
            logger.error("HTTP fetch failed for %s: %s", url, err)
            return FetchedPage(
                url=url,
                is_success=False,
                engine_used="http_lightweight",
                error_code=f"HTTP_ERROR: {type(err).__name__}",
            )
