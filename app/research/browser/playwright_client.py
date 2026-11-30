"""Playwright fallback headless browser client for dynamic page rendering."""

from __future__ import annotations

import logging
from typing import Any, Optional

from app.config.settings import Settings, get_settings
from app.research.browser import BrowserClientProtocol, FetchedPage
from app.utils.text import strip_html_tags

logger = logging.getLogger("opportunity_scout.research.browser.playwright")

try:
    from playwright.async_api import async_playwright
    _HAS_PLAYWRIGHT = True
except ImportError:
    _HAS_PLAYWRIGHT = False


class PlaywrightClient(BrowserClientProtocol):
    """Playwright headless browser client with graceful fallback and mock injection."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        mock_fetcher: Optional[Any] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._mock_fetcher = mock_fetcher

    def is_available(self) -> bool:
        """Return True if Playwright library is installed and fallback is enabled."""
        if self._mock_fetcher is not None:
            return True
        return _HAS_PLAYWRIGHT and self.settings.playwright_fallback_enabled

    async def fetch_page(self, url: str) -> FetchedPage:
        """Fetch and render dynamic public webpage."""
        if self._mock_fetcher is not None:
            return await self._mock_fetcher(url)

        if not self.is_available():
            logger.warning("Playwright is not available or disabled in settings.")
            return FetchedPage(
                url=url,
                is_success=False,
                engine_used="playwright",
                error_code="PLAYWRIGHT_UNAVAILABLE",
            )

        timeout_ms = self.settings.playwright_timeout_ms
        headless = self.settings.playwright_headless

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=headless)
                context = await browser.new_context()
                page = await context.new_page()

                response = await page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
                status = response.status if response else 200

                title = await page.title()
                content = await page.content()
                clean_text = strip_html_tags(content)

                # Extract links
                hrefs = await page.eval_on_selector_all(
                    "a[href]", "elements => elements.map(el => el.href)"
                )
                valid_links = [h for h in hrefs if isinstance(h, str) and h.startswith("http")]

                await browser.close()

                return FetchedPage(
                    url=url,
                    status_code=status,
                    title=title,
                    text=clean_text,
                    links=list(set(valid_links)),
                    engine_used="playwright",
                    is_success=True,
                )

        except Exception as err:
            logger.error("Playwright failed to fetch %s: %s", url, err)
            return FetchedPage(
                url=url,
                is_success=False,
                engine_used="playwright",
                error_code=f"FETCH_ERROR: {type(err).__name__}",
            )
