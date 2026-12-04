"""Controlled transport/ownership tests, no actual internal/public endpoints."""
import asyncio
import socket
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.research.fetchers.async_transport import AsyncPinnedHTTP, OwnedResolver
PROCESS_RESOLVE = OwnedResolver._resolve_process

from app.sources.registry import SourceRegistry
from app.runtime.in_memory_task_manager import InMemoryTaskManager


@pytest.mark.asyncio
async def test_resolver_rejects_mixed_and_changed_dns(monkeypatch):
    resolver = OwnedResolver()
    answers = AsyncMock(side_effect=[[(2, "93.184.216.34")], [(2, "127.0.0.1")]])
    monkeypatch.setattr(resolver, "_resolve_process", answers)
    result = await resolver.resolve("fixture.example", 443)
    assert result[0]["host"] == "93.184.216.34"
    with pytest.raises(OSError):
        await resolver.resolve("fixture.example", 443)
    monkeypatch.setattr(resolver, "_resolve_process", AsyncMock(return_value=[(2, "93.184.216.34"), (2, "10.0.0.1")]))
    with pytest.raises(OSError):
        await resolver.resolve("fixture.example", 443)
    await resolver.close()


@pytest.mark.asyncio
async def test_slow_dns_bounded_and_cancellable(monkeypatch):
    resolver = OwnedResolver(timeout=0.03)
    exited = asyncio.Event()
    async def stalled(*args):
        try:
            await asyncio.Event().wait()
        finally:
            exited.set()
    monkeypatch.setattr(resolver, "_resolve_process", stalled)
    with pytest.raises(TimeoutError):
        await resolver.resolve("fixture.example", 443)
    assert exited.is_set()
    assert not resolver.processes


@pytest.mark.asyncio
async def test_resolver_child_is_killed_and_waited_on_cancel(monkeypatch):
    resolver = OwnedResolver()
    child = MagicMock(returncode=None)
    child.communicate = AsyncMock(side_effect=asyncio.CancelledError)
    child.wait = AsyncMock(return_value=0)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", AsyncMock(return_value=child))
    with pytest.raises(asyncio.CancelledError):
        await PROCESS_RESOLVE(resolver, "fixture.example", 443, socket.AF_UNSPEC)
    child.kill.assert_called_once()
    child.wait.assert_awaited_once()
    assert not resolver.processes


class Response:
    def __init__(self, status=200, headers=None, stall=False):
        self.status = status
        self.headers = headers or {}
        self.closed = False
        self.content = self
        self.stall = stall
    async def __aenter__(self):
        return self
    async def __aexit__(self, *args):
        self.closed = True
    async def iter_chunked(self, size):
        if self.stall:
            await asyncio.Event().wait()
        yield b"<html><title>Fixture</title><body>Useful public event content</body></html>"


@pytest.mark.asyncio
async def test_redirect_policy_prevents_second_connection(monkeypatch):
    transport = AsyncPinnedHTTP(SourceRegistry())
    response = Response(302, {"Location": "https://linkedin.com/jobs/"})
    session = MagicMock()
    session.get.return_value = response
    monkeypatch.setattr(transport, "_session", AsyncMock(return_value=session))
    result = await transport.fetch("https://fixture.example/event", 1)
    assert result.error_code == "SOURCE_POLICY_REJECTED"
    session.get.assert_called_once()
    assert response.closed and not transport.active
    await transport.close()


@pytest.mark.asyncio
async def test_stalled_http_cancellation_closes_owned_response(monkeypatch):
    transport = AsyncPinnedHTTP(SourceRegistry())
    response = Response(stall=True)
    session = MagicMock()
    session.get.return_value = response
    monkeypatch.setattr(transport, "_session", AsyncMock(return_value=session))
    task = asyncio.create_task(transport.fetch("https://fixture.example/event", 10))
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert response.closed and not transport.active
    await transport.close()


@pytest.mark.asyncio
async def test_queue_wait_consumes_overall_deadline():
    manager = InMemoryTaskManager(1, 1, max_queue_wait_seconds=1, max_job_seconds=.07)
    async def run():
        await asyncio.sleep(.05)
    first = await manager.spawn_task("first", run)
    second = await manager.spawn_task("second", run)
    await first
    with pytest.raises(TimeoutError):
        await second
    await manager.cancel_all()
    assert manager.active_task_count == manager.running_count == 0


@pytest.mark.asyncio
async def test_aiohttp_connects_numeric_answer_with_origin_tls_identity(monkeypatch):
    import aiohttp
    import aiohappyeyeballs
    import ssl
    resolver = OwnedResolver()
    monkeypatch.setattr(resolver, "_resolve_process", AsyncMock(return_value=[(2, "93.184.216.34")]))
    observed = {}
    async def boundary(*, addr_infos, **kwargs):
        observed["addresses"] = [r[4][0] for r in addr_infos]
        raise OSError("controlled connection stop")
    monkeypatch.setattr(aiohappyeyeballs, "start_connection", boundary)
    connector = aiohttp.TCPConnector(resolver=resolver, use_dns_cache=False)
    async with aiohttp.ClientSession(connector=connector, trust_env=False) as session:
        request = aiohttp.ClientRequest("GET", __import__("yarl").URL("https://fixture.example/event"))
        context = connector._get_ssl_context(request)
        assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
        with pytest.raises(aiohttp.ClientError):
            await session.get("https://fixture.example/event")
    assert observed["addresses"] == ["93.184.216.34"]
    resolver._resolve_process.assert_awaited_once()
    assert request.url.raw_host == "fixture.example"
    await resolver.close()


@pytest.mark.asyncio
async def test_runtime_failed_maintenance_does_not_interrupt_real_cleanup():
    from app.main import ApplicationRuntime
    from app.config.settings import Settings
    runtime = ApplicationRuntime(Settings(telegram_bot_token=None))
    runtime.research_service.close = AsyncMock()
    await runtime.start()
    runtime._maintenance_task.cancel()
    await asyncio.gather(runtime._maintenance_task, return_exceptions=True)
    async def broken():
        raise RuntimeError("synthetic maintenance failure")
    runtime._maintenance_task = asyncio.create_task(broken())
    await asyncio.sleep(0)
    await runtime.stop()
    runtime.research_service.close.assert_awaited_once()
    assert runtime._maintenance_task is None and runtime.task_manager.active_task_count == 0


@pytest.mark.asyncio
async def test_native_sdk_aclose_and_owned_api_resolvers_are_closed():
    from types import SimpleNamespace
    from app.ai.providers.google_gemma import GoogleGemmaProvider
    from app.ai.providers.groq import GroqProvider
    from app.research.search.tavily import TavilySearchProvider
    sdk = SimpleNamespace(aio=SimpleNamespace(aclose=AsyncMock()), close=MagicMock())
    gemini = GoogleGemmaProvider(client=sdk)
    await gemini.close()
    sdk.aio.aclose.assert_awaited_once()
    sdk.close.assert_called_once()
    for provider in (GroqProvider(), TavilySearchProvider()):
        session = await provider._get_session()
        resolver = provider._dns_resolver
        assert session.connector._resolver is resolver
        assert not session.trust_env
        await provider.close()
        assert session.closed and resolver.closed and not resolver.processes


@pytest.mark.asyncio
async def test_resolver_shutdown_cancels_pending_and_active_operations(monkeypatch):
    resolver = OwnedResolver(limit=1, timeout=5)
    started = asyncio.Event()
    async def stalled(*args):
        started.set()
        await asyncio.Event().wait()
    monkeypatch.setattr(resolver, "_resolve_process", stalled)
    jobs = [asyncio.create_task(resolver.resolve("fixture.example", 443)) for _ in range(4)]
    await started.wait()
    await resolver.close()
    assert all(task.cancelled() for task in jobs)
    assert not resolver.operations and not resolver.processes


@pytest.mark.parametrize("address", ["224.0.0.1", "ff02::1", "240.0.0.1"])
def test_public_address_validation_rejects_multicast_and_reserved(address):
    from app.utils.urls import is_public_address, is_safe_url_reference
    assert not is_public_address(address)
    authority = f"[{address}]" if ":" in address else address
    assert not is_safe_url_reference(f"https://{authority}/event")


@pytest.mark.parametrize("host", ["127.1", "2130706433", "0x7f000001", "0177.0.0.1"])
def test_legacy_numeric_hosts_cannot_bypass_the_resolver(host):
    from app.utils.urls import is_safe_url_reference
    assert not is_safe_url_reference(f"http://{host}/event")


def test_disabled_browser_is_distinct_from_dns_failure():
    from app.research.fetchers import classify_fetch_error
    from app.research.browser import FetchedPage
    page = FetchedPage(url="https://fixtures.example/", is_success=False,
                       error_code="PLAYWRIGHT_DNS_PINNING_UNAVAILABLE")
    assert classify_fetch_error(page) == "BROWSER_TRANSPORT_BLOCKED"
    page.error_code = "DNS_ERROR"
    assert classify_fetch_error(page) == "DNS_ERROR"
