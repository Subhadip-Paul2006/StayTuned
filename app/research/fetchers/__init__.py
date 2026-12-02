"""High-level page fetcher with dual-browser fallback routing and SSRF protection."""

from __future__ import annotations

import asyncio
import inspect
import logging
import time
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

    async def fetch(
        self,
        url: str,
        access_method: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> FetchedPage:
        """Fetch a single URL with SSRF guard, engine fallback, and timeout isolation."""
        # 1. SSRF and scheme validation
        if not is_safe_url(url):
            logger.warning("SSRF_GUARD_REJECTED: Unsafe or disallowed URL scheme/target: %s", url)
            return FetchedPage(
                url=url,
                is_success=False,
                error_code="UNSAFE_URL_REJECTED",
            )

        timeout = float(
            timeout_seconds
            if timeout_seconds is not None and timeout_seconds > 0
            else self.settings.research_request_timeout_seconds
        )

        try:
            return await asyncio.wait_for(
                self._fetch_with_fallback(url, access_method=access_method, timeout_seconds=timeout),
                timeout=timeout,
            )
        except asyncio.TimeoutError:
            logger.warning("FETCH_TIMEOUT: Request for %s timed out after %.1fs", url, timeout)
            return FetchedPage(url=url, is_success=False, error_code="FETCH_TIMEOUT")

    async def _call_playwright(self, url: str, timeout_seconds: Optional[float] = None) -> FetchedPage:
        try:
            sig = inspect.signature(self.playwright.fetch_page)
            if "timeout_seconds" in sig.parameters:
                return await self.playwright.fetch_page(url, timeout_seconds=timeout_seconds)
        except (ValueError, TypeError):
            pass
        return await self.playwright.fetch_page(url)

    @staticmethod
    def _looks_like_usable_html(page: FetchedPage) -> bool:
        if not page.is_success or not page.has_content:
            return False
        raw_lower = (page.raw_html or "").lower()
        if "__next_data__" in raw_lower or "application/ld+json" in raw_lower:
            return True
        return len((page.text or "").strip()) >= 200

    async def _fetch_with_fallback(
        self,
        url: str,
        access_method: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> FetchedPage:
        start_ts = time.monotonic()
        total_budget = float(timeout_seconds or self.settings.research_request_timeout_seconds)

        # Fast path for static HTML / public API sources: try lightweight HTTP before launching Chromium
        if access_method in ("PUBLIC_HTML", "OFFICIAL_API"):
            http_timeout = min(total_budget, 8.0)
            http_result = await asyncio.to_thread(self._fetch_http_lightweight, url, http_timeout)
            if self._looks_like_usable_html(http_result):
                return http_result
            remaining = total_budget - (time.monotonic() - start_ts)
            if remaining > 2.0 and self.playwright.is_available():
                logger.info(
                    "HTTP fetch insufficient for %s (%s). Falling back to Playwright (%.1fs left).",
                    url,
                    http_result.error_code or "empty_or_spa",
                    remaining,
                )
                pw_result = await self._call_playwright(url, timeout_seconds=remaining)
                if pw_result.is_success:
                    return pw_result
                return pw_result if pw_result.status_code else http_result
            return http_result

        # Step 1: Attempt Obscura if available and verified
        if self.obscura.is_available():
            result = await self.obscura.fetch_page(url)
            if result.is_success:
                return result
            logger.info("Obscura failed for %s. Attempting Playwright fallback.", url)

        # Step 2: Attempt Playwright fallback
        if self.playwright.is_available():
            remaining = max(1.0, total_budget - (time.monotonic() - start_ts))
            result = await self._call_playwright(url, timeout_seconds=remaining)
            if result.is_success:
                return result
            logger.info("Playwright failed for %s. Attempting lightweight HTTP fallback.", url)

        # Step 3: Lightweight in-memory HTTP fallback for simple HTML pages
        remaining = max(1.0, min(12.0, total_budget - (time.monotonic() - start_ts)))
        return await asyncio.to_thread(self._fetch_http_lightweight, url, remaining)

    async def close(self) -> None:
        """Cleanly release underlying browser/HTTP resources."""
        if hasattr(self.playwright, "close"):
            try:
                await self.playwright.close()
            except Exception as err:
                logger.debug("Error closing PlaywrightClient: %s", err)

    def _fetch_http_lightweight(self, url: str, timeout: float = 12.0) -> FetchedPage:
        """Lightweight HTTP fetch with modern browser headers and granular error classification."""
        import urllib.error
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=max(1.0, float(timeout))) as resp:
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
                raw_html=raw_html,
            )
        except urllib.error.HTTPError as err:
            logger.warning("HTTP %d error fetching %s: %s", err.code, url, err.reason)
            error_code = f"HTTP_{err.code}"
            if err.code == 403:
                error_code = "HTTP_403_FORBIDDEN"
            elif err.code == 429:
                error_code = "HTTP_429_TOO_MANY_REQUESTS"
            elif err.code >= 500:
                error_code = f"HTTP_{err.code}_SERVER_ERROR"
            return FetchedPage(
                url=url,
                status_code=err.code,
                is_success=False,
                engine_used="http_lightweight",
                error_code=error_code,
            )
        except urllib.error.URLError as err:
            logger.warning("URL/Network error fetching %s: %s", url, err.reason)
            return FetchedPage(
                url=url,
                is_success=False,
                engine_used="http_lightweight",
                error_code=f"NETWORK_ERROR: {err.reason}",
            )
        except Exception as err:
            logger.error("HTTP fetch failed for %s: %s", url, err)
            return FetchedPage(
                url=url,
                is_success=False,
                engine_used="http_lightweight",
                error_code=f"HTTP_ERROR: {type(err).__name__}",
            )
