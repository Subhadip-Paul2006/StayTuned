"""Real Aiogram dispatch, synthetic Telegram transport; no live messages."""
import asyncio
import itertools
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.types import Update, CallbackQuery, User, Message, Chat
from app.config.settings import Settings
from app.platforms.common.response_models import ResearchResponse
from app.platforms.telegram.client import TelegramBotClient
from app.platforms.telegram.handlers import hackathon_filters as hf


class Transport:
    id=123456
    def __init__(self):
        self.methods=[]
        self.payloads=[]
    async def __call__(self, method, **kwargs):
        self.methods.append(type(method).__name__)
        self.payloads.append(method)
        return True


def client_for(**settings):
    runtime=SimpleNamespace(settings=Settings(telegram_bot_token='123456:TEST',**settings),
        rate_limiter=SimpleNamespace(is_allowed=AsyncMock(return_value=True)),
        research_service=SimpleNamespace(execute_research=AsyncMock(return_value=
            ResearchResponse(request_id='synthetic',opportunities=[]))))
    client=TelegramBotClient(runtime.settings,runtime)
    client.setup()
    return client,runtime,Transport()


async def send(client,bot,data,*,user=1,chat=1,message=1):
    update=Update(update_id=1,callback_query=CallbackQuery(id='synthetic',data=data,chat_instance='fixture',
        from_user=User(id=user,is_bot=False,first_name='Fixture'),
        message=Message(message_id=message,date=1,chat=Chat(id=chat,type='group'))))
    await client.dp.feed_update(bot=bot,update=update)


async def close(client):
    await client.stop()
    await client.dp.storage.close()
    await client.dp.fsm.events_isolation.close()


@pytest.mark.asyncio
@pytest.mark.parametrize('mode,status,event_type',list(itertools.product(
    ['online','offline','any'],['open','closes_soon'],['software','hardware','any'])))
async def test_dispatcher_all18_preferences_and_replay_isolation(mode,status,event_type):
    client,runtime,bot=client_for()
    research=runtime.research_service.execute_research
    try:
        await send(client,bot,'cat:hackathons')
        token=next(t for t,s in hf._sessions.items() if s.owner==(1,1))
        session=hf._sessions[token]
        assert (await session.state.get_data())['hackathon_preferences']['mode']=='any'
        for field,value in [('mode',mode),('application_status',status),('event_type',event_type)]:
            await send(client,bot,f'hf:{token}:{field}:{value}')
        research.assert_not_awaited()
        # Every provider belongs downstream of this service boundary. No task
        # or pipeline dispatch is allowed until confirmation.
        assert not any(name=='SendMessage' for name in bot.methods)
        for kwargs in ({'user':2},{'chat':2},{'message':2}):
            await send(client,bot,f'hf:{token}:start',**kwargs)
        research.assert_not_awaited()
        await send(client,bot,f'hf:{token}:start')
        await send(client,bot,f'hf:{token}:start')
        assert research.await_count==1
        prefs=research.call_args.args[0].preferences
        assert (prefs.mode,prefs.application_status,prefs.event_type)==(mode,status,event_type)
    finally:
        await close(client)


@pytest.mark.asyncio
async def test_dispatcher_abandonment_reset_replacement_and_capacity(monkeypatch):
    client,runtime,bot=client_for()
    research=runtime.research_service.execute_research
    try:
        await send(client,bot,'cat:hackathons')
        old=next(iter(hf._sessions))
        await send(client,bot,f'hf:{old}:mode:offline')
        await send(client,bot,f'hf:{old}:reset')
        assert (await hf._sessions[old].state.get_data())['hackathon_preferences']['mode']=='any'
        await send(client,bot,'cat:hackathons',message=2)
        assert old not in hf._sessions
        await send(client,bot,f'hf:{old}:start')
        research.assert_not_awaited()
        token=next(iter(hf._sessions))
        await send(client,bot,f'hf:{token}:back',message=2)
        assert not hf._sessions
        # Only the expiry case uses a short timer. Unrelated navigation and
        # cardinality assertions must not race a30ms production-style expiry.
        runtime.settings.hackathon_filter_ttl_seconds=.03
        await send(client,bot,'cat:hackathons')
        token=next(iter(hf._sessions))
        await asyncio.sleep(.05)
        await send(client,bot,f'hf:{token}:start')
        research.assert_not_awaited()
        runtime.settings.hackathon_filter_ttl_seconds=600
        monkeypatch.setattr(hf,'MAX_FILTER_SESSIONS',1)
        await send(client,bot,'cat:hackathons')
        await send(client,bot,'cat:hackathons',user=2)
        assert len(hf._sessions)==1
    finally:
        await close(client)


@pytest.mark.asyncio
async def test_dispatcher_start_abandons_only_current_user_and_chat():
    client,runtime,bot=client_for()
    try:
        for user,chat in ((1,1),(2,1),(1,2)):
            await send(client,bot,'cat:hackathons',user=user,chat=chat)
        assert len(hf._sessions)==3
        message=Message(message_id=2,date=1,text='/start',chat=Chat(id=1,type='group'),
            from_user=User(id=1,is_bot=False,first_name='Fixture'))
        await client.dp.feed_update(bot=bot,update=Update(update_id=2,message=message))
        assert {s.owner for s in hf._sessions.values()}=={(1,2),(2,1)}
        runtime.research_service.execute_research.assert_not_awaited()
    finally:
        await close(client)


@pytest.mark.asyncio
async def test_dispatcher_active_deadline_and_busy_feedback_have_no_late_results():
    from app.runtime.in_memory_task_manager import InMemoryTaskManager
    from app.platforms.telegram.handlers.research import _ACTIVE_USER_JOBS
    client,runtime,bot=client_for()
    runtime.task_manager=InMemoryTaskManager(1,0,max_job_seconds=.03)
    entered=asyncio.Event()
    async def stall(*args,**kwargs):
        entered.set()
        await asyncio.Event().wait()
    runtime.research_service.execute_research=AsyncMock(side_effect=stall)
    try:
        await send(client,bot,'cat:grants')
        await entered.wait()
        await send(client,bot,'cat:grants',user=2)
        assert any('busy' in (getattr(p,'text',None) or '').lower() for p in bot.payloads)
        assert '1:2' not in _ACTIVE_USER_JOBS
        tasks=list(runtime.task_manager._active_tasks.values())
        await asyncio.gather(*tasks,return_exceptions=True)
        assert any('time limit' in (getattr(p,'text',None) or '').lower() for p in bot.payloads)
        assert runtime.task_manager.active_task_count==0
        assert not _ACTIVE_USER_JOBS
    finally:
        runtime.task_manager.stop_admission()
        await runtime.task_manager.cancel_all()
        await close(client)


@pytest.mark.asyncio
@pytest.mark.parametrize('outcome',['completed','partial','empty','provider_error'])
async def test_dispatcher_results_retry_and_pagination(outcome):
    from app.platforms.common.response_models import OpportunityItem
    from app.platforms.telegram.handlers import research as rh
    client,runtime,bot=client_for()
    items=[OpportunityItem(title=f'Grant{i}',url=f'https://fixtures.example/grant/{i}',
        category='grants',is_verified_open=True) for i in range(4)]
    response=ResearchResponse(request_id='fixture',category='grants',
        opportunities=[] if outcome=='empty' else items,
        status='PARTIAL' if outcome=='partial' else 'COMPLETED',
        warnings=['Source coverage budget reached; partial results.'] if outcome=='partial' else [])
    runtime.research_service.execute_research.return_value=response
    if outcome=='provider_error':
        runtime.research_service.execute_research.side_effect=RuntimeError('synthetic provider failure')
    try:
        await send(client,bot,'cat:grants')
        texts=[getattr(p,'text',None) or '' for p in bot.payloads]
        assert len(texts)>=2 # progress then terminal result/error
        if outcome in ('completed','partial'):
            token=rh._PAGE_CACHE_META['1:1'][3]
            await send(client,bot,f'page:grants:2:{token}',user=2)
            await send(client,bot,f'page:grants:2:{token}')
            assert any('Grant3' in (getattr(p,'text',None) or '') for p in bot.payloads)
            assert runtime.research_service.execute_research.await_count==1
            await send(client,bot,'cat:grants',message=2)
            before=len(bot.payloads)
            await send(client,bot,f'page:grants:2:{token}')
            assert all('Grant3' not in (getattr(p,'text',None) or '') for p in bot.payloads[before:])
        else:
            await send(client,bot,'cat:grants')
            assert runtime.research_service.execute_research.await_count==2
    finally:
        await close(client)
        rh._EPHEMERAL_PAGE_CACHE.clear()
        rh._PAGE_CACHE_META.clear()


@pytest.mark.asyncio
async def test_dispatcher_cancelling_owned_research_prevents_late_delivery():
    from app.runtime.in_memory_task_manager import InMemoryTaskManager
    client,runtime,bot=client_for()
    runtime.task_manager=InMemoryTaskManager(1)
    entered=asyncio.Event()
    async def stall(*args,**kwargs):
        entered.set()
        await asyncio.Event().wait()
    runtime.research_service.execute_research=AsyncMock(side_effect=stall)
    try:
        await send(client,bot,'cat:grants')
        await entered.wait()
        delivered=len(bot.payloads)
        await runtime.task_manager.cancel_all()
        assert len(bot.payloads)==delivered
        assert runtime.task_manager.active_task_count==0
    finally:
        await close(client)


@pytest.mark.asyncio
async def test_dispatcher_cancel_command_is_user_and_chat_owned():
    from app.runtime.in_memory_task_manager import InMemoryTaskManager
    from app.platforms.telegram.handlers import research as rh
    client,runtime,bot=client_for()
    runtime.task_manager=InMemoryTaskManager(3)
    entered=asyncio.Event()
    async def stall(*args,**kwargs):
        entered.set()
        await asyncio.Event().wait()
    runtime.research_service.execute_research=AsyncMock(side_effect=stall)
    try:
        for user,chat in ((1,1),(2,1),(1,2)):
            await send(client,bot,'cat:grants',user=user,chat=chat)
        await entered.wait()
        own=rh._ACTIVE_USER_JOBS['1:1']
        other=rh._ACTIVE_USER_JOBS['1:2']
        other_chat=rh._ACTIVE_USER_JOBS['2:1']
        message=Message(message_id=2,date=1,text='/cancel',chat=Chat(id=1,type='group'),
            from_user=User(id=1,is_bot=False,first_name='Fixture'))
        await client.dp.feed_update(bot=bot,update=Update(update_id=2,message=message))
        assert own.done()
        assert not other.done() and not other_chat.done()
        assert any('cancelled' in (getattr(p,'text',None) or '') for p in bot.payloads)
    finally:
        await runtime.task_manager.cancel_all()
        await close(client)
