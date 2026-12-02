"""Telegram message formatters for opportunities and research results."""

from __future__ import annotations

import html
from typing import List

from app.platforms.common.response_models import JobStatus, OpportunityItem, ResearchResponse
from app.utils.urls import is_safe_url

MAX_TELEGRAM_MESSAGE_LENGTH = 4096


def format_opportunity_card(item: OpportunityItem, index: int = 1) -> str:
    """Format an individual opportunity into an informative Telegram message card."""
    title = html.escape(item.title)
    category = html.escape(item.category.capitalize())
    mode = html.escape(item.mode)
    location = html.escape(item.location)
    prize = html.escape(item.prize_pool)
    deadline = html.escape(item.registration_deadline)
    fee = html.escape(item.participation_fee)
    ppo = html.escape(item.ppo_or_internship)
    verified_badge = "✅ <b>Verified Open</b>" if item.is_verified_open else "⏳ <b>Status: Unverified / Check Source</b>"

    # Safely escape official URL and enforce safe schemes
    if item.url and is_safe_url(item.url):
        safe_href = html.escape(item.url, quote=True)
        link_line = f"🔗 <a href='{safe_href}'><b>Official Link</b></a>"
    else:
        link_line = "🔗 <i>Official link unavailable or invalid</i>"

    lines = [
        f"<b>#{index} {title}</b>",
        f"🏷 <b>Category:</b> {category}",
        f"📍 <b>Mode:</b> {mode} | <b>Location:</b> {location}",
        f"🏆 <b>Prize Pool:</b> {prize}",
        f"📅 <b>Registration Deadline:</b> {deadline}",
        f"💰 <b>Fee:</b> {fee} | 💼 <b>PPO/Internship:</b> {ppo}",
        f"🔍 {verified_badge}",
        link_line,
    ]

    if item.description:
        desc = html.escape(item.description[:200]) + ("..." if len(item.description) > 200 else "")
        lines.append(f"\n📝 <i>{desc}</i>")

    return "\n".join(lines)


def format_research_response(response: ResearchResponse, page: int = 1, page_size: int = 3) -> str:
    """Format a paginated research response message within Telegram length limits."""
    if response.status == JobStatus.CANCELLED.value:
        return "🛑 <b>Research Cancelled</b>\n\n<i>This search was cancelled. Tap Retry to start again.</i>"

    if not response.is_success:
        err = html.escape(response.error_message or "An unexpected research error occurred.")
        return f"❌ <b>Research Failed</b>\n\n{err}\n\n<i>Please try again shortly.</i>"

    if response.total_count == 0:
        cat_str = f" for <b>{html.escape(response.category)}</b>" if response.category else ""
        diag_section = ""
        if response.warnings:
            warn_items = "\n".join(f"• <i>{html.escape(w)}</i>" for w in response.warnings[:3])
            diag_section = f"\n\n⚠️ <b>Provider Diagnostic Notes:</b>\n{warn_items}"

        return (
            f"🔍 <b>No Active Opportunities Found</b>{cat_str}\n\n"
            "We could not find currently open opportunities meeting the strict verification criteria."
            f"{diag_section}\n\n"
            "<i>Try adjusting ephemeral filters, searching again later, or testing a custom URL.</i>"
        )

    # Pagination slice
    start_idx = (page - 1) * page_size
    end_idx = start_idx + page_size
    items_slice = response.opportunities[start_idx:end_idx]

    partial_tag = " (Partial)" if response.status == JobStatus.PARTIAL.value else ""
    header = (
        f"🚀 <b>Opportunity Scout Results{partial_tag}</b>"
        f" ({response.total_count} found, showing {start_idx + 1}-{min(end_idx, response.total_count)})\n"
        f"⏱ <i>Execution time: {response.execution_time_seconds:.2f}s</i>\n\n"
    )

    cards = [format_opportunity_card(item, index=start_idx + i + 1) for i, item in enumerate(items_slice)]
    body = header + "\n\n───────────────────\n\n".join(cards)

    if response.warnings:
        body += f"\n\n⚠️ <i>Note: {len(response.warnings)} source(s) were temporarily unreachable or restricted.</i>"

    # Strictly clamp to Telegram's 4096 character limit
    if len(body) > MAX_TELEGRAM_MESSAGE_LENGTH:
        body = body[:MAX_TELEGRAM_MESSAGE_LENGTH - 40] + "\n\n<i>[Content truncated]</i>"

    return body
