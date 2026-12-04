"""Hackathon confirmation menus backed by Aiogram MemoryStorage."""
import asyncio
import secrets
from dataclasses import dataclass
from aiogram import F, Router
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from app.config.settings import get_settings
from app.opportunities.preferences import ResearchPreferences
from app.platforms.telegram.handlers.research import handle_trigger_research, _safe_edit_text

router = Router(name='hackathon_filters')


@dataclass
class Session:
    owner: tuple
    message_id: int
    state: object
    lock: asyncio.Lock
    timer: object = None


_sessions = {}
MAX_FILTER_SESSIONS = 512


async def discard(token):
    session = _sessions.pop(token, None)
    if session:
        if session.timer and session.timer is not asyncio.current_task():
            session.timer.cancel()
        data = await session.state.get_data()
        if data.get('hackathon_token') == token:
            await session.state.update_data(hackathon_token=None, hackathon_preferences=None)


async def clear(state):
    if state:
        data = await state.get_data()
        await discard(data.get('hackathon_token'))


async def close_sessions():
    timers = [s.timer for s in _sessions.values() if s.timer]
    for token in list(_sessions):
        await discard(token)
    if timers:
        await asyncio.gather(*timers, return_exceptions=True)


def keyboard(token, prefs):
    rows = []
    for field, values in [('mode', ['online', 'offline', 'any']),
                          ('application_status', ['open', 'closes_soon']),
                          ('event_type', ['software', 'hardware', 'any'])]:
        rows.append([InlineKeyboardButton(
            text=('✓ ' if getattr(prefs, field) == value else '') + value.replace('_', ' ').title(),
            callback_data=f'hf:{token}:{field}:{value}') for value in values])
    rows.append([InlineKeyboardButton(text=label, callback_data=f'hf:{token}:{action}')
                 for label, action in [('Start Research', 'start'), ('Reset Filters', 'reset'), ('Back', 'back')]])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def render(callback, token, prefs):
    await _safe_edit_text(callback.message,
        '<b>Hackathons — Search Preferences</b>\n\n'
        f'Event Mode: <b>{prefs.mode.title()}</b>\n'
        f'Application Status: <b>{prefs.application_status.replace("_", " ").title()}</b>\n'
        f'Hackathon Type: <b>{prefs.event_type.title()}</b>\n\n'
        f'Closes Soon means open and closing within {prefs.closes_soon_days} days.\n'
        'Choose Start Research to begin. Unverified matches are excluded.',
        keyboard(token, prefs))


async def show(callback_query, state=None, runtime=None):
    if state is None:
        await callback_query.answer('Send /start to open a new search.', show_alert=True)
        return
    await clear(state)
    if len(_sessions) >= MAX_FILTER_SESSIONS:
        await callback_query.answer('Search menus are busy. Please try again shortly.', show_alert=True)
        return
    settings = getattr(runtime, 'settings', None) or get_settings()
    prefs = ResearchPreferences(closes_soon_days=settings.hackathon_closes_soon_days)
    token = secrets.token_hex(5)
    session = Session((callback_query.message.chat.id, callback_query.from_user.id),
                      callback_query.message.message_id, state, asyncio.Lock())
    _sessions[token] = session
    await state.update_data(hackathon_token=token, hackathon_preferences=prefs.model_dump())
    # Timed expiry clears the FSM payload even if the user never interacts again.
    async def expire():
        try:
            await asyncio.sleep(settings.hackathon_filter_ttl_seconds)
            async with session.lock:
                await discard(token)
        except asyncio.CancelledError:
            pass
    session.timer = asyncio.create_task(expire())
    await callback_query.answer()
    await render(callback_query, token, prefs)


async def change(callback_query, state=None, runtime=None):
    parts = callback_query.data.split(':')
    session = _sessions.get(parts[1]) if len(parts) >= 3 else None
    owner = (callback_query.message.chat.id, callback_query.from_user.id)
    if not session or session.owner != owner or session.message_id != callback_query.message.message_id:
        await callback_query.answer('This filter menu expired. Select Hackathons again.', show_alert=True)
        return
    token, action = parts[1:3]
    async with session.lock:
        if token not in _sessions:
            await callback_query.answer('This search was already submitted or expired.', show_alert=True)
            return
        data = await session.state.get_data()
        prefs = ResearchPreferences.model_validate(data['hackathon_preferences'])
        if action in ('back', 'start'):
            await discard(token)  # Consume before yielding to research; replay cannot launch work.
            if action == 'back':
                from app.platforms.telegram.handlers.menu import handle_show_categories
                await handle_show_categories(callback_query)
            else:
                # Copy the immutable Telegram callback solely to reuse the existing research entry point.
                request_callback = callback_query.model_copy(update={'data': 'cat:hackathons'})
                await handle_trigger_research(request_callback, state=state, runtime=runtime, preferences=prefs)
            return
        if action == 'reset':
            prefs = ResearchPreferences(closes_soon_days=prefs.closes_soon_days)
        elif len(parts) == 4 and action in ('mode', 'application_status', 'event_type'):
            values = prefs.model_dump()
            values[action] = parts[3]
            try:
                prefs = ResearchPreferences.model_validate(values)
            except ValueError:
                await callback_query.answer('Invalid filter selection.', show_alert=True)
                return
        else:
            await callback_query.answer('Invalid filter selection.', show_alert=True)
            return
        await session.state.update_data(hackathon_preferences=prefs.model_dump())
        await callback_query.answer()
        await render(callback_query, token, prefs)


class AbandonFilterMenu:
    async def __call__(self, handler, event, data):
        if not (event.data or '').startswith('hf:') and event.data != 'cat:hackathons':
            await clear(data.get('state'))
        return await handler(event, data)


router.callback_query.register(show, F.data == 'cat:hackathons')
router.callback_query.register(change, F.data.startswith('hf:'))
