import asyncio
from unittest.mock import AsyncMock
import pytest
from app.research.reuse import BoundedStore, PublicDiscoveryReuse, ReuseCapacityError


def test_store_ttl_bytes_capacity_and_mutation():
    clock = [0.]
    store = BoundedStore(2, 100, clock=lambda:clock[0])
    store.put('a', {'x':[1]}, 10)
    value = store.get('a'); value['x'].append(2)
    assert store.get('a') == {'x':[1]}
    store.put('b', {'x':2}, 10); store.put('c', {'x':3}, 10)
    assert store.get('a') is None and len(store.data)==2
    clock[0]=10
    assert store.get('b') is None
    store.put('large', {'x':'a'*101}, 100)
    assert store.get('large') is None and store.retained_bytes<=100
    store.clear(); assert store.retained_bytes==0 and not store.data
    store.put('oversized-key'*100, {'value':1}, 10)
    assert not store.data


@pytest.mark.asyncio
async def test_equivalent_waiters_and_first_caller_cancellation():
    reuse=PublicDiscoveryReuse()
    event=asyncio.Event()
    async def load():
        await event.wait()
        return {'value':[1]}, 10
    factory=AsyncMock(side_effect=load)
    first=asyncio.create_task(reuse.get('a',factory))
    second=asyncio.create_task(reuse.get('a',factory))
    await asyncio.sleep(.01)
    first.cancel()
    with pytest.raises(asyncio.CancelledError): await first
    event.set()
    result, origin=await second
    assert result=={'value':[1]} and origin=='coalesced'
    assert factory.await_count==1
    result['value'].append(99)
    assert (await reuse.get('a',factory))[0]=={'value':[1]}
    await reuse.close(); assert not reuse.flights and not reuse.discovery.data


@pytest.mark.asyncio
async def test_all_cancel_orphans_are_awaited_and_failure_can_retry():
    reuse=PublicDiscoveryReuse()
    exited=asyncio.Event()
    async def load():
        try: await asyncio.Event().wait()
        finally: exited.set()
    task=asyncio.create_task(reuse.get('a',load))
    await asyncio.sleep(.01);task.cancel()
    with pytest.raises(asyncio.CancelledError): await task
    assert exited.is_set() and not reuse.flights
    failed=AsyncMock(side_effect=RuntimeError('fixture'))
    with pytest.raises(RuntimeError): await reuse.get('a',failed)
    good=AsyncMock(return_value=({'value':1},10))
    assert (await reuse.get('a',good))[0]=={'value':1}
    await reuse.close()


@pytest.mark.asyncio
async def test_capacity_independent_deadline_and_shutdown():
    reuse=PublicDiscoveryReuse(max_inflight=1,max_waiters=2,lifetime=1)
    factory=AsyncMock(side_effect=lambda:None)
    async def stall(): await asyncio.Event().wait()
    task=asyncio.create_task(reuse.get('a',stall))
    await asyncio.sleep(.01)
    with pytest.raises(ReuseCapacityError): await reuse.get('b',factory)
    with pytest.raises(TimeoutError):
        async with asyncio.timeout(.02): await reuse.get('a',stall)
    assert not task.done()
    await reuse.close()
    with pytest.raises(asyncio.CancelledError): await task
    assert not reuse.flights and not reuse.discovery.data


@pytest.mark.asyncio
async def test_empty_success_and_uncacheable_refresh_failure():
    clock=[0.]
    reuse=PublicDiscoveryReuse(clock=lambda:clock[0])
    good=AsyncMock(return_value=({'opportunities':[]},2))
    await reuse.get('a',good);await reuse.get('a',good)
    assert good.await_count==1
    clock[0]=3
    failed=AsyncMock(return_value=({'error':'timeout'},0))
    assert (await reuse.get('a',failed))[0]=={'error':'timeout'}
    assert (await reuse.get('a',failed))[0]=={'error':'timeout'}
    assert failed.await_count==2
    await reuse.close()


@pytest.mark.asyncio
async def test_waiter_cap_and_distinct_keys_do_not_alias():
    reuse=PublicDiscoveryReuse(max_inflight=2,max_waiters=1)
    event=asyncio.Event()
    async def load():
        await event.wait()
        return {'value':1},10
    first=asyncio.create_task(reuse.get('a',load))
    await asyncio.sleep(0)
    with pytest.raises(ReuseCapacityError): await reuse.get('a',load)
    second=asyncio.create_task(reuse.get('b',load))
    await asyncio.sleep(0)
    assert len(reuse.flights)==2
    event.set();await asyncio.gather(first,second)
    await reuse.close()


@pytest.mark.asyncio
async def test_shared_operation_has_its_own_lifetime():
    reuse=PublicDiscoveryReuse(lifetime=.02)
    async def load(): await asyncio.Event().wait()
    with pytest.raises(TimeoutError): await reuse.get('a',load)
    assert not reuse.flights
    await reuse.close()


@pytest.mark.asyncio
async def test_browser_failed_close_is_bounded_and_retains_resource_for_retry():
    from app.research.browser.playwright_client import PlaywrightClient
    from unittest.mock import MagicMock
    client=PlaywrightClient()
    client.cleanup_timeout_seconds=.01
    async def stall(): await asyncio.Event().wait()
    browser=MagicMock(close=AsyncMock(side_effect=stall))
    client._browser=browser
    with pytest.raises(RuntimeError,match='cleanup incomplete'): await client.close()
    assert client._browser is browser and client._cleanup_failed
    browser.close=AsyncMock()
    await client.close()
    assert client._browser is None and not client._cleanup_failed


@pytest.mark.asyncio
async def test_browser_context_creation_admission_is_atomic():
    from app.research.browser.playwright_client import PlaywrightClient
    from unittest.mock import MagicMock
    client=PlaywrightClient()
    event=asyncio.Event()
    async def create(**kw):
        await event.wait()
        return MagicMock(close=AsyncMock())
    browser=MagicMock(new_context=AsyncMock(side_effect=create))
    tasks=[asyncio.create_task(client._new_context(browser)) for _ in range(8)]
    await asyncio.sleep(0)
    with pytest.raises(RuntimeError,match='capacity'): await client._new_context(browser)
    event.set();await asyncio.gather(*tasks)
    await client.close()
    assert not client._retained_contexts and client._pending_contexts==0


@pytest.mark.asyncio
async def test_noncooperative_shutdown_remains_bounded_owned_and_fail_closed():
    reuse=PublicDiscoveryReuse()
    reuse.cleanup_timeout=.01
    entered=asyncio.Event();release=asyncio.Event()
    async def stubborn():
        entered.set()
        try: await asyncio.Event().wait()
        except asyncio.CancelledError: await release.wait()
        return {'value':1},10
    caller=asyncio.create_task(reuse.get('a',stubborn))
    await entered.wait()
    with pytest.raises(RuntimeError,match='cleanup incomplete'): await reuse.close()
    assert reuse.closing and len(reuse.flights)==1
    with pytest.raises(ReuseCapacityError): await reuse.get('b',stubborn)
    release.set()
    with pytest.raises(asyncio.CancelledError): await caller
    await reuse.close()
    assert not reuse.flights and not reuse.discovery.data
