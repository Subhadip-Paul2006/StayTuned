"""Playwright fallback headless browser client for dynamic page rendering."""

from __future__ import annotations
from app.runtime.metrics import timed

import asyncio
import inspect
import ipaddress
import logging
from typing import Any, Optional
from unittest.mock import AsyncMock

from app.config.settings import Settings, get_settings
from app.research.browser import BrowserClientProtocol, FetchedPage
from app.research.parsers import parse_html_page
from app.sources.registry import SourceRegistry
from app.utils.urls import is_safe_url_reference as is_safe_url, is_public_address

logger = logging.getLogger("opportunity_scout.research.browser.playwright")


def has_enforced_browser_isolation() -> bool:
    """No installed backend currently establishes an all-protocol boundary."""
    return False


def _is_public_ip_url(url: str) -> bool:
    """Only browser URLs whose actual destination is an explicit public IP."""
    from urllib.parse import urlsplit

    try:
        parsed = urlsplit(url)
        address = ipaddress.ip_address(parsed.hostname or "")
        return parsed.scheme.lower() in {"http", "https"} and is_public_address(str(address))
    except ValueError:
        return False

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
        self.source_registry = SourceRegistry()
        self._mock_fetcher = mock_fetcher
        self._pw: Any = None
        self._pw_cm: Any = None
        self._browser: Any = None
        self._browser_lock: Optional[asyncio.Lock] = None
        self._retained_contexts: set = set()
        self._pending_contexts = 0
        self._cleanup_failed = False
        self.cleanup_timeout_seconds = 2.0

    def _get_lock(self) -> asyncio.Lock:
        if self._browser_lock is None:
            self._browser_lock = asyncio.Lock()
        return self._browser_lock

    async def _get_browser(self) -> Any:
        """Lazily launch and share a single Chromium browser instance across fetches."""
        async with self._get_lock():
            if self._cleanup_failed:
                raise RuntimeError("Browser cleanup incomplete; refusing new work")
            if self._browser is not None:
                try:
                    if self._browser.is_connected():
                        return self._browser
                except Exception:
                    pass
                await self._close_locked()

            pw_cm = async_playwright()
            start_fn = getattr(pw_cm, "start", None)
            if start_fn is not None and (
                inspect.iscoroutinefunction(start_fn) or isinstance(start_fn, AsyncMock)
            ):
                self._pw = await start_fn()
            else:
                self._pw_cm = pw_cm
                self._pw = await pw_cm.__aenter__()
            self._browser = await self._pw.chromium.launch(headless=self.settings.playwright_headless)
            return self._browser

    async def _close_locked(self) -> None:
        failures = False
        for context in list(self._retained_contexts):
            try:
                await asyncio.wait_for(context.close(), self.cleanup_timeout_seconds)
                self._retained_contexts.discard(context)
            except Exception:
                failures = True
        if self._browser is not None:
            try:
                await asyncio.wait_for(self._browser.close(), self.cleanup_timeout_seconds)
                self._browser = None
            except Exception:
                failures = True
        if self._pw_cm is not None:
            try:
                await asyncio.wait_for(self._pw_cm.__aexit__(None,None,None), self.cleanup_timeout_seconds)
                self._pw_cm = self._pw = None
            except Exception:
                failures = True
        elif self._pw is not None:
            try:
                await asyncio.wait_for(self._pw.stop(), self.cleanup_timeout_seconds)
                self._pw = None
            except Exception:
                failures = True
        self._cleanup_failed = failures
        if failures:
            raise RuntimeError("Browser cleanup incomplete; resources retained for retry")

    async def close(self) -> None:
        """Bound API cleanup; retain failed resource references, never claim OS kill."""
        try:
            async with asyncio.timeout(6):
                async with self._get_lock():
                    await self._close_locked()
        except BaseException:
            self._cleanup_failed = True
            raise

    async def _new_context(self, browser, **kwargs):
        if self._cleanup_failed or len(self._retained_contexts)+self._pending_contexts >= 8:
            raise RuntimeError("Browser context capacity or cleanup guard")
        self._pending_contexts += 1
        try:
            context = await browser.new_context(**kwargs)
            self._retained_contexts.add(context)
            return context
        finally:
            self._pending_contexts -= 1

    def is_available(self) -> bool:
        """Return True if Playwright library is installed and fallback is enabled."""
        if self._mock_fetcher is not None:
            return True
        return _HAS_PLAYWRIGHT and self.settings.playwright_fallback_enabled

    @timed("browser")
    async def fetch_page(
        self,
        url: str,
        timeout_seconds: Optional[float] = None,
    ) -> FetchedPage:
        """Fetch and render dynamic public webpage with shared browser and guaranteed context teardown."""
        if self._mock_fetcher is not None:
            return await self._mock_fetcher(url)

        # Chromium resolves hostnames inside its own network stack. Until that
        # resolver can be pinned to the validated address, only public IP
        # literals are safe to navigate; hostname requests fail closed instead
        # of relying on a preflight DNS check with a time-of-check/time-of-use gap.
        if not _is_public_ip_url(url):
            return FetchedPage(
                url=url,
                is_success=False,
                engine_used="playwright",
                error_code="PLAYWRIGHT_DNS_PINNING_UNAVAILABLE",
            )

        # A numeric main-document URL does not constrain browser-originated
        # WebRTC/UDP/QUIC or other native connections. No enforceable all-protocol
        # boundary is currently provisioned, so literal addresses also fail shut.
        if not has_enforced_browser_isolation():
            return FetchedPage(url=url, is_success=False, engine_used="playwright",
                               error_code="PLAYWRIGHT_ISOLATION_UNAVAILABLE")

        if not self.is_available():
            logger.warning("Playwright is not available or disabled in settings.")
            return FetchedPage(
                url=url,
                is_success=False,
                engine_used="playwright",
                error_code="PLAYWRIGHT_UNAVAILABLE",
            )

        timeout_ms = int(self.settings.playwright_timeout_ms)
        if timeout_seconds is not None and timeout_seconds > 0:
            timeout_ms = min(timeout_ms, max(2000, int(timeout_seconds * 1000)))

        context = None
        page = None
        try:
            browser = await self._get_browser()
            context = await self._new_context(browser,
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                viewport={"width": 1280, "height": 800},
            )
            async def validate_outbound(route: Any) -> None:
                if (
                    _is_public_ip_url(route.request.url)
                    and self.source_registry.is_url_allowed_for_auto_fetch(route.request.url)
                ):
                    await route.continue_()
                else:
                    await route.abort("blockedbyclient")

            # Route every request, including redirects and scripts/frames/subresources.
            await context.route("**/*", validate_outbound)
            page = await context.new_page()

            response = await page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
            if response is None:
                logger.warning("Playwright navigation returned no response for %s", url)
                return FetchedPage(
                    url=url,
                    status_code=0,
                    is_success=False,
                    engine_used="playwright",
                    error_code="PLAYWRIGHT_NAVIGATION_ERROR",
                )
            status = response.status
            try:
                await page.wait_for_load_state("networkidle", timeout=min(2500, timeout_ms))
            except asyncio.CancelledError:
                raise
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

        except asyncio.CancelledError:
            raise
        except Exception as err:
            err_str = str(err)
            if "Executable doesn't exist" in err_str or "playwright install" in err_str:
                logger.error("Playwright browser binary missing: %s. Action: Run 'playwright install chromium'", err)
                return FetchedPage(
                    url=url,
                    status_code=0,
                    is_success=False,
                    engine_used="playwright",
                    error_code="PLAYWRIGHT_BROWSER_NOT_INSTALLED",
                )
            if "ERR_HTTP2" in err_str.upper() or "HTTP2_PROTOCOL_ERROR" in err_str.upper():
                logger.warning("Playwright HTTP/2 protocol error fetching %s: %s", url, err)
                return FetchedPage(
                    url=url,
                    status_code=0,
                    is_success=False,
                    engine_used="playwright",
                    error_code="HTTP2_PROTOCOL_ERROR",
                )
            if "ERR_CONNECTION_CLOSED" in err_str.upper() or "REMOTEDISCONNECTED" in err_str.upper():
                logger.warning("Playwright remote disconnected fetching %s: %s", url, err)
                return FetchedPage(
                    url=url,
                    status_code=0,
                    is_success=False,
                    engine_used="playwright",
                    error_code="REMOTE_DISCONNECTED",
                )
            if "Timeout" in type(err).__name__ or "timeout" in err_str.lower():
                logger.warning("Playwright timed out fetching %s: %s", url, err)
                return FetchedPage(
                    url=url,
                    status_code=0,
                    is_success=False,
                    engine_used="playwright",
                    error_code="NETWORK_TIMEOUT",
                )
            logger.error("Playwright failed to fetch %s: %s", url, err)
            return FetchedPage(
                url=url,
                status_code=0,
                is_success=False,
                engine_used="playwright",
                error_code=f"PLAYWRIGHT_NAVIGATION_ERROR: {type(err).__name__}",
            )
        finally:
            if page is not None:
                try:
                    await asyncio.wait_for(page.close(), self.cleanup_timeout_seconds)
                except Exception:
                    pass
            if context is not None:
                try:
                    await asyncio.wait_for(context.close(), self.cleanup_timeout_seconds)
                    self._retained_contexts.discard(context)
                except Exception:
                    self._cleanup_failed = True
