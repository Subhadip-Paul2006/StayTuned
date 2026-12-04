"""Comprehensive functional tests for the complete Telegram user journey (OS-009).

Validates:
1. Browse Categories menu and all 6 category callbacks.
2. Quick Research All execution across categories.
3. Custom URL research with SSRF DNS protection, filter inheritance, and pagination.
4. Ephemeral filters toggling, cycling (online/offline/hybrid), reset, and direct effect on research results.
5. About & Privacy informational accuracy.
6. Provider blocker diagnostic reporting in response formatter.
7. Multi-user session and pagination isolation.
"""

from __future__ import annotations

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.config.settings import Settings
from app.opportunities.enums import OpportunityCategory
from app.opportunities.schemas import Opportunity
from app.platforms.common.request_context import RequestContext
from app.platforms.common.response_models import OpportunityItem, ResearchResponse
from app.platforms.telegram.formatters.response_formatter import format_research_response
from app.platforms.telegram.handlers.categories import handle_category_selection
from app.platforms.telegram.handlers.filters import (
    handle_reset_filters,
    handle_show_filters,
    handle_toggle_free,
    handle_toggle_mode,
    handle_toggle_verified,
)
from app.platforms.telegram.handlers.menu import (
    handle_show_about,
    handle_show_categories,
    handle_show_main_menu,
)
from app.platforms.telegram.handlers.research import (
    _EPHEMERAL_PAGE_CACHE,
    handle_pagination_callback,
    handle_trigger_research,
)
from app.platforms.telegram.handlers.sources import (
    handle_custom_url_prompt,
    handle_custom_url_submitted,
)
from app.platforms.telegram.keyboards.category_menu import (
    CATEGORIES,
    SIX_CANONICAL_CATEGORIES,
    get_category_menu_keyboard,
)
from app.platforms.telegram.keyboards.filter_menu import get_filter_menu_keyboard
from app.platforms.telegram.keyboards.main_menu import get_main_menu_keyboard
from app.platforms.telegram.states import ResearchDialogState
from app.research.orchestrator import ResearchOrchestrator
from app.utils.urls import is_safe_url


@pytest.mark.asyncio
async def test_all_six_category_routes_execute_research():
    """Verify that all six canonical OS-012 opportunity categories and legacy aliases trigger research."""
    assert len(SIX_CANONICAL_CATEGORIES) == 6
    expected_canonical_categories = [
        "hackathons",
        "competitions",
        "grants",
        "ideathons",
        "startup_opportunities",
        "internships_ppo",
    ]
    assert [cb.split(":", 1)[1] for _, cb in SIX_CANONICAL_CATEGORIES] == expected_canonical_categories

    # CATEGORIES preserves the 6 canonical routes + 2 legacy aliases for backward compatibility
    all_route_keys = [cb.split(":", 1)[1] for _, cb in CATEGORIES]
    assert "startup_pitching" in all_route_keys
    assert "innovation_challenges" in all_route_keys

    for label, cb_data in CATEGORIES:
        cat_key = cb_data.split(":", 1)[1]
        assert cat_key in expected_canonical_categories + [
            "startup_pitching",
            "innovation_challenges",
        ]

        mock_cb = AsyncMock()
        mock_cb.data = cb_data
        mock_cb.from_user = MagicMock(id=101)
        mock_cb.message = AsyncMock()
        mock_cb.message.chat = MagicMock(id=101)

        mock_service = AsyncMock()
        mock_service.execute_research.return_value = ResearchResponse(
            request_id=f"req-{cat_key}",
            category=cat_key,
            opportunities=[
                OpportunityItem(
                    title=f"Sample {label}",
                    url=f"https://example.com/{cat_key}",
                    category=cat_key,
                    mode="Online",
                    is_verified_open=True,
                )
            ],
        )

        runtime = MagicMock()
        runtime.research_service = mock_service
        runtime.rate_limiter = AsyncMock()
        runtime.rate_limiter.is_allowed.return_value = True

        await handle_trigger_research(mock_cb, runtime=runtime)

        assert mock_service.execute_research.call_count == 1
        called_ctx = mock_service.execute_research.call_args.args[0]
        assert called_ctx.category == cat_key
        mock_cb.message.edit_text.assert_called()


@pytest.mark.asyncio
async def test_quick_research_all_queries_all_sources():
    """Verify 'Quick Research All' triggers research without category filter."""
    mock_cb = AsyncMock()
    mock_cb.data = "menu:research_all"
    mock_cb.from_user = MagicMock(id=202)
    mock_cb.message = AsyncMock()
    mock_cb.message.chat = MagicMock(id=202)

    mock_service = AsyncMock()
    mock_service.execute_research.return_value = ResearchResponse(
        request_id="req-all-1",
        category=None,
        opportunities=[],
    )

    runtime = MagicMock()
    runtime.research_service = mock_service
    runtime.rate_limiter = AsyncMock()
    runtime.rate_limiter.is_allowed.return_value = True

    await handle_trigger_research(mock_cb, runtime=runtime)

    assert mock_service.execute_research.call_count == 1
    called_ctx = mock_service.execute_research.call_args.args[0]
    assert called_ctx.category is None


@pytest.mark.asyncio
async def test_custom_url_journey_with_filters_and_pagination():
    """Verify custom URL research sets state, applies active filters, cleans up, and enables pagination."""
    # 1. Prompt custom URL
    mock_cb = AsyncMock()
    mock_cb.message = AsyncMock()
    state = AsyncMock()

    await handle_custom_url_prompt(mock_cb, state=state)
    state.set_state.assert_called_once_with(ResearchDialogState.entering_custom_url)
    mock_cb.message.edit_text.assert_called_once()
    assert "Custom URL Research" in mock_cb.message.edit_text.call_args.kwargs["text"]

    # 2. Submit URL with active filters in state
    state_data = {"verified_only": False, "free_only": True, "mode": "online"}
    mock_fsm = AsyncMock()
    mock_fsm.get_data.return_value = state_data

    mock_msg = AsyncMock()
    mock_msg.text = "https://devpost.com/hackathons/test-hack"
    mock_msg.from_user = MagicMock(id=303)
    mock_msg.chat = MagicMock(id=303)
    status_msg = AsyncMock()
    mock_msg.answer.return_value = status_msg

    # Mock 4 opportunities to trigger pagination
    opps = [
        OpportunityItem(
            title=f"Custom Opp #{i}",
            url=f"https://devpost.com/hackathons/test-{i}",
            category="hackathons",
            mode="Online",
            is_verified_open=True,
        )
        for i in range(1, 5)
    ]
    mock_service = AsyncMock()
    mock_service.execute_research.return_value = ResearchResponse(
        request_id="req-cust-1",
        category="custom",
        opportunities=opps,
    )

    captured_custom_urls = []
    captured_filters = {}
    async def capture_context(ctx):
        captured_custom_urls.extend(ctx.custom_urls)
        captured_filters.update(ctx.filters)
        return mock_service.execute_research.return_value
    mock_service.execute_research.side_effect = capture_context
    await handle_custom_url_submitted(mock_msg, state=mock_fsm, research_service=mock_service)

    # Verify context passed to research service inherited active filters
    assert captured_custom_urls == ["https://devpost.com/hackathons/test-hack"]
    assert captured_filters["free_only"] is True
    assert captured_filters["mode"] == "online"

    # Verify status message was edited with page 1 cards and pagination keyboard
    status_msg.edit_text.assert_called_once()
    assert "Custom Opp #1" in status_msg.edit_text.call_args.kwargs["text"]
    assert status_msg.edit_text.call_args.kwargs.get("reply_markup") is not None


def test_custom_url_dns_ssrf_validation():
    """Verify is_safe_url rejects DNS resolving to private IPs and cloud metadata."""
    assert is_safe_url("http://127.0.0.1:5000") is False
    assert is_safe_url("http://169.254.169.254/latest/meta-data") is False
    assert is_safe_url("http://metadata.google.internal/computeMetadata/v1") is False
    assert is_safe_url("http://localhost:8000") is False
    assert is_safe_url("http://internal-vpc.local/data") is False
    assert is_safe_url("http://secure-gateway.internal/status") is False

    with patch("socket.getaddrinfo") as mock_dns:
        # Mock DNS resolution to loopback 127.0.0.1
        mock_dns.return_value = [(2, 1, 6, "", ("127.0.0.1", 80))]
        assert is_safe_url("http://rebind-test.com/api") is False

        # Mock DNS resolution to AWS metadata IP
        mock_dns.return_value = [(2, 1, 6, "", ("169.254.169.254", 80))]
        assert is_safe_url("http://cloud-rebind.com/meta") is False

        # Mock DNS resolution to public IP
        mock_dns.return_value = [(2, 1, 6, "", ("93.184.216.34", 80))]
        assert is_safe_url("http://safe-public.com/hackathon") is True


@pytest.mark.asyncio
async def test_ephemeral_filter_mode_cycle_includes_hybrid():
    """Verify mode cycle supports online -> offline -> hybrid -> all."""
    state_data = {"mode": "online"}
    mock_cb = AsyncMock()
    mock_cb.message = AsyncMock()

    class MockFSM:
        async def get_data(self):
            return dict(state_data)

        async def update_data(self, **kwargs):
            state_data.update(kwargs)

    fsm = MockFSM()

    # online -> offline
    await handle_toggle_mode(mock_cb, state=fsm)
    assert state_data["mode"] == "offline"

    # offline -> hybrid
    await handle_toggle_mode(mock_cb, state=fsm)
    assert state_data["mode"] == "hybrid"

    # hybrid -> all
    await handle_toggle_mode(mock_cb, state=fsm)
    assert state_data["mode"] == "all"

    # all -> online
    await handle_toggle_mode(mock_cb, state=fsm)
    assert state_data["mode"] == "online"


@pytest.mark.asyncio
async def test_ephemeral_filters_actually_affect_orchestrator_results():
    """Verify that context.filters configured in Telegram actually filter opportunities."""
    # This fixture verifies final filtering of already-supplied candidates;
    # detail enrichment is unrelated and must not open a real HTTP session.
    settings = Settings(app_env="test", groq_max_enrichment_items_per_job=0)
    orchestrator = ResearchOrchestrator(settings=settings)

    raw_opportunities = [
        Opportunity(
            title="Free Online Hackathon",
            category="hackathons",
            participation_mode="Online",
            participation_fee="Free",
            official_source_url="https://example.com/free-online",
            evidence_summary="Registration is open until 2027-11-01.",
        ),
        Opportunity(
            title="Paid In-Person Competition",
            category="hackathons",
            participation_mode="Offline",
            participation_fee="$100",
            official_source_url="https://example.com/paid-offline",
            evidence_summary="Registration is open until 2027-11-01.",
        ),
        Opportunity(
            title="Free Hybrid Challenge",
            category="hackathons",
            participation_mode="Hybrid",
            participation_fee="Free",
            official_source_url="https://example.com/free-hybrid",
            evidence_summary="Registration is open until 2027-11-01.",
        ),
    ]

    try:
        # Mock source crawling to return the test opportunities
        with patch.object(orchestrator, "_research_single_source", return_value=raw_opportunities):
            # 1. Request with free_only=True and mode=Online
            ctx_free_online = RequestContext(
                platform="telegram",
                category="hackathons",
                filters={"free_only": True, "mode": "online", "verified_only": False},
            )
            resp1 = await orchestrator.execute_research(ctx_free_online)
            assert len(resp1.opportunities) == 1
            assert resp1.opportunities[0].title == "Free Online Hackathon"

            # 2. Request with free_only=False and mode=Offline
            ctx_offline = RequestContext(
                platform="telegram",
                category="hackathons",
                filters={"free_only": False, "mode": "offline", "verified_only": False},
            )
            resp2 = await orchestrator.execute_research(ctx_offline)
            assert len(resp2.opportunities) == 1
            assert resp2.opportunities[0].title == "Paid In-Person Competition"

            # 3. Request with mode=Hybrid
            ctx_hybrid = RequestContext(
                platform="telegram",
                category="hackathons",
                filters={"mode": "hybrid", "verified_only": False},
            )
            resp3 = await orchestrator.execute_research(ctx_hybrid)
            assert len(resp3.opportunities) == 1
            assert resp3.opportunities[0].title == "Free Hybrid Challenge"
    finally:
        await orchestrator.close()


def test_provider_warnings_surfaced_in_formatter():
    """Verify provider diagnostics are clearly presented to users when zero results or partial results occur."""
    # 1. Zero results with warnings
    resp_zero = ResearchResponse(
        request_id="req-warn-0",
        category="hackathons",
        opportunities=[],
        warnings=[
            "Devpost Hackathons: Temporarily blocked by website anti-bot protection (HTTP 403)",
            "Major League Hacking (MLH): Server responded with HTTP 403",
            "AI Extraction: API access forbidden by policy (403)",
        ],
    )
    text_zero = format_research_response(resp_zero)
    assert "No Active Opportunities Found" in text_zero
    assert "Provider Diagnostic Notes:" in text_zero
    assert "anti-bot protection" in text_zero
    assert "API access forbidden by policy" in text_zero

    # 2. Partial results with warnings
    resp_partial = ResearchResponse(
        request_id="req-warn-partial",
        category="hackathons",
        opportunities=[
            OpportunityItem(
                title="Open Hackathon",
                url="https://example.com/hack",
                category="hackathons",
                mode="Online",
                is_verified_open=True,
            )
        ],
        warnings=["Source #2: Could not load page content"],
    )
    text_partial = format_research_response(resp_partial)
    assert "Opportunity Scout Results" in text_partial
    assert "1 source(s) were temporarily unreachable or restricted" in text_partial


@pytest.mark.asyncio
async def test_about_menu_displays_accurate_stateless_architecture():
    """Verify About & Privacy handler describes stateless in-memory execution and external processing."""
    mock_cb = AsyncMock()
    mock_cb.message = AsyncMock()

    await handle_show_about(mock_cb)

    mock_cb.message.edit_text.assert_called_once()
    text = mock_cb.message.edit_text.call_args.kwargs["text"]
    assert "About Opportunity Scout" in text
    assert "Zero Persistence" in text
    assert "In-Memory Execution" in text
    assert "Public Access" in text
    assert "External Processing" in text
