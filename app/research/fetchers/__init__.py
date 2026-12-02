"""High-level page fetcher with dual-browser fallback routing and SSRF protection."""

from __future__ import annotations

import asyncio
import inspect
import logging
import socket
import ssl
import time
import urllib.parse
import urllib.request
from typing import Dict, Optional

import aiohttp

from app.config.settings import Settings, get_settings
from app.research.browser import FetchedPage
from app.research.browser.obscura_client import ObscuraClient
from app.research.browser.playwright_client import PlaywrightClient
from app.research.parsers import parse_html_page
from app.utils.urls import is_safe_url

logger = logging.getLogger("opportunity_scout.research.fetchers")


def classify_fetch_error(page: FetchedPage) -> str:
    """Map a FetchedPage outcome to OS-020B granular error/content classifications."""
    err = (page.error_code or "").upper()
    code = page.status_code or 0
    if page.is_success:
        return "HTTP_200_WITH_CONTENT" if page.has_content else "HTTP_200_EMPTY_CONTENT"
    if code == 403 or "403" in err:
        return "HTTP_403_BLOCKED"
    if code == 404 or "404" in err:
        return "HTTP_404_STALE_URL"
    if code == 429 or "429" in err:
        return "HTTP_429_RATE_LIMITED"
    if code >= 500 or "5XX" in err or "500" in err or "502" in err or "503" in err or "504" in err:
        return "HTTP_5XX"
    if "TLS" in err or "SSL" in err or "CERTIFICATE" in err:
        return "TLS_CERTIFICATE_ERROR"
    if "DNS" in err or "GAIERROR" in err or "NAME_RESOLUTION" in err or "GETADDRINFO" in err:
        return "DNS_ERROR"
    if "HTTP2" in err or "ERR_HTTP2" in err:
        return "HTTP2_PROTOCOL_ERROR"
    if "REMOTEDISCONNECTED" in err or "REMOTE_DISCONNECTED" in err or "ERR_CONNECTION_CLOSED" in err:
        return "REMOTE_DISCONNECTED"
    if "TIMEOUT" in err:
        return "NETWORK_TIMEOUT"
    if "PLAYWRIGHT_NAVIGATION" in err:
        return "PLAYWRIGHT_NAVIGATION_ERROR"
    if "PARSER" in err:
        return "PARSER_FAILURE"
    return err or "PLAYWRIGHT_NAVIGATION_ERROR"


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
        self._http_session: Optional[aiohttp.ClientSession] = None
        self._host_semaphores: Dict[str, asyncio.Semaphore] = {}
        self._blocked_hosts: Dict[str, str] = {}
        self._stale_urls: set[str] = set()

    def is_host_blocked(self, url: str) -> bool:
        host = urllib.parse.urlparse(url).netloc.lower()
        return bool(host and host in self._blocked_hosts)

    def _get_host_semaphore(self, url: str) -> asyncio.Semaphore:
        host = urllib.parse.urlparse(url).netloc.lower() or "default"
        sem = self._host_semaphores.get(host)
        if sem is None:
            limit = max(1, int(getattr(self.settings, "research_host_concurrency", 2)))
            sem = asyncio.Semaphore(limit)
            self._host_semaphores[host] = sem
        return sem

    async def _get_http_session(self) -> aiohttp.ClientSession:
        if self._http_session is None or self._http_session.closed:
            # Default SSL verification is always preserved (never ssl=False)
            self._http_session = aiohttp.ClientSession()
        return self._http_session

    async def fetch(
        self,
        url: str,
        access_method: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> FetchedPage:
        """Fetch a single URL with SSRF guard, host-level concurrency, engine fallback, and timeout isolation."""
        # 1. SSRF and scheme validation
        if not is_safe_url(url):
            logger.warning("SSRF_GUARD_REJECTED: Unsafe or disallowed URL scheme/target: %s", url)
            return FetchedPage(
                url=url,
                status_code=0,
                is_success=False,
                error_code="UNSAFE_URL_REJECTED",
            )

        # 1b. Host-level circuit breaker & stale URL guard (OS-019)
        host = urllib.parse.urlparse(url).netloc.lower()
        if host and host in self._blocked_hosts:
            logger.info("HOST_BLOCKED_SKIP: %s (%s)", url, self._blocked_hosts[host])
            return FetchedPage(
                url=url,
                status_code=403,
                is_success=False,
                error_code=self._blocked_hosts[host],
            )
        if url in self._stale_urls:
            logger.info("STALE_URL_SKIP: %s (HTTP_404_STALE_URL)", url)
            return FetchedPage(
                url=url,
                status_code=404,
                is_success=False,
                error_code="HTTP_404_STALE_URL",
            )

        timeout = float(
            timeout_seconds
            if timeout_seconds is not None and timeout_seconds > 0
            else self.settings.research_request_timeout_seconds
        )

        host_sem = self._get_host_semaphore(url)
        try:
            async with host_sem:
                return await asyncio.wait_for(
                    self._fetch_with_fallback(url, access_method=access_method, timeout_seconds=timeout),
                    timeout=timeout,
                )
        except asyncio.TimeoutError:
            logger.warning("FETCH_TIMEOUT: Request for %s timed out after %.1fs", url, timeout)
            return FetchedPage(url=url, status_code=0, is_success=False, error_code="NETWORK_TIMEOUT")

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
        host = urllib.parse.urlparse(url).netloc.lower()
        if access_method in ("PUBLIC_HTML", "OFFICIAL_API"):
            http_timeout = min(total_budget, 8.0)
            http_result = await asyncio.to_thread(self._fetch_http_lightweight, url, http_timeout)
            if self._looks_like_usable_html(http_result):
                return http_result
            if http_result.status_code == 403 or "403" in (http_result.error_code or ""):
                if host:
                    self._blocked_hosts[host] = "HTTP_403_BLOCKED"
                return http_result
            if http_result.status_code == 404 or "404" in (http_result.error_code or ""):
                self._stale_urls.add(url)
                return http_result
            if "TIMEOUT" in (http_result.error_code or "").upper():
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
                if pw_result.status_code == 403 or "403" in (pw_result.error_code or ""):
                    if host:
                        self._blocked_hosts[host] = "HTTP_403_BLOCKED"
                if pw_result.is_success:
                    return pw_result
                return pw_result if not pw_result.is_success else http_result
            return http_result

        # Step 1: Attempt Obscura if available and verified
        if self.obscura.is_available():
            result = await self.obscura.fetch_page(url)
            if result.is_success:
                return result
            logger.info("Obscura failed for %s. Attempting Playwright fallback.", url)

        # Step 2: Attempt Playwright fallback
        pw_result: Optional[FetchedPage] = None
        if self.playwright.is_available():
            remaining = max(1.0, total_budget - (time.monotonic() - start_ts))
            pw_result = await self._call_playwright(url, timeout_seconds=remaining)
            if pw_result.status_code == 403 or "403" in (pw_result.error_code or ""):
                if host:
                    self._blocked_hosts[host] = "HTTP_403_BLOCKED"
                return pw_result
            if pw_result.status_code == 404 or "404" in (pw_result.error_code or ""):
                self._stale_urls.add(url)
                return pw_result
            if pw_result.is_success:
                return pw_result
            logger.info(
                "Playwright failed for %s (%s). Attempting single HTTP/1.1 fallback.",
                url,
                pw_result.error_code or "navigation_failed",
            )

        # Step 3: Single bounded HTTP/1.1 fallback (with Connection: close)
        remaining = max(1.0, min(12.0, total_budget - (time.monotonic() - start_ts)))
        http_fallback = await asyncio.to_thread(self._fetch_http_lightweight, url, remaining)
        if http_fallback.is_success:
            return http_fallback
        if pw_result is not None and not pw_result.is_success:
            # Preserve original transport error (e.g. HTTP2_PROTOCOL_ERROR) if HTTP/1.1 fallback also failed
            if "HTTP2" in (pw_result.error_code or "").upper():
                return pw_result
        return http_fallback

    async def close(self) -> None:
        """Cleanly release underlying browser/HTTP resources."""
        if self._http_session is not None and not self._http_session.closed:
            try:
                await self._http_session.close()
            except Exception as err:
                logger.debug("Error closing aiohttp session: %s", err)
            self._http_session = None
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
            "Connection": "close",
        }
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=max(1.0, float(timeout))) as resp:
                status = resp.status
                raw_html = resp.read().decode("utf-8", errors="replace")

            try:
                title, text, links = parse_html_page(raw_html, base_url=url)
            except Exception as parse_err:
                return FetchedPage(
                    url=url,
                    status_code=status,
                    is_success=False,
                    engine_used="http_lightweight",
                    error_code=f"PARSER_FAILURE: {type(parse_err).__name__}",
                    raw_html=raw_html,
                )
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
            elif err.code == 404:
                error_code = "HTTP_404_STALE_URL"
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
            reason = err.reason
            reason_str = str(reason)
            if isinstance(reason, ssl.SSLError) or "CERTIFICATE_VERIFY_FAILED" in reason_str or "SSL" in reason_str.upper():
                code = f"TLS_CERTIFICATE_ERROR: {reason_str}"
            elif isinstance(reason, socket.gaierror) or "getaddrinfo" in reason_str.lower() or "name or service not known" in reason_str.lower():
                code = f"DNS_ERROR: {reason_str}"
            elif isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in reason_str.lower():
                code = f"NETWORK_TIMEOUT: {reason_str}"
            else:
                code = f"NETWORK_ERROR: {reason_str}"
            logger.warning("URL/Network error fetching %s: %s", url, reason)
            return FetchedPage(
                url=url,
                status_code=0,
                is_success=False,
                engine_used="http_lightweight",
                error_code=code,
            )
        except (socket.timeout, TimeoutError) as err:
            return FetchedPage(
                url=url,
                status_code=0,
                is_success=False,
                engine_used="http_lightweight",
                error_code=f"NETWORK_TIMEOUT: {err}",
            )
        except Exception as err:
            err_str = str(err)
            err_type = type(err).__name__
            if "RemoteDisconnected" in err_type or "RemoteDisconnected" in err_str:
                code = f"REMOTE_DISCONNECTED: {err}"
            elif "HTTP2" in err_str.upper():
                code = f"HTTP2_PROTOCOL_ERROR: {err}"
            elif "SSL" in err_str.upper() or "CERTIFICATE" in err_str.upper():
                code = f"TLS_CERTIFICATE_ERROR: {err}"
            else:
                code = f"HTTP_ERROR: {err_type}"
            logger.error("HTTP fetch failed for %s: %s", url, err)
            return FetchedPage(
                url=url,
                status_code=0,
                is_success=False,
                engine_used="http_lightweight",
                error_code=code,
            )
