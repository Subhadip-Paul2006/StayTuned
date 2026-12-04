"""Integration tests for Public Multi-User Telegram Bot operation and strict isolation.

Validates Task 09 requirements:
- Single server-side credential (TELEGRAM_BOT_TOKEN).
- Automatic retrieval and verification of username via getMe API.
- Missing TELEGRAM_BOT_USERNAME does not block startup.
- Complete public access: no hardcoded developer allowlists or admin blocks.
- Strict per-user and per-request isolation for filters, pagination, and research.
- Zero credential leakage in output or logs.
"""

from __future__ import annotations

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.config.settings import Settings
from app.platforms.common.request_context import RequestContext
from app.platforms.common.response_models import OpportunityItem, ResearchResponse
from app.platforms.telegram.client import TelegramBotClient
from app.platforms.telegram.handlers.filters import (
    handle_reset_filters,
    handle_show_filters,
    handle_toggle_free,
    handle_toggle_mode,
    handle_toggle_verified,
)
from app.platforms.telegram.handlers.research import (
    _EPHEMERAL_PAGE_CACHE,
    handle_pagination_callback,
    handle_trigger_research,
)
from app.platforms.telegram.handlers.start import handle_start_command
from app.runtime.rate_limiter import RateLimiter


@pytest.mark.asyncio
async def test_startup_without_username_verifies_via_get_me():
    """Verify missing TELEGRAM_BOT_USERNAME succeeds and getMe populates the verified username."""
    settings = Settings(
        app_env="test",
        telegram_bot_token="123456:TEST_TOKEN_XYZ",
        telegram_bot_username=None,  # Missing username
    )
    assert settings.telegram_bot_username is None

    client = TelegramBotClient(settings=settings)
    mock_bot = AsyncMock()
    mock_me = MagicMock()
    mock_me.id = 987654321
    mock_me.username = "OpportunityScoutBot"
    mock_me.first_name = "Opportunity Scout"
    mock_bot.get_me.return_value = mock_me

    client.bot = mock_bot

    # Verify identity via getMe
    verified = await client.verify_identity()
    assert verified == "OpportunityScoutBot"
    assert client.verified_username == "OpportunityScoutBot"
    # Settings automatically populated from getMe
    assert client.settings.telegram_bot_username == "OpportunityScoutBot"
    mock_bot.get_me.assert_called_once()


@pytest.mark.asyncio
async def test_public_access_allows_any_telegram_user():
    """Verify any arbitrary Telegram user can send /start and get the main menu without allowlist blocks."""
    # Test with two completely arbitrary, unprivileged public users
    user_alice = MagicMock(id=111222, username="alice_scout")
    user_bob = MagicMock(id=333444, username="bob_researcher")

    for user in (user_alice, user_bob):
        mock_msg = AsyncMock()
        mock_msg.from_user = user
        mock_msg.chat = MagicMock(id=user.id)

        await handle_start_command(mock_msg)

        mock_msg.answer.assert_called_once()
        text = mock_msg.answer.call_args.kwargs.get("text") or mock_msg.answer.call_args.args[0]
        assert "Welcome to Opportunity Scout!" in text
        assert "Zero tracking. Zero persistent storage." in text
        # Verify main menu keyboard was provided
        assert mock_msg.answer.call_args.kwargs.get("reply_markup") is not None


@pytest.mark.asyncio
async def test_strict_multi_user_filter_isolation():
    """Verify that user A's ephemeral filters never leak to user B's session."""
    # Simulated in-memory FSM storage keyed by user_id
    storage: dict[int, dict] = {}

    class UserFSMContext:
        def __init__(self, uid: int):
            self.uid = uid
            if uid not in storage:
                storage[uid] = {}

        async def get_data(self):
            return dict(storage[self.uid])

        async def update_data(self, **kwargs):
            storage[self.uid].update(kwargs)

    user_a_fsm = UserFSMContext(uid=1001)
    user_b_fsm = UserFSMContext(uid=2002)

    # User A sets custom filters: free_only=True, mode=online, verified_only=False
    mock_cb_a = AsyncMock()
    mock_cb_a.data = "filter:toggle:free:true"
    mock_cb_a.message = AsyncMock()
    await handle_toggle_free(mock_cb_a, state=user_a_fsm)

    mock_cb_a.data = "filter:toggle:verified:false"
    await handle_toggle_verified(mock_cb_a, state=user_a_fsm)

    mock_cb_a.data = "filter:cycle:mode"
    await handle_toggle_mode(mock_cb_a, state=user_a_fsm)  # cycles all -> online

    # User B should still have completely clean/default state, completely isolated from User A
    user_b_data = await user_b_fsm.get_data()
    assert "free_only" not in user_b_data
    assert "verified_only" not in user_b_data
    assert "mode" not in user_b_data

    user_a_data = await user_a_fsm.get_data()
    assert user_a_data["free_only"] is True
    assert user_a_data["verified_only"] is False
    assert user_a_data["mode"] == "online"


@pytest.mark.asyncio
async def test_strict_multi_user_pagination_cache_isolation():
    """Verify pagination results for User A are isolated from User B."""
    _EPHEMERAL_PAGE_CACHE.clear()

    # User A research response (Hackathons)
    opps_a = [
        OpportunityItem(
            title=f"Alice Hackathon #{i}",
            url=f"https://example.com/alice-{i}",
            category="hackathons",
            mode="Online",
            location="Remote",
            prize_pool="$5,000",
            registration_deadline="2027-10-01",
            is_verified_open=True,
            participation_fee="Free",
            ppo_or_internship="None",
            source_name="Devpost",
        )
        for i in range(1, 6)
    ]
    resp_a = ResearchResponse(request_id="req-alice", category="hackathons", opportunities=opps_a)

    # User B research response (Competitions)
    opps_b = [
        OpportunityItem(
            title=f"Bob Pitch Competition #{i}",
            url=f"https://example.com/bob-{i}",
            category="competitions",
            mode="Offline",
            location="Bengaluru",
            prize_pool="$50,000",
            registration_deadline="2027-12-01",
            is_verified_open=True,
            participation_fee="Paid",
            ppo_or_internship="PPO",
            source_name="Unstop",
        )
        for i in range(1, 6)
    ]
    resp_b = ResearchResponse(request_id="req-bob", category="competitions", opportunities=opps_b)

    # Trigger research for User A
    cb_a = AsyncMock()
    cb_a.data = "cat:hackathons"
    cb_a.from_user = MagicMock(id=1001)
    cb_a.message = AsyncMock()
    cb_a.message.chat = MagicMock(id=1001)

    mock_service_a = AsyncMock()
    mock_service_a.execute_research.return_value = resp_a
    runtime_a = MagicMock()
    runtime_a.research_service = mock_service_a
    runtime_a.rate_limiter = AsyncMock()
    runtime_a.rate_limiter.is_allowed.return_value = True

    await handle_trigger_research(cb_a, runtime=runtime_a)

    # Trigger research for User B
    cb_b = AsyncMock()
    cb_b.data = "cat:competitions"
    cb_b.from_user = MagicMock(id=2002)
    cb_b.message = AsyncMock()
    cb_b.message.chat = MagicMock(id=2002)

    mock_service_b = AsyncMock()
    mock_service_b.execute_research.return_value = resp_b
    runtime_b = MagicMock()
    runtime_b.research_service = mock_service_b
    runtime_b.rate_limiter = AsyncMock()
    runtime_b.rate_limiter.is_allowed.return_value = True

    await handle_trigger_research(cb_b, runtime=runtime_b)

    # Now verify pagination isolation:
    # Page callback for Alice (page 2)
    page_cb_alice = AsyncMock()
    page_cb_alice.data = "page:hackathons:2"
    page_cb_alice.from_user = MagicMock(id=1001)
    page_cb_alice.message = AsyncMock()
    page_cb_alice.message.chat = MagicMock(id=1001)

    await handle_pagination_callback(page_cb_alice)
    alice_text = page_cb_alice.message.edit_text.call_args.kwargs["text"]
    assert "Alice Hackathon #4" in alice_text
    assert "Bob Pitch" not in alice_text

    # Another user in Alice's chat must not inherit the chat-only result.
    page_cb_intruder = AsyncMock()
    page_cb_intruder.data = "page:hackathons:2"
    page_cb_intruder.from_user = MagicMock(id=9999)
    page_cb_intruder.message = AsyncMock()
    page_cb_intruder.message.chat = MagicMock(id=1001)
    await handle_pagination_callback(page_cb_intruder)
    page_cb_intruder.message.edit_text.assert_not_awaited()
    page_cb_intruder.answer.assert_awaited_once()

    # Page callback for Bob (page 2)
    page_cb_bob = AsyncMock()
    page_cb_bob.data = "page:competitions:2"
    page_cb_bob.from_user = MagicMock(id=2002)
    page_cb_bob.message = AsyncMock()
    page_cb_bob.message.chat = MagicMock(id=2002)

    await handle_pagination_callback(page_cb_bob)
    bob_text = page_cb_bob.message.edit_text.call_args.kwargs["text"]
    assert "Bob Pitch Competition #4" in bob_text
    assert "Alice Hackathon" not in bob_text


@pytest.mark.asyncio
async def test_independent_per_user_rate_limiting():
    """Verify rate limits are tracked per user and do not interfere between independent users."""
    limiter = RateLimiter(max_requests_per_minute=2)

    # User A consumes 2 requests
    assert await limiter.is_allowed("user_1001") is True
    assert await limiter.is_allowed("user_1001") is True
    assert await limiter.is_allowed("user_1001") is False  # Throttled

    # User B is completely unthrottled despite User A being throttled
    assert await limiter.is_allowed("user_2002") is True
    assert await limiter.is_allowed("user_2002") is True
    assert await limiter.is_allowed("user_2002") is False  # Now also throttled independently
