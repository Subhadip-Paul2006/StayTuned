"""Playwright fallback headless browser client for dynamic page rendering."""

from __future__ import annotations

import logging
from typing import Any, Optional

from app.config.settings import Settings, get_settings
from app.research.browser import BrowserClientProtocol, FetchedPage
from app.research.parsers import parse_html_page
from app.utils.urls import is_safe_url

logger = logging.getLogger("opportunity_scout.research.browser.playwright")

try:
    from playwright.async_api import async_playwright
    from playwright.sync_api import sync_playwright
    _HAS_PLAYWRIGHT = True
except ImportError:
    _HAS_PLAYWRIGHT = False


def check_browser_readiness() -> tuple[bool, str]:
    """Check whether the Playwright package and Chromium browser binary are installed.
    
    Returns:
        tuple[bool, str]: (is_ready, diagnostic_message).
    """
    if not _HAS_PLAYWRIGHT:
        return False, "Playwright Python package is not installed. Run 'pip install playwright'."

    try:
        import os
        with sync_playwright() as p:
            executable_path = p.chromium.executable_path
            if not executable_path or not os.path.exists(executable_path):
                return (
                    False,
                    f"Chromium binary not found at '{executable_path}'. Run 'playwright install chromium' to install it.",
                )
            return True, f"Chromium binary verified at '{executable_path}'."
    except Exception as exc:
        err_msg = str(exc)
        if "Executable doesn't exist" in err_msg or "playwright install" in err_msg:
            return False, "Chromium browser binary is missing. Run 'playwright install chromium' to install it."
        return False, f"Playwright readiness check failed: {exc}. Run 'playwright install chromium'."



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
        """Fetch and render dynamic public webpage with guaranteed resource teardown."""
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
                browser = None
                context = None
                page = None
                try:
                    browser = await p.chromium.launch(headless=headless)
                    context = await browser.new_context(
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                        viewport={"width": 1280, "height": 800},
                    )
                    page = await context.new_page()

                    response = await page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
                    status = response.status if response else 200
                    try:
                        await page.wait_for_load_state("networkidle", timeout=min(5000, timeout_ms))
                    except Exception:
                        pass

                    title = await page.title()
                    content = await page.content()

                    # Clean parsing stripping script/style tags
                    parsed_title, parsed_text, parsed_links = parse_html_page(content, base_url=url)
                    valid_links = [l for l in parsed_links if is_safe_url(l)]

                    is_ok = status < 400
                    err_code = None
                    if not is_ok:
                        if status == 403:
                            err_code = "HTTP_403_FORBIDDEN"
                        elif status == 429:
                            err_code = "HTTP_429_TOO_MANY_REQUESTS"
                        else:
                            err_code = f"HTTP_{status}"

                    return FetchedPage(
                        url=url,
                        status_code=status,
                        title=title or parsed_title,
                        text=parsed_text,
                        links=list(set(valid_links)),
                        engine_used="playwright",
                        error_code=err_code,
                        is_success=is_ok,
                        raw_html=content,
                    )
                finally:
                    if page:
                        try:
                            await page.close()
                        except Exception:
                            pass
                    if context:
                        try:
                            await context.close()
                        except Exception:
                            pass
                    if browser:
                        try:
                            await browser.close()
                        except Exception:
                            pass

        except Exception as err:
            err_str = str(err)
            if "Executable doesn't exist" in err_str or "playwright install" in err_str:
                logger.error("Playwright browser binary missing: %s. Action: Run 'playwright install chromium'", err)
                return FetchedPage(
                    url=url,
                    is_success=False,
                    engine_used="playwright",
                    error_code="PLAYWRIGHT_BROWSER_NOT_INSTALLED",
                )
            logger.error("Playwright failed to fetch %s: %s", url, err)
            return FetchedPage(
                url=url,
                is_success=False,
                engine_used="playwright",
                error_code=f"FETCH_ERROR: {type(err).__name__}",
            )
