"""Telegram message formatters for opportunities and research results."""

from __future__ import annotations
from app.runtime.metrics import timed

import html
from typing import Any, Dict, List

from app.opportunities.enums import FieldVerificationStatus
from app.platforms.common.response_models import JobStatus, OpportunityItem, ResearchResponse
from app.utils.urls import is_safe_url_reference as is_safe_url

MAX_TELEGRAM_MESSAGE_LENGTH = 4096


def _display_field(raw_value: str, field_name: str, field_evidence: Dict[str, Any]) -> str:
    """Format a metadata field using evidence status instead of raw 'Unknown'."""
    val = (raw_value or "").strip()
    ev = field_evidence.get(field_name) if isinstance(field_evidence, dict) else None
    status = None
    ev_val = None
    if ev is not None:
        status = getattr(ev, "status", None) if not isinstance(ev, dict) else ev.get("status")
        ev_val = getattr(ev, "value", None) if not isinstance(ev, dict) else ev.get("value")

    if status == FieldVerificationStatus.CONFLICTING_EVIDENCE.value:
        return "Conflicting sources"
    if status == FieldVerificationStatus.SOURCE_BLOCKED.value:
        return "Not verified"
    if status == FieldVerificationStatus.NOT_DISCLOSED.value:
        return "Not disclosed"
    if status == FieldVerificationStatus.NOT_APPLICABLE.value:
        return "Not applicable"
    if status == FieldVerificationStatus.VERIFIED_VALUE.value:
        if val and val.lower() != "unknown" and str(ev_val or "").strip().lower() == val.lower():
            return html.escape(val)
        return "Not verified"
    if val.lower() == "not applicable":
        return "Not applicable"
    if val and val.lower() != "unknown":
        return html.escape(val)
    return "Not verified"


_FUNDING_SUBTYPES = frozenset(
    {
        "grant",
        "government_grant",
        "funding_competition",
        "seed_funding",
        "prototype_grant",
        "research_grant",
        "public_procurement_challenge",
    }
)


def format_opportunity_card(item: OpportunityItem, index: int = 1) -> str:
    """Format an individual opportunity into an opportunity-type-aware Telegram card."""
    ev_map = getattr(item, "field_evidence", None) or {}
    title = html.escape(item.title)
    cat_lower = (item.category or "").strip().lower()
    subtype_lower = (getattr(item, "opportunity_subtype", "") or "").strip().lower()
    category = html.escape(item.category.capitalize())
    subtype_label = (
        html.escape(subtype_lower.replace("_", " ").title())
        if subtype_lower and subtype_lower != "unknown"
        else ""
    )

    verified_badge = "✅ <b>Verified Open</b>" if item.is_verified_open else "⏳ <b>Status: Unverified / Check Source</b>"

    # Safely escape official URL and enforce safe schemes
    if item.url and is_safe_url(item.url):
        safe_href = html.escape(item.url, quote=True)
        link_line = f"🔗 <a href='{safe_href}'><b>Official Link</b></a>"
    else:
        link_line = "🔗 <i>Official link unavailable or invalid</i>"

    is_funding_opp = (cat_lower == "grants") or (subtype_lower in _FUNDING_SUBTYPES)
    if is_funding_opp:
        raw_grant = (getattr(item, "grant_amount", "") or "").strip()
        funding_val = (
            _display_field(raw_grant, "grant_amount", ev_map)
            if raw_grant and raw_grant.lower() != "unknown"
            else _display_field(item.prize_pool, "prize_pool", ev_map)
        )
        eligible_loc = _display_field(getattr(item, "geography", "") or item.location, "geography", ev_map)
        eligibility = _display_field(getattr(item, "eligibility", "Unknown"), "eligibility", ev_map)
        deadline = _display_field(item.registration_deadline, "registration_deadline", ev_map)
        app_channel = (getattr(item, "application_channel", "") or "").strip()
        type_str = f"{category} ({subtype_label})" if subtype_label else category

        lines = [
            f"<b>#{index} {title}</b>",
            f"🏷 <b>Type:</b> {type_str}",
            f"💰 <b>Funding Available:</b> {funding_val}",
            f"🌍 <b>Eligible Location:</b> {eligible_loc}",
            f"👥 <b>Eligibility:</b> {eligibility}",
            f"📅 <b>Application Deadline:</b> {deadline}",
        ]
        if app_channel and app_channel.lower() != "unknown":
            lines.append(f"🖥 <b>Application:</b> {html.escape(app_channel)}")
        lines.append(f"🔍 {verified_badge}")
        lines.append(link_line)
    else:
        mode = _display_field(item.mode, "participation_mode", ev_map)
        raw_loc = (item.location or "").strip()
        if (not raw_loc or raw_loc.lower() == "unknown") and (item.mode or "").strip().lower() == "online":
            location = "Online"
        else:
            location = _display_field(item.location, "location", ev_map)

        prize = _display_field(item.prize_pool, "prize_pool", ev_map)
        deadline = _display_field(item.registration_deadline, "registration_deadline", ev_map)
        fee = _display_field(item.participation_fee, "participation_fee", ev_map)

        raw_ppo = (item.ppo_or_internship or "").strip()
        is_career_cat = cat_lower in ("internships_ppo", "internship", "career")
        has_explicit_ppo = bool(raw_ppo) and raw_ppo.lower() not in ("unknown", "no", "not disclosed", "not verified")
        show_ppo = is_career_cat or has_explicit_ppo

        fee_line = (
            f"💰 <b>Fee:</b> {fee} | 💼 <b>PPO/Internship:</b> {html.escape(raw_ppo) if has_explicit_ppo else _display_field(raw_ppo, 'ppo_internship_info', ev_map)}"
            if show_ppo
            else f"💰 <b>Fee:</b> {fee}"
        )
        cat_str = f"{category} ({subtype_label})" if subtype_label else category

        lines = [
            f"<b>#{index} {title}</b>",
            f"🏷 <b>Category:</b> {cat_str}",
            f"📍 <b>Mode:</b> {mode} | <b>Location:</b> {location}",
            f"🏆 <b>Prize Pool:</b> {prize}",
            f"📅 <b>Registration Deadline:</b> {deadline}",
            fee_line,
            f"🔍 {verified_badge}",
            link_line,
        ]

    if item.description:
        desc = html.escape(item.description[:200]) + ("..." if len(item.description) > 200 else "")
        lines.append(f"\n📝 <i>{desc}</i>")

    return "\n".join(lines)


@timed("formatting")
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
