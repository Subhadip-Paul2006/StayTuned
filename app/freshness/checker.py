"""Evidence-based freshness checker for registration openness, rolling calls, and standing schemes (OS-005, OS-012)."""

from __future__ import annotations
from app.runtime.metrics import timed

import logging
import re
from datetime import timezone
from typing import Optional

from app.freshness.evidence import (
    CLOSED_EVIDENCE_PHRASES,
    FreshnessEvidence,
    OPEN_EVIDENCE_PHRASES,
    ROLLING_EVIDENCE_PHRASES,
    STANDING_SCHEME_PHRASES,
    UPCOMING_EVIDENCE_PHRASES,
)
from app.opportunities.enums import FreshnessStatus
from app.opportunities.schemas import Opportunity
from app.ai.validators.evidence_validator import _date_has_semantic_cue
from app.utils.dates import deadline_instant, get_current_time, is_expired, parse_date
from app.utils.urls import is_safe_url_reference as is_safe_url

logger = logging.getLogger("opportunity_scout.freshness.checker")


_GENERIC_CTA_TITLES = frozenset(
    {
        "apply now",
        "apply now for open challenge",
        "open challenge",
        "register now",
        "click here",
        "learn more",
        "view details",
        "submit now",
        "join now",
        "explore challenges",
        "apply here",
    }
)


def is_generic_cta_title(title: str) -> bool:
    """Return True if the opportunity title is merely a generic CTA button/banner."""
    norm = " ".join((title or "").lower().strip().split())
    if not norm:
        return True
    if norm in _GENERIC_CTA_TITLES:
        return True
    return bool(
        len(norm.split()) <= 6
        and norm.startswith(("apply now", "register now", "click here", "learn more", "submit now"))
    )


class FreshnessChecker:
    """Evaluates whether an opportunity is currently OPEN, UPCOMING, ROLLING, CLOSED, EXPIRED, or UNKNOWN."""

    def __init__(self, timezone_name: str = "Asia/Kolkata") -> None:
        self.timezone_name = timezone_name

    @timed("freshness")
    def evaluate_opportunity(
        self, opportunity: Opportunity, source_evidence_text: str = ""
    ) -> Opportunity:
        """Evaluate and attach strict FreshnessStatus to the opportunity."""
        if is_generic_cta_title(opportunity.title):
            logger.info("GENERIC_CTA_REJECTED: '%s' is not an identifiable opportunity name.", opportunity.title)
            opportunity.freshness_status = FreshnessStatus.UNKNOWN_STATUS
            return opportunity

        availability = (opportunity.field_evidence or {}).get('event_availability')
        if availability is not None and availability.status == 'VERIFIED_VALUE' and availability.structured_reference:
            from app.research.extractors.structured_evidence import reference_valid
            if availability.value in ('cancelled','postponed') and reference_valid(availability,opportunity.title,opportunity.official_source_url,'event_availability'):
                opportunity.freshness_status = FreshnessStatus.EXPIRED
                return opportunity
        structured_status = None
        status_evidence = (opportunity.field_evidence or {}).get('application_status')
        if status_evidence is not None and status_evidence.status == 'VERIFIED_VALUE' and status_evidence.structured_reference:
            from app.research.extractors.structured_evidence import reference_valid
            if reference_valid(status_evidence,opportunity.title,opportunity.official_source_url,'application_status'):
                structured_status = status_evidence.value
        if structured_status == 'closed':
            opportunity.freshness_status = FreshnessStatus.EXPIRED
            return opportunity
        evidence_text = self._event_evidence(opportunity.title, source_evidence_text or opportunity.evidence_summary or "")
        evidence_lower = evidence_text.lower()
        deadline_clean = (opportunity.registration_deadline or "").strip()
        deadline_lower = deadline_clean.lower()
        start_clean = (opportunity.registration_start_date or "").strip()
        start_lower = start_clean.lower()
        source_timezone = (
            opportunity.timezone_info
            if opportunity.timezone_info and opportunity.timezone_info.lower() != "unknown"
            else self.timezone_name
        )

        # Evidence from an unrelated card or page section cannot set this
        # opportunity's status. Preserve only title-bound, event-local text.
        if not evidence_text and structured_status != 'open':
            opportunity.registration_deadline = "Unknown"
            opportunity.registration_start_date = "Unknown"
            opportunity.freshness_status = FreshnessStatus.UNKNOWN_STATUS
            return opportunity

        # Rule 1: Check explicit closed indicators in evidence text
        if any(phrase in evidence_lower for phrase in CLOSED_EVIDENCE_PHRASES):
            logger.info("CLOSED/EXPIRED: Explicit closed indicator found for '%s'.", opportunity.title)
            # Keep backward compatibility with existing OS-005 test expecting EXPIRED on closed phrase
            opportunity.freshness_status = FreshnessStatus.EXPIRED
            return opportunity

        # Rule 2: Check explicit past deadline
        deadline_supported = self._field_supported(opportunity, "registration_deadline", deadline_clean, evidence_text)
        if deadline_clean and deadline_lower not in ("unknown", "rolling", "") and not deadline_supported:
            opportunity.registration_deadline = "Unknown"
            deadline_clean = "Unknown"
            deadline_lower = "unknown"
        if deadline_clean and deadline_lower not in ("unknown", "rolling", "") and deadline_supported:
            if deadline_instant(deadline_clean, source_timezone, end_of_day=True) is None:
                opportunity.registration_deadline = "Unknown"
                opportunity.freshness_status = FreshnessStatus.UNKNOWN_STATUS
                return opportunity
            if is_expired(deadline_clean, source_timezone):
                logger.info(
                    "EXPIRED: Opportunity '%s' deadline %s is past.",
                    opportunity.title,
                    deadline_clean,
                )
                opportunity.freshness_status = FreshnessStatus.EXPIRED
                return opportunity

        # Rule 3: Check explicit future registration start date (UPCOMING)
        start_supported = self._field_supported(
            opportunity, "registration_start_date", start_clean, evidence_text
        )
        if start_clean and start_lower not in ("unknown", "") and not start_supported:
            opportunity.registration_start_date = "Unknown"
            start_clean = "Unknown"
            start_lower = "unknown"
        if start_clean and start_lower not in ("unknown", "") and start_supported:
            start_dt = deadline_instant(start_clean, source_timezone, end_of_day=False)
            if start_dt is None:
                opportunity.registration_start_date = "Unknown"
                opportunity.freshness_status = FreshnessStatus.UNKNOWN_STATUS
                return opportunity
            if start_dt > get_current_time(source_timezone).astimezone(timezone.utc):
                # Registration start date is in the future
                opportunity.freshness_status = FreshnessStatus.UPCOMING
                return opportunity

        if any(phrase in evidence_lower for phrase in UPCOMING_EVIDENCE_PHRASES) and not any(
            phrase in evidence_lower for phrase in OPEN_EVIDENCE_PHRASES
        ):
            opportunity.freshness_status = FreshnessStatus.UPCOMING
            return opportunity

        # Rule 4: Check explicit rolling admission / continuous cohort
        if (
            (deadline_lower == "rolling" and deadline_supported)
            or any(phrase in evidence_lower for phrase in ROLLING_EVIDENCE_PHRASES)
        ):
            opportunity.freshness_status = FreshnessStatus.ROLLING
            return opportunity

        # A future deadline establishes that the call is not expired, but does
        # not establish that applications are currently accepting submissions.
        parsed_dt = parse_date(deadline_clean)
        if parsed_dt is not None and deadline_supported and not is_expired(deadline_clean, source_timezone):
            has_open_cta = structured_status == 'open' or any(phrase in evidence_lower for phrase in OPEN_EVIDENCE_PHRASES)
            opportunity.freshness_status = (
                FreshnessStatus.VERIFIED_OPEN if has_open_cta else FreshnessStatus.UNKNOWN_STATUS
            )
            return opportunity

        # Rule 6: Standing government scheme safeguard (OS-012 §12)
        # Never present an always-existing standing scheme description as an active open application
        # unless there is an explicit future deadline or an active open call phrase.
        is_standing = opportunity.is_standing_scheme or any(
            phrase in evidence_lower for phrase in STANDING_SCHEME_PHRASES
        )
        has_open_cta = structured_status == 'open' or any(phrase in evidence_lower for phrase in OPEN_EVIDENCE_PHRASES)

        if is_standing and not has_open_cta:
            opportunity.freshness_status = FreshnessStatus.UNKNOWN_STATUS
            return opportunity

        # Rule 7: Check explicit open call to action in evidence text
        if has_open_cta:
            opportunity.freshness_status = FreshnessStatus.VERIFIED_OPEN
            return opportunity

        # Rule 8: If no explicit deadline and no open CTA, status is UNKNOWN (never assume open)
        opportunity.freshness_status = FreshnessStatus.UNKNOWN_STATUS
        return opportunity

    def inspect_evidence(
        self, opportunity: Opportunity, source_evidence_text: str = ""
    ) -> FreshnessEvidence:
        """Inspect and return structured FreshnessEvidence explaining the opportunity's freshness."""
        event_evidence = self._event_evidence(
            opportunity.title, source_evidence_text or opportunity.evidence_summary or ""
        )
        evidence_lower = event_evidence.lower()
        deadline_clean = (opportunity.registration_deadline or "").strip()
        timezone_name = (
            opportunity.timezone_info
            if opportunity.timezone_info and opportunity.timezone_info.lower() != "unknown"
            else self.timezone_name
        )
        supported_deadline = self._field_supported(
            opportunity, "registration_deadline", deadline_clean, event_evidence
        )
        deadline = deadline_instant(deadline_clean, timezone_name, end_of_day=True)
        has_future_deadline = bool(
            supported_deadline and deadline and deadline > get_current_time(timezone_name).astimezone(timezone.utc)
        )

        closed_match = next((p for p in CLOSED_EVIDENCE_PHRASES if p in evidence_lower), "")
        open_match = next((p for p in OPEN_EVIDENCE_PHRASES if p in evidence_lower), "")
        rolling_match = next((p for p in ROLLING_EVIDENCE_PHRASES if p in evidence_lower), "")
        upcoming_match = next((p for p in UPCOMING_EVIDENCE_PHRASES if p in evidence_lower), "")
        standing_match = next((p for p in STANDING_SCHEME_PHRASES if p in evidence_lower), "")

        evaluated = self.evaluate_opportunity(opportunity, source_evidence_text=event_evidence)
        matched = closed_match or upcoming_match or rolling_match or open_match or standing_match

        return FreshnessEvidence(
            status=evaluated.freshness_status.value,
            has_explicit_future_deadline=has_future_deadline,
            has_open_cta=bool(open_match),
            has_rolling_indicator=(
                (deadline_clean.lower() == "rolling" and supported_deadline) or bool(rolling_match)
            ),
            has_upcoming_indicator=bool(upcoming_match),
            has_closed_indicator=bool(closed_match),
            is_standing_scheme_without_active_call=(
                (opportunity.is_standing_scheme or bool(standing_match))
                and not bool(open_match)
                and not has_future_deadline
            ),
            matched_phrase=matched,
        )

    @staticmethod
    def _event_evidence(title: str, evidence: str) -> str:
        """Bound freshness decisions to the paragraph containing the event title."""
        title = (title or "").strip()
        if not title or title.lower() not in (evidence or "").lower():
            return ""
        lowered = (evidence or "").lower()
        title_pos = lowered.find(title.lower())
        list_start = lowered.rfind("<li", 0, title_pos)
        list_end = lowered.find("</li>", title_pos)
        if list_start >= 0 and list_end >= 0:
            return evidence[list_start:list_end + len("</li>")]
        cards = list(re.finditer(r"<div\b[^>]*class\s*=\s*['\"][^'\"]*\bcard\b[^'\"]*['\"][^>]*>", evidence[:title_pos], re.I))
        if cards:
            card_start = cards[-1].start()
            depth = 0
            for tag in re.finditer(r"</?div\b[^>]*>", evidence[card_start:], re.I):
                depth += -1 if tag.group(0).startswith("</") else 1
                if depth == 0:
                    return evidence[card_start:card_start + tag.end()]
        lines = (evidence or "").splitlines()
        for index, line in enumerate(lines):
            if title.lower() in line.lower():
                start = index
                while start > 0 and lines[start - 1].strip():
                    start -= 1
                end = index + 1
                while end < len(lines) and lines[end].strip():
                    end += 1
                paragraph = " ".join(part.strip() for part in lines[start:end] if part.strip())
                if paragraph:
                    return paragraph
        lower = evidence.lower()
        pos = lower.find(title.lower())
        left, right = max(0, pos - 120), min(len(evidence), pos + len(title) + 500)
        return evidence[left:right]

    @staticmethod
    def _field_supported(opportunity: Opportunity, field: str, value: str, evidence: str) -> bool:
        if not value or value.lower() in {"unknown", "rolling"}:
            return value.lower() == "rolling" and "rolling" in evidence.lower()
        citation = (opportunity.field_evidence or {}).get(field)
        if citation is not None:
            status = (citation.status or "").upper()
            if status != "VERIFIED_VALUE":
                return False
            if citation.structured_reference:
                from app.research.extractors.structured_evidence import reference_valid
                return citation.value == value and reference_valid(citation, opportunity.title, opportunity.official_source_url, field)
            excerpt = (citation.evidence_excerpt or "").strip()
            cited_value = (citation.value or "").strip()
            return bool(
                citation.source_url
                and is_safe_url(citation.source_url)
                and excerpt
                and excerpt.lower() in evidence.lower()
                and opportunity.title.lower() in excerpt.lower()
                and cited_value.lower() == value.lower()
                and cited_value.lower() in excerpt.lower()
            )
        if value.lower() not in evidence.lower():
            return _date_has_semantic_cue(field, value, evidence)
        date_pos = evidence.lower().find(value.lower())
        if field == "registration_deadline":
            cues = r"registration\s+(?:deadline|closes?|ends?|due)|applications?\s+(?:close|closes|end|ends|deadline)|\bdeadline\b|apply\s+by|last\s+date\s+to\s+(?:apply|register)|submit\s+by"
        elif field == "registration_start_date":
            cues = r"applications?\s+(?:open|opens|start|starts)|registration\s+(?:opens?|begins?|starts?)"
        else:
            return False
        return any(abs(match.start() - date_pos) <= 140 for match in re.finditer(cues, evidence, re.I))
