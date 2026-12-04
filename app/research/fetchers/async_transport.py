"""Pinned async HTTP with cancellable, bounded DNS subprocess ownership.

OS getaddrinfo is not cancellable on every supported platform. Isolating just
that call in an owned process permits kill/wait, unlike executor cancellation.
"""
from __future__ import annotations

import asyncio
from urllib.parse import urljoin

import aiohttp

from app.research.browser import FetchedPage
from app.research.parsers import parse_html_page
from app.runtime.metrics import record, timed


from app.utils.async_dns import OwnedResolver


class AsyncPinnedHTTP:
    def __init__(self, registry, resolver=None, pace=None):
        self.registry = registry
        self.resolver = resolver or OwnedResolver()
        self.pace = pace
        self.session = None
        self.active: set[asyncio.Task] = set()
        self._slots = asyncio.Semaphore(8)
        self.closed = False
        self.cleanup_timeout = 3.0
        self._cleanup_tasks = set()

    async def _session(self):
        if self.closed:
            raise OSError("HTTP transport closed")
        if self.session is None or self.session.closed:
            if self.resolver.closed:
                self.resolver = OwnedResolver()
            connector = aiohttp.TCPConnector(resolver=self.resolver, use_dns_cache=False,
                                             limit=8, force_close=True)
            # trust_env=False prevents proxy-side re-resolution. aiohttp retains
            # the URL hostname for Host, SNI and certificate verification.
            self.session = aiohttp.ClientSession(connector=connector, trust_env=False, cookie_jar=aiohttp.DummyCookieJar())
        return self.session

    @timed("http")
    async def fetch(self, url: str, timeout: float) -> FetchedPage:
        if self.closed:
            return FetchedPage(url=url,is_success=False,error_code="TRANSPORT_CLOSED")
        original = url
        task = asyncio.current_task()
        self.active.add(task)
        record("http.active", len(self.active))
        try:
            async with asyncio.timeout(timeout):
                async with self._slots:
                    session = await self._session()
                    for _ in range(6):
                        if not self.registry.is_url_allowed_for_auto_fetch(url):
                            return FetchedPage(url=original, is_success=False, error_code="SOURCE_POLICY_REJECTED")
                        if self.pace is not None:
                            await self.pace(url)
                        # Redirects are manual so each hop repeats policy and DNS.
                        async with session.get(url, allow_redirects=False, headers={
                            "User-Agent": "Mozilla/5.0 StayTuned public research", "Connection": "close"
                        }) as response:
                            if response.status in (301, 302, 303, 307, 308):
                                location = response.headers.get("Location")
                                if not location:
                                    raise OSError("Redirect without destination")
                                url = urljoin(url, location)
                                continue
                            if response.status >= 400:
                                return FetchedPage(url=original, status_code=response.status, is_success=False,
                                                   engine_used="http_lightweight", error_code=f"HTTP_{response.status}")
                            data = bytearray()
                            async for chunk in response.content.iter_chunked(65536):
                                data.extend(chunk)
                                if len(data) > 4 * 1024 * 1024:
                                    raise OSError("Response body limit exceeded")
                            html = data.decode("utf-8", errors="replace")
                            title, text, links = parse_html_page(html, base_url=url)
                            return FetchedPage(url=original, status_code=response.status, title=title,
                                               text=text, links=links, raw_html=html,
                                               engine_used="http_lightweight", is_success=True)
                    raise OSError("Redirect limit exceeded")
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            return FetchedPage(url=original, is_success=False, error_code="NETWORK_TIMEOUT")
        except aiohttp.ClientSSLError:
            return FetchedPage(url=original, is_success=False, error_code="TLS_CERTIFICATE_ERROR")
        except (OSError, aiohttp.ClientError, ValueError):
            return FetchedPage(url=original, is_success=False, error_code="NETWORK_ERROR")
        finally:
            self.active.discard(task)
            record("http.active", len(self.active))

    async def close(self):
        self.closed = True
        tasks = [t for t in self.active if t is not asyncio.current_task()]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks, timeout=self.cleanup_timeout)
        if not self._cleanup_tasks:
            async def session_close():
                if self.session is not None:
                    await self.session.close()
                    self.session = None
            self._cleanup_tasks = {asyncio.create_task(session_close()),
                                   asyncio.create_task(self.resolver.close())}
        done, pending = await asyncio.wait(self._cleanup_tasks,timeout=self.cleanup_timeout)
        failed = any([t.cancelled() or t.exception() is not None for t in done])
        self._cleanup_tasks = pending
        if failed or pending or any(not t.done() for t in tasks):
            raise RuntimeError("HTTP cleanup incomplete; owned resources retained")
