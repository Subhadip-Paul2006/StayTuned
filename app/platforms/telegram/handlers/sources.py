"""Telegram source selection and ephemeral custom URL handlers."""

from __future__ import annotations

import logging
import time
from typing import Any

from app.platforms.common.request_context import RequestContext
from app.platforms.telegram.formatters.response_formatter import format_research_response
from app.platforms.telegram.handlers.research import cache_page_response
from app.platforms.telegram.keyboards.pagination import get_pagination_keyboard
from app.platforms.telegram.states import ResearchDialogState
from app.runtime.cleanup import cleanup_request
from app.utils.urls import is_safe_url_reference as is_safe_url
import asyncio
from app.runtime.in_memory_task_manager import InMemoryTaskManager, TaskManagerError

logger = logging.getLogger("opportunity_scout.telegram.handlers.sources")

try:
    from aiogram import F, Router
    from aiogram.fsm.context import FSMContext
    from aiogram.types import CallbackQuery, Message
    _HAS_AIOGRAM = True
except ImportError:
    _HAS_AIOGRAM = False

router = Router(name="sources") if _HAS_AIOGRAM else None


async def handle_custom_url_prompt(callback_query: Any, state: Any = None) -> None:
    """Prompt the user to enter a custom URL to research."""
    if state and hasattr(state, "set_state"):
        await state.set_state(ResearchDialogState.entering_custom_url)

    text = (
        "🌐 <b>Custom URL Research</b>\n\n"
        "Please reply with a valid public event or program URL (http:// or https://).\n\n"
        "<i>Our research engine will fetch the page, verify registration evidence, "
        "and extract opportunity details in memory for this single run.</i>"
    )
    await callback_query.message.edit_text(text=text, parse_mode="HTML")
    await callback_query.answer()


async def handle_custom_url_submitted(
    message: Any,
    state: Any = None,
    research_service: Any = None,
    runtime: Any = None,
) -> None:
    """Validate and research the user-submitted custom URL."""
    confirmed_at = time.monotonic()
    raw_url = (getattr(message, "text", "") or "").strip()

    if not is_safe_url(raw_url):
        await message.answer(
            "⚠️ <b>Invalid or Unsafe URL</b>\n\n"
            "Please provide a valid, public http:// or https:// URL. "
            "Localhost, private networks, and non-HTTP schemes are rejected for security.",
            parse_mode="HTML",
        )
        return

    # Read ephemeral filters from state if set
    filter_opts = {}
    if state and hasattr(state, "get_data"):
        state_data = await state.get_data()
        for k in ("verified_only", "free_only", "mode"):
            if k in state_data:
                filter_opts[k] = state_data[k]

    # Reset dialog FSM state back to normal
    if state and hasattr(state, "set_state"):
        await state.set_state(None)

    status_msg = await message.answer(
        "🔎 <b>Researching Custom URL...</b>\n\n"
        "Fetching page content, executing AI extraction, and verifying registration openness.",
        parse_mode="HTML",
    )

    user_id = str(getattr(message.from_user, "id", "anon"))
    chat_id = str(getattr(message.chat, "id", "anon"))
    ctx = RequestContext(
        platform="telegram",
        user_id=user_id,
        chat_id=chat_id,
        custom_urls=[raw_url],
        filters=filter_opts,
    )

    limiter = getattr(runtime, "rate_limiter", None)
    if runtime is not None and limiter is None:
        await status_msg.edit_text("⚠️ Research is unavailable right now. Please try again shortly.")
        cleanup_request(ctx)
        return
    if limiter is not None and not await limiter.is_allowed(user_id):
        await status_msg.edit_text("⏳ Rate limit reached. Please wait before searching again.")
        cleanup_request(ctx)
        return
    svc = research_service or getattr(runtime, "research_service", None)
    if svc is None:
        await status_msg.edit_text("⚠️ Research is unavailable right now. Please try again shortly.")
        cleanup_request(ctx)
        return
    async def run():
        return await asyncio.wait_for(
            svc.execute_research(ctx),
            timeout=float(getattr(getattr(runtime, "settings", None), "research_job_deadline_seconds", 45.0)),
        )
    try:
        task_manager = getattr(runtime, "task_manager", None)
        if runtime is None:
            # Injected service tests and direct library callers remain
            # synchronous; they do not create an unowned background task.
            response = await run()
        elif isinstance(task_manager, InMemoryTaskManager):
            task = await task_manager.spawn_task(ctx.request_id, run, deadline_at=confirmed_at + task_manager.max_job_seconds)
            response = await task
        else:
            await status_msg.edit_text("⚠️ Research is unavailable right now. Please try again shortly.")
            return
    except asyncio.CancelledError:
        ctx.cancel()
        raise
    except TaskManagerError:
        await status_msg.edit_text("⏳ Research is busy. Please try again shortly.")
        return
    except asyncio.TimeoutError:
        await status_msg.edit_text("⏱️ This custom URL search took too long. Please try again.")
        return
    except Exception:
        logger.exception("Custom URL research failed for request %s", ctx.request_id)
        await status_msg.edit_text("⚠️ Research could not complete this custom URL. Please try again later.")
        return
    finally:
        cleanup_request(ctx)

    page_token = None
    if response.is_success and response.total_count > 0:
        page_token = cache_page_response(chat_id, user_id, response, status_msg, "custom")

    total_pages = max(1, (response.total_count + 2) // 3)
    reply_markup = None
    if total_pages > 1 and response.is_success:
        reply_markup = get_pagination_keyboard(current_page=1, total_pages=total_pages, category="custom", token=page_token)

    formatted = format_research_response(response, page=1)
    await status_msg.edit_text(text=formatted, reply_markup=reply_markup, parse_mode="HTML")


if _HAS_AIOGRAM and router:
    router.callback_query.register(handle_custom_url_prompt, F.data == "menu:custom_url")
    router.message.register(handle_custom_url_submitted, ResearchDialogState.entering_custom_url)
