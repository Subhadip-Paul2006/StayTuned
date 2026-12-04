"""Request-bound pagination retention regressions."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.config.settings import Settings
from app.platforms.common.response_models import ResearchResponse
from app.platforms.telegram.handlers import research


@pytest.fixture(autouse=True)
def clear_cache():
    research.clear_page_cache()
    yield
    research.clear_page_cache()


def _response(request_id: str) -> ResearchResponse:
    return ResearchResponse(request_id=request_id, category="hackathons", opportunities=[])


def _callback(user: int, chat: int, message_id: int, token: str):
    callback = AsyncMock()
    callback.data = f"page:hackathons:2:{token}"
    callback.from_user = MagicMock(id=user)
    callback.message = AsyncMock()
    callback.message.chat = MagicMock(id=chat)
    callback.message.message_id = message_id
    return callback


@pytest.mark.asyncio
async def test_replayed_or_wrong_message_callback_is_rejected():
    token = research.cache_page_response("10", "20", _response("first"), MagicMock(message_id=30), "hackathons")
    stale = _callback(20, 10, 30, token)
    new_token = research.cache_page_response("10", "20", _response("second"), MagicMock(message_id=31), "hackathons")
    assert token != new_token
    await research.handle_pagination_callback(stale)
    stale.message.edit_text.assert_not_awaited()
    wrong_message = _callback(20, 10, 99, new_token)
    await research.handle_pagination_callback(wrong_message)
    wrong_message.message.edit_text.assert_not_awaited()


@pytest.mark.asyncio
async def test_expired_callback_is_rejected(monkeypatch):
    monkeypatch.setattr(research, "get_settings", lambda: Settings(pagination_cache_ttl_seconds=1))
    token = research.cache_page_response("10", "20", _response("first"), MagicMock(message_id=30), "hackathons")
    created, message_id, category, saved_token = research._PAGE_CACHE_META["10:20"]
    research._PAGE_CACHE_META["10:20"] = (created - 2, message_id, category, saved_token)
    callback = _callback(20, 10, 30, token)
    await research.handle_pagination_callback(callback)
    callback.message.edit_text.assert_not_awaited()
    assert research._EPHEMERAL_PAGE_CACHE == {}


def test_capacity_and_chat_isolation(monkeypatch):
    monkeypatch.setattr(research, "get_settings", lambda: Settings(pagination_cache_max_entries=2))
    for chat in ("1", "2", "3"):
        research.cache_page_response(chat, "20", _response(chat), MagicMock(message_id=int(chat)), "hackathons")
    assert set(research._EPHEMERAL_PAGE_CACHE) == {"2:20", "3:20"}
    assert set(research._PAGE_CACHE_META) == {"2:20", "3:20"}


def test_invalid_pagination_settings():
    from app.config.settings import ConfigurationError
    with pytest.raises(ConfigurationError):
        Settings(pagination_cache_max_entries=0).validate()
    with pytest.raises(ConfigurationError):
        Settings(pagination_cache_ttl_seconds=0).validate()


@pytest.mark.asyncio
async def test_final_delivery_fallback_rebinds_message_without_replaying_old_keyboard():
    message = AsyncMock()
    message.message_id = 30
    message.edit_text.side_effect = RuntimeError("synthetic edit denied")
    message.answer.return_value = MagicMock(message_id=31)
    token = research.cache_page_response("10", "20", _response("first"), message, "hackathons")
    assert await research._safe_edit_text(message, "result", allow_answer_fallback=True, cache_key="10:20")
    created, message_id, category, saved_token = research._PAGE_CACHE_META["10:20"]
    assert message_id == 31 and saved_token == token
    old = _callback(20, 10, 30, token)
    await research.handle_pagination_callback(old)
    old.message.edit_text.assert_not_awaited()
    current = _callback(20, 10, 31, token)
    await research.handle_pagination_callback(current)
    current.message.edit_text.assert_awaited_once()
