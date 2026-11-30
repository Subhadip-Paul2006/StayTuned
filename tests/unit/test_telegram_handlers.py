"""Unit tests for Telegram handlers and response formatters (OS-002)."""

import pytest
from unittest.mock import AsyncMock, MagicMock
from app.platforms.common.response_models import OpportunityItem, ResearchResponse
from app.platforms.telegram.formatters.response_formatter import format_opportunity_card, format_research_response
from app.platforms.telegram.handlers.categories import handle_category_selection
from app.platforms.telegram.handlers.menu import handle_show_about, handle_show_categories, handle_show_main_menu
from app.platforms.telegram.handlers.start import get_welcome_message, handle_start_command


def test_welcome_message_public():
    msg = get_welcome_message()
    assert "Welcome to Opportunity Scout!" in msg
    assert "Zero persistent storage" in msg or "Zero tracking" in msg


@pytest.mark.asyncio
async def test_handle_start_command():
    mock_message = AsyncMock()
    await handle_start_command(mock_message)
    mock_message.answer.assert_called_once()
    call_kwargs = mock_message.answer.call_args.kwargs
    assert "Welcome to Opportunity Scout!" in call_kwargs["text"]
    assert call_kwargs["parse_mode"] == "HTML"


@pytest.mark.asyncio
async def test_navigation_handlers():
    mock_cb = AsyncMock()
    mock_cb.message = AsyncMock()
    mock_cb.data = "menu:categories"

    await handle_show_categories(mock_cb)
    mock_cb.message.edit_text.assert_called_once()
    assert "Select an Opportunity Category" in mock_cb.message.edit_text.call_args.kwargs["text"]
    mock_cb.answer.assert_called_once()

    # Main menu handler
    mock_cb.message.edit_text.reset_mock()
    await handle_show_main_menu(mock_cb)
    mock_cb.message.edit_text.assert_called_once()
    assert "Main Menu" in mock_cb.message.edit_text.call_args.kwargs["text"]

    # About handler
    mock_cb.message.edit_text.reset_mock()
    await handle_show_about(mock_cb)
    mock_cb.message.edit_text.assert_called_once()
    assert "Zero Persistence" in mock_cb.message.edit_text.call_args.kwargs["text"]


@pytest.mark.asyncio
async def test_category_selection_handler():
    mock_cb = AsyncMock()
    mock_cb.message = AsyncMock()
    mock_cb.data = "cat:hackathons"

    await handle_category_selection(mock_cb)
    mock_cb.message.edit_text.assert_called_once()
    assert "Hackathons" in mock_cb.message.edit_text.call_args.kwargs["text"]


def test_format_opportunity_card():
    item = OpportunityItem(
        title="AI Global Hackathon 2026",
        url="https://devpost.com/hackathons/ai-global-2026",
        category="hackathon",
        mode="Online",
        location="Worldwide",
        prize_pool="$50,000",
        registration_deadline="2026-12-15",
        is_verified_open=True,
        participation_fee="Free",
        ppo_or_internship="Yes",
    )
    card = format_opportunity_card(item, index=1)
    assert "#1 AI Global Hackathon 2026" in card
    assert "Verified Open" in card
    assert "$50,000" in card
    assert "https://devpost.com/hackathons/ai-global-2026" in card


def test_format_research_response():
    resp_empty = ResearchResponse(request_id="req_empty", category="hackathons", opportunities=[])
    formatted_empty = format_research_response(resp_empty)
    assert "No Active Opportunities Found" in formatted_empty

    resp_error = ResearchResponse(request_id="req_err", error_message="Network timeout")
    formatted_err = format_research_response(resp_error)
    assert "Research Failed" in formatted_err
