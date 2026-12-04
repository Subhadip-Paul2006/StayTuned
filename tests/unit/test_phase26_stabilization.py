"""Shutdown boundaries reproduced in Phase26; controlled owners only."""
import asyncio
from unittest.mock import AsyncMock

import pytest

from app.research.reuse import PublicDiscoveryReuse, ReuseCapacityError
from app.runtime.in_memory_task_manager import InMemoryTaskManager, TaskManagerError
from app.research.browser.playwright_client import PlaywrightClient


@pytest.mark.asyncio
async def test_successful_reuse_shutdown_is_terminal():
    reuse = PublicDiscoveryReuse()
    factory = AsyncMock(return_value=({'items': []}, 10))
    await reuse.close()
    with pytest.raises(ReuseCapacityError, match='closing'):
        await reuse.get('new', factory)
    factory.assert_not_awaited()
    await reuse.close()
    assert reuse.closing and not reuse.flights


@pytest.mark.asyncio
async def test_admission_stops_before_cleanup_and_retains_uncooperative_owner():
    manager = InMemoryTaskManager(1)
    entered, release = asyncio.Event(), asyncio.Event()
    async def work():
        entered.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            await release.wait()
    task = await manager.spawn_task('owner', work)
    await entered.wait()
    manager.stop_admission()
    await manager.cancel_all(.01)
    with pytest.raises(TaskManagerError, match='shutting down'):
        await manager.spawn_task('late', work)
    assert manager.active_task_count == 1
    release.set()
    await task
    await asyncio.sleep(0)
    assert manager.active_task_count == 0


@pytest.mark.asyncio
@pytest.mark.parametrize('url', ['https://93.184.216.34/event', 'https://events.example/event'])
async def test_all_native_browser_navigation_requires_enforced_isolation(monkeypatch, url):
    client = PlaywrightClient()
    launch = AsyncMock()
    monkeypatch.setattr(client, '_get_browser', launch)
    page = await client.fetch_page(url)
    assert not page.is_success
    assert page.error_code in {'PLAYWRIGHT_ISOLATION_UNAVAILABLE', 'PLAYWRIGHT_DNS_PINNING_UNAVAILABLE'}
    launch.assert_not_awaited()


@pytest.mark.asyncio
async def test_rate_registry_bound_preserves_existing_users_and_expires(monkeypatch):
    from app.runtime.rate_limiter import RateLimiter
    clock = [100.]
    monkeypatch.setattr('app.runtime.rate_limiter.time.monotonic', lambda:clock[0])
    limiter = RateLimiter(2, max_users=2)
    assert await limiter.is_allowed('a')
    assert await limiter.is_allowed('b')
    assert not await limiter.is_allowed('new')
    assert await limiter.is_allowed('a')
    assert not await limiter.is_allowed('a')
    assert limiter.active_user_count == 2
    clock[0] += 61
    assert await limiter.is_allowed('new')
    assert limiter.active_user_count == 1


@pytest.mark.parametrize('field,value', [
    ('research_source_timeout_seconds',float('nan')),
    ('research_job_deadline_seconds',float('inf')),
    ('public_cache_html_ttl_seconds',float('nan')),
    ('in_memory_max_concurrent_jobs',100000),
    ('ai_max_concurrent_requests',100000),
    ('ai_max_retries',100000),
    ('app_timezone','No/Such_Zone'),
])
def test_nonfinite_and_unbounded_configuration_is_rejected(field,value):
    from app.config.settings import Settings, ConfigurationError
    with pytest.raises(ConfigurationError):
        Settings(**{field:value}).validate()


@pytest.mark.asyncio
async def test_population_failure_is_retryable_and_does_not_leave_a_flight():
    reuse=PublicDiscoveryReuse()
    failed=AsyncMock(return_value=({'not_json':object()},10))
    for _ in range(2):
        with pytest.raises(TypeError):
            await reuse.get('public',failed)
        assert not reuse.flights and not reuse.discovery.data
    good=AsyncMock(return_value=({'value':1},10))
    assert (await reuse.get('public',good))[0]=={'value':1}
    await reuse.close()


@pytest.mark.asyncio
async def test_runtime_retains_failed_owner_until_explicit_cleanup_retry():
    from app.main import ApplicationRuntime
    from app.config.settings import Settings
    runtime=ApplicationRuntime(Settings(telegram_bot_token=None))
    await runtime.start()
    owner=runtime.research_service
    original_close=owner.close
    owner.close=AsyncMock(side_effect=[RuntimeError('controlled cleanup failure'),None])
    try:
        await runtime.stop()
        assert runtime._cleanup_incomplete
        with pytest.raises(RuntimeError,match='cleanup incomplete'):
            await runtime.start()
        assert runtime.research_service is owner
        await runtime.stop()
        assert not runtime._cleanup_incomplete
        assert owner.close.await_count==2
    finally:
        await original_close()


@pytest.mark.asyncio
async def test_http_shutdown_bound_retains_uncooperative_work_and_closes_other_owners():
    from app.research.fetchers.async_transport import AsyncPinnedHTTP
    from app.sources.registry import SourceRegistry
    from unittest.mock import MagicMock
    transport=AsyncPinnedHTTP(SourceRegistry())
    transport.cleanup_timeout=.01
    session=MagicMock(close=AsyncMock())
    transport.session=session
    release=asyncio.Event()
    entered=asyncio.Event()
    async def stubborn():
        entered.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            await release.wait()
    task=asyncio.create_task(stubborn())
    transport.active.add(task)
    await entered.wait()
    try:
        with pytest.raises(RuntimeError,match='cleanup incomplete'):
            await transport.close()
        session.close.assert_awaited_once()
        assert task in transport.active and not task.done()
        assert transport.resolver.closed
        result=await transport.fetch('https://fixture.example',1)
        assert result.error_code=='TRANSPORT_CLOSED'
    finally:
        release.set()
        await task
        transport.active.discard(task)
        await transport.close()


@pytest.mark.asyncio
async def test_http_cleanup_failure_does_not_prevent_browser_owner_cleanup():
    from app.research.fetchers import PageFetcher
    fetcher=PageFetcher()
    fetcher._async_http.close=AsyncMock(side_effect=RuntimeError('controlled HTTP cleanup failure'))
    fetcher.playwright.close=AsyncMock()
    with pytest.raises(RuntimeError,match='cleanup incomplete'):
        await fetcher.close()
    fetcher.playwright.close.assert_awaited_once()


@pytest.mark.parametrize('method,parser',[('PLAYWRIGHT_PUBLIC','generic_html'),('PUBLIC_HTML','javascript_rendered')])
def test_actual_catalog_browser_types_receive_dynamic_ttl_and_unavailable_ranking(method,parser):
    from app.research.optimization import SourceObservations
    from app.research.orchestrator import ResearchOrchestrator
    from app.config.settings import Settings
    from app.sources.registry import SourceConfig
    rendered=SourceConfig('rendered','Rendered','hackathons','https://fixture.example/js',
        access_method=method,parser_type=parser,priority=1)
    public=SourceConfig('public','Public','hackathons','https://fixture.example/http',priority=2)
    assert [s.id for s in SourceObservations().rank([rendered,public],'hackathons',False)]==['public','rendered']
    # The TTL function is pure; no provider/browser owner needs constructing.
    owner=type('Owner',(),{'settings':Settings()})()
    assert ResearchOrchestrator._reuse_ttl(owner,rendered,[])==30


def test_ttl_configuration_change_invalidates_public_discovery_identity():
    from scripts.benchmark_research import Registry
    from app.research.orchestrator import ResearchOrchestrator
    from app.config.settings import Settings
    from app.runtime.request_context import RequestContext
    registry=Registry()
    source=registry.load_all_sources()[0]
    owner=type('Owner',(),{'settings':Settings(),'registry':registry,'_injected_ai_client':False})()
    context=RequestContext(category=source.category)
    first=ResearchOrchestrator._discovery_key(owner,source,context)
    owner.settings.public_cache_html_ttl_seconds=1
    assert first!=ResearchOrchestrator._discovery_key(owner,source,context)


@pytest.mark.asyncio
async def test_runtime_platform_cleanup_wait_is_bounded_and_owner_retryable():
    from app.main import ApplicationRuntime
    from app.config.settings import Settings
    runtime=ApplicationRuntime(Settings(telegram_bot_token=None))
    runtime.cleanup_wait_seconds=.01
    await runtime.start()
    release=asyncio.Event()
    async def stall(*args,**kwargs):
        await release.wait()
    runtime.telegram_bot.stop=AsyncMock(side_effect=stall)
    await asyncio.wait_for(runtime.stop(),.3)
    assert runtime._cleanup_incomplete
    assert 'telegram_stop' in runtime._owned_cleanup_tasks
    with pytest.raises(RuntimeError,match='cleanup incomplete'):
        await runtime.start()
    release.set()
    await runtime.stop()
    assert not runtime._cleanup_incomplete and not runtime._owned_cleanup_tasks
