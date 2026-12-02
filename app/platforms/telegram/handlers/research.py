"""Telegram research execution and pagination handlers for Opportunity Scout."""

from __future__ import annotations

import asyncio
import html
import inspect
import logging
import time
from typing import Any, Dict, Optional

from app.platforms.common.request_context import RequestContext
from app.platforms.common.response_models import JobStatus, ResearchResponse
from app.platforms.telegram.formatters.response_formatter import format_research_response
from app.platforms.telegram.keyboards.pagination import get_pagination_keyboard
from app.runtime.cleanup import cleanup_request
from app.runtime.in_memory_task_manager import InMemoryTaskManager
from app.runtime.rate_limiter import RateLimiter
from app.services.research_service import ResearchService

logger = logging.getLogger("opportunity_scout.telegram.handlers.research")

try:
    from aiogram import F, Router
    from aiogram.fsm.context import FSMContext
    from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    _HAS_AIOGRAM = True
except ImportError:
    _HAS_AIOGRAM = False

router = Router(name="research") if _HAS_AIOGRAM else None

_GLOBAL_RESEARCH_SERVICE: Optional[ResearchService] = None
_GLOBAL_RATE_LIMITER: Optional[RateLimiter] = None
# Volatile in-memory cache for recent responses by chat_id (max 50, strictly in-memory)
_EPHEMERAL_PAGE_CACHE: Dict[str, ResearchResponse] = {}
# Volatile in-memory tracker for active per-user/chat jobs to prevent duplicate button-press runs
_ACTIVE_USER_JOBS: Dict[str, asyncio.Task[Any]] = {}


def get_research_service() -> ResearchService:
    global _GLOBAL_RESEARCH_SERVICE
    if _GLOBAL_RESEARCH_SERVICE is None:
        _GLOBAL_RESEARCH_SERVICE = ResearchService()
    return _GLOBAL_RESEARCH_SERVICE


def get_rate_limiter() -> RateLimiter:
    global _GLOBAL_RATE_LIMITER
    if _GLOBAL_RATE_LIMITER is None:
        _GLOBAL_RATE_LIMITER = RateLimiter(max_requests_per_minute=10)
    return _GLOBAL_RATE_LIMITER


def get_retry_keyboard(category: Optional[str]) -> Any:
    """Build an inline keyboard with a Retry button for failed or empty results."""
    retry_cb = f"cat:{category}" if category else "menu:research_all"
    if _HAS_AIOGRAM:
        builder = InlineKeyboardBuilder()
        builder.button(text="🔄 Retry", callback_data=retry_cb)
        builder.button(text="🎯 Categories", callback_data="menu:categories")
        builder.button(text="🏠 Main Menu", callback_data="menu:main")
        builder.adjust(2, 1)
        return builder.as_markup()
    return {
        "inline_keyboard": [
            [
                {"text": "🔄 Retry", "callback_data": retry_cb},
                {"text": "🎯 Categories", "callback_data": "menu:categories"},
            ],
            [{"text": "🏠 Main Menu", "callback_data": "menu:main"}],
        ]
    }


async def _safe_edit_text(
    message: Any,
    text: str,
    reply_markup: Any = None,
    parse_mode: str = "HTML",
    allow_answer_fallback: bool = False,
) -> bool:
    """Safely edit a Telegram message, handling Telegram API edit errors gracefully."""
    if message is None:
        return False
    try:
        kwargs: Dict[str, Any] = {"text": text, "parse_mode": parse_mode}
        if reply_markup is not None:
            kwargs["reply_markup"] = reply_markup
        await message.edit_text(**kwargs)
        return True
    except Exception as err:
        err_str = str(err).lower()
        if "message is not modified" in err_str:
            return True
        logger.debug("Telegram message.edit_text failed safely: %s", err)
        if allow_answer_fallback and hasattr(message, "answer"):
            try:
                ans_kwargs: Dict[str, Any] = {"text": text, "parse_mode": parse_mode}
                if reply_markup is not None:
                    ans_kwargs["reply_markup"] = reply_markup
                await message.answer(**ans_kwargs)
                return True
            except Exception as ans_err:
                logger.warning("Telegram message.answer fallback failed: %s", ans_err)
        return False


async def handle_trigger_research(
    callback_query: Any,
    state: Any = None,
    runtime: Any = None,
) -> None:
    """Handle user tapping a category or 'research_all' callback."""
    data = getattr(callback_query, "data", "")
    category = None
    if data.startswith("cat:"):
        category = data.split(":", 1)[1]

    user_id = str(getattr(callback_query.from_user, "id", "anon"))
    chat_id = str(getattr(callback_query.message.chat, "id", "anon"))
    job_key = f"{chat_id}:{user_id}"

    # Prevent duplicate concurrent jobs from repeated button presses
    existing_task = _ACTIVE_USER_JOBS.get(job_key)
    if existing_task is not None and not existing_task.done():
        await callback_query.answer(
            "⏳ A search is already in progress. Please wait for it to finish.",
            show_alert=False,
        )
        return

    # Rate limiting check
    limiter = getattr(runtime, "rate_limiter", None) or get_rate_limiter()
    if not await limiter.is_allowed(user_id):
        await callback_query.answer(
            "⏳ Rate limit reached. Please wait a moment before searching again.",
            show_alert=True,
        )
        return

    # Acknowledge callback query promptly
    await callback_query.answer()

    cat_title = (
        "Hackathons"
        if category == "hackathons"
        else (category.replace("_", " ").title() if category else "All Categories")
    )
    initial_stage = (
        "Selecting hackathon sources" if category == "hackathons" else f"Selecting {cat_title.lower()} sources"
    )

    last_progress_stage = initial_stage
    last_edit_ts = time.monotonic()
    job_terminated = False
    final_sent = False

    def _format_progress(stage: str) -> str:
        return (
            f"🎯 <b>{html.escape(cat_title)}</b>\n\n"
            f"⏳ <b>{html.escape(stage)}...</b>"
        )

    # Inform user of active stage-based research
    await _safe_edit_text(callback_query.message, _format_progress(initial_stage))

    async def on_progress(stage: str) -> None:
        nonlocal last_progress_stage, last_edit_ts
        if job_terminated or final_sent:
            return
        if stage == last_progress_stage:
            return
        now = time.monotonic()
        # Update on stage transitions, throttled to avoid Telegram flood limits
        if (now - last_edit_ts) < 0.8 and stage != "Preparing results":
            return
        last_progress_stage = stage
        last_edit_ts = now
        await _safe_edit_text(callback_query.message, _format_progress(stage))

    # Read ephemeral filters from state if set
    filter_opts = {}
    if state and hasattr(state, "get_data"):
        state_data = await state.get_data()
        if "verified_only" in state_data:
            filter_opts["verified_only"] = state_data["verified_only"]
        if "free_only" in state_data:
            filter_opts["free_only"] = state_data["free_only"]
        if "mode" in state_data:
            filter_opts["mode"] = state_data["mode"]

    # Construct ephemeral RequestContext
    ctx = RequestContext(
        platform="telegram",
        user_id=user_id,
        chat_id=chat_id,
        category=category,
        filters=filter_opts,
    )

    service = getattr(runtime, "research_service", None) or get_research_service()

    async def _run_research_job() -> None:
        nonlocal job_terminated, final_sent
        response: Optional[ResearchResponse] = None
        try:
            # Pass progress_callback only if the service's execute_research accepts it
            exec_fn = service.execute_research
            try:
                sig = inspect.signature(exec_fn)
                accepts_progress = "progress_callback" in sig.parameters or any(
                    p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
                )
            except (ValueError, TypeError):
                accepts_progress = False

            if accepts_progress:
                response = await exec_fn(ctx, progress_callback=on_progress)
            else:
                response = await exec_fn(ctx)
        except asyncio.CancelledError:
            ctx.cancel()
            response = ResearchResponse(
                request_id=ctx.request_id,
                category=category,
                opportunities=[],
                error_message="Research job was cancelled.",
                status=JobStatus.CANCELLED.value,
            )
            raise
        except Exception as err:
            logger.error("Telegram research handler error: %s", err)
            response = ResearchResponse(
                request_id=ctx.request_id,
                category=category,
                opportunities=[],
                error_message="Research could not be completed right now. Please try again.",
                status=JobStatus.FAILED.value,
            )
        finally:
            job_terminated = True
            cleanup_request(ctx)
            _ACTIVE_USER_JOBS.pop(job_key, None)

        # Store ephemeral result in volatile RAM cache for in-memory pagination
        cache_key = f"{chat_id}:{user_id}"
        if response.is_success and response.total_count > 0:
            _EPHEMERAL_PAGE_CACHE[cache_key] = response
            _EPHEMERAL_PAGE_CACHE[chat_id] = response  # Backward compatibility for chat-only lookup
            if len(_EPHEMERAL_PAGE_CACHE) > 100:
                oldest_key = next(iter(_EPHEMERAL_PAGE_CACHE))
                _EPHEMERAL_PAGE_CACHE.pop(oldest_key, None)

        # Format output
        formatted = format_research_response(response, page=1)
        total_pages = max(1, (response.total_count + 2) // 3)

        reply_markup = None
        if total_pages > 1 and response.is_success:
            reply_markup = get_pagination_keyboard(
                current_page=1, total_pages=total_pages, category=category or "all"
            )
        elif not response.is_success or response.total_count == 0:
            reply_markup = get_retry_keyboard(category)

        if not final_sent:
            final_sent = True
            await _safe_edit_text(
                callback_query.message,
                text=formatted,
                reply_markup=reply_markup,
                parse_mode="HTML",
                allow_answer_fallback=True,
            )

    task_manager = getattr(runtime, "task_manager", None)
    if isinstance(task_manager, InMemoryTaskManager):
        task = await task_manager.spawn_task(ctx.request_id, _run_research_job)
        _ACTIVE_USER_JOBS[job_key] = task
        return

    # Fallback for unit/mocked contexts without an InMemoryTaskManager
    current_task = asyncio.current_task()
    if current_task is not None:
        _ACTIVE_USER_JOBS[job_key] = current_task
    try:
        await _run_research_job()
    except asyncio.CancelledError:
        pass


async def handle_pagination_callback(callback_query: Any) -> None:
    """Handle pagination clicks (page:<category>:<num> and page:noop)."""
    data = getattr(callback_query, "data", "")

    if data == "page:noop":
        await callback_query.answer()
        return

    parts = data.split(":")
    if len(parts) < 3:
        await callback_query.answer()
        return

    category = parts[1]
    try:
        page_num = int(parts[2])
    except ValueError:
        await callback_query.answer()
        return

    user_id = str(getattr(callback_query.from_user, "id", "anon"))
    chat_id = str(getattr(callback_query.message.chat, "id", "anon"))
    cache_key = f"{chat_id}:{user_id}"
    response = _EPHEMERAL_PAGE_CACHE.get(cache_key) or _EPHEMERAL_PAGE_CACHE.get(chat_id)

    if not response or not response.is_success:
        await callback_query.answer("⚠️ Session expired. Please run a new search.", show_alert=True)
        return

    total_pages = max(1, (response.total_count + 2) // 3)
    page_num = max(1, min(page_num, total_pages))

    formatted = format_research_response(response, page=page_num)
    reply_markup = get_pagination_keyboard(current_page=page_num, total_pages=total_pages, category=category)

    await callback_query.message.edit_text(
        text=formatted,
        reply_markup=reply_markup,
        parse_mode="HTML",
    )
    await callback_query.answer()


if _HAS_AIOGRAM and router:
    router.callback_query.register(handle_trigger_research, F.data.startswith("cat:"))
    router.callback_query.register(handle_trigger_research, F.data == "menu:research_all")
    router.callback_query.register(handle_pagination_callback, F.data.startswith("page:"))
