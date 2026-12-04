import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import pytest
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.context import FSMContext
from app.config.settings import Settings
from app.platforms.telegram.handlers import hackathon_filters as hf


def callback(data='cat:hackathons', user=1, chat=1, message_id=1):
    cb = SimpleNamespace(data=data, from_user=SimpleNamespace(id=user),
        message=SimpleNamespace(chat=SimpleNamespace(id=chat), message_id=message_id, edit_text=AsyncMock()), answer=AsyncMock())
    cb.model_copy = lambda update: callback(update['data'], user, chat, message_id)
    return cb


def state(user=1, chat=1):
    return FSMContext(MemoryStorage(), StorageKey(bot_id=1, chat_id=chat, user_id=user))


@pytest.mark.asyncio
async def test_no_work_before_confirmation_changes_reset_back_replay():
    st = state(); runtime = SimpleNamespace(settings=Settings())
    with patch.object(hf, 'handle_trigger_research', new_callable=AsyncMock) as run:
        try:
            await hf.show(callback(), st, runtime)
            token = (await st.get_data())['hackathon_token']
            for action in ['mode:offline', 'application_status:closes_soon', 'event_type:hardware']:
                await hf.change(callback(f'hf:{token}:{action}'), st, runtime)
            prefs = (await st.get_data())['hackathon_preferences']
            assert prefs['mode'] == 'offline' and prefs['event_type'] == 'hardware'
            run.assert_not_awaited()
            await hf.change(callback(f'hf:{token}:reset'), st, runtime)
            assert (await st.get_data())['hackathon_preferences']['mode'] == 'any'
            await hf.change(callback(f'hf:{token}:back'), st, runtime)
            await hf.change(callback(f'hf:{token}:start'), st, runtime)
            run.assert_not_awaited()
        finally: await hf.close_sessions()


@pytest.mark.asyncio
async def test_duplicate_start_and_user_chat_message_isolation():
    runtime = SimpleNamespace(settings=Settings())
    a, b = state(), state(user=2)
    with patch.object(hf, 'handle_trigger_research', new_callable=AsyncMock) as run:
        try:
            await asyncio.gather(hf.show(callback(), a, runtime), hf.show(callback(user=2), b, runtime))
            token = (await a.get_data())['hackathon_token']
            for cb in [callback(f'hf:{token}:start', user=2), callback(f'hf:{token}:start', chat=2), callback(f'hf:{token}:start', message_id=2)]:
                await hf.change(cb, b, runtime)
            run.assert_not_awaited()
            await asyncio.gather(*(hf.change(callback(f'hf:{token}:start'), a, runtime) for _ in range(2)))
            assert run.await_count == 1
            assert run.call_args.kwargs['preferences'].mode == 'any'
            assert (await b.get_data())['hackathon_token'] in hf._sessions
        finally: await hf.close_sessions()


@pytest.mark.asyncio
async def test_expiry_abandonment_and_old_menu():
    st = state(); runtime = SimpleNamespace(settings=Settings(hackathon_filter_ttl_seconds=0.02))
    try:
        await hf.show(callback(), st, runtime)
        old = (await st.get_data())['hackathon_token']
        await hf.show(callback(message_id=2), st, runtime)
        assert old not in hf._sessions
        await asyncio.sleep(.04)
        assert (await st.get_data())['hackathon_preferences'] is None
        await hf.show(callback(), st, runtime)
        await hf.AbandonFilterMenu()(AsyncMock(), callback('menu:main'), {'state': st})
        assert (await st.get_data())['hackathon_token'] is None
    finally: await hf.close_sessions()


@pytest.mark.asyncio
async def test_real_dispatcher_confirmation_and_other_categories():
    from aiogram.types import Update, CallbackQuery, User, Message, Chat
    from app.platforms.telegram.client import TelegramBotClient
    from app.platforms.common.response_models import ResearchResponse
    runtime = SimpleNamespace(settings=Settings(telegram_bot_token='123456:TEST'),
        rate_limiter=SimpleNamespace(is_allowed=AsyncMock(return_value=True)),
        research_service=SimpleNamespace(execute_research=AsyncMock(
            return_value=ResearchResponse(request_id='test', opportunities=[]))))
    client = TelegramBotClient(runtime.settings, runtime)
    client.setup()
    class Bot:
        id = 123456
        async def __call__(self, method, **kwargs): return True
    bot = Bot()
    async def send(data):
        update = Update(update_id=1, callback_query=CallbackQuery(id='cb', data=data,
            chat_instance='chat', from_user=User(id=1, is_bot=False, first_name='Test'),
            message=Message(message_id=1, date=1, chat=Chat(id=1, type='private'))))
        await client.dp.feed_update(bot=bot, update=update)
    try:
        with patch('app.research.orchestrator.ResearchOrchestrator.execute_research', new_callable=AsyncMock) as pipeline:
            await send('cat:hackathons')
            token = next(iter(hf._sessions))
            await send(f'hf:{token}:mode:online')
            runtime.research_service.execute_research.assert_not_awaited()
            pipeline.assert_not_awaited()
            await send(f'hf:{token}:start')
            assert runtime.research_service.execute_research.await_count == 1
            ctx = runtime.research_service.execute_research.call_args.args[0]
            assert ctx.preferences.mode == 'online' and ctx.category == 'hackathons'
            await send(f'hf:{token}:start')
            assert runtime.research_service.execute_research.await_count == 1
            for category in ['competitions', 'grants', 'ideathons', 'startup_opportunities', 'internships_ppo']:
                await send('cat:' + category)
                assert runtime.research_service.execute_research.call_args.args[0].category == category
            assert runtime.research_service.execute_research.await_count == 6
    finally:
        await client.stop()
        await client.dp.storage.close()
        await client.dp.fsm.events_isolation.close()


@pytest.mark.asyncio
async def test_pipeline_early_filter_and_final_validation():
    from app.research.orchestrator import ResearchOrchestrator
    from app.runtime.request_context import RequestContext
    from app.opportunities.preferences import ResearchPreferences
    from app.opportunities.schemas import Opportunity, FieldEvidence
    from app.sources.registry import SourceConfig
    from unittest.mock import MagicMock
    source = SourceConfig(id='test', name='Test', category='hackathons', url='https://example.com')
    registry = MagicMock(); registry.get_sources_for_request.return_value = [source]
    good = Opportunity(title='Good', category='hackathons', field_evidence={
        'application_status': FieldEvidence(value='open', status='VERIFIED_VALUE', source_url=source.url, evidence_excerpt='Applications open')})
    wrong = Opportunity(title='Wrong', category='internships_ppo')
    orch = ResearchOrchestrator(Settings(ai_enabled=False, ai_enrichment_enabled=False,
        tavily_search_enabled=False), source_registry=registry)
    orch._research_single_source = AsyncMock(return_value=[good, wrong])
    async def enrich(items, *args, **kwargs):
        assert [o.title for o in items] == ['Good']
        items[0].field_evidence['application_status'].value = 'closed'
        return 0, 0
    orch.enricher.enrich_opportunities = AsyncMock(side_effect=enrich)
    try:
        result = await orch.execute_research(RequestContext(category='hackathons', preferences=ResearchPreferences()))
        orch.enricher.enrich_opportunities.assert_awaited_once()
        assert result.opportunities == []
    finally: await orch.close()
