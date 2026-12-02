"""Evidence-based freshness checker for registration openness, rolling calls, and standing schemes (OS-005, OS-012)."""

from __future__ import annotations

import logging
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
from app.utils.dates import is_expired, parse_date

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

    def evaluate_opportunity(
        self, opportunity: Opportunity, source_evidence_text: str = ""
    ) -> Opportunity:
        """Evaluate and attach strict FreshnessStatus to the opportunity."""
        if is_generic_cta_title(opportunity.title):
            logger.info("GENERIC_CTA_REJECTED: '%s' is not an identifiable opportunity name.", opportunity.title)
            opportunity.freshness_status = FreshnessStatus.UNKNOWN_STATUS
            return opportunity

        evidence_lower = (source_evidence_text or opportunity.evidence_summary or "").lower()
        deadline_clean = (opportunity.registration_deadline or "").strip()
        deadline_lower = deadline_clean.lower()
        start_clean = (opportunity.registration_start_date or "").strip()
        start_lower = start_clean.lower()

        # Rule 1: Check explicit closed indicators in evidence text
        if any(phrase in evidence_lower for phrase in CLOSED_EVIDENCE_PHRASES):
            logger.info("CLOSED/EXPIRED: Explicit closed indicator found for '%s'.", opportunity.title)
            # Keep backward compatibility with existing OS-005 test expecting EXPIRED on closed phrase
            opportunity.freshness_status = FreshnessStatus.EXPIRED
            return opportunity

        # Rule 2: Check explicit past deadline
        if deadline_clean and deadline_lower not in ("unknown", "rolling", ""):
            if is_expired(deadline_clean, self.timezone_name):
                logger.info(
                    "EXPIRED: Opportunity '%s' deadline %s is past.",
                    opportunity.title,
                    deadline_clean,
                )
                opportunity.freshness_status = FreshnessStatus.EXPIRED
                return opportunity

        # Rule 3: Check explicit future registration start date (UPCOMING)
        if start_clean and start_lower not in ("unknown", ""):
            start_dt = parse_date(start_clean)
            if start_dt is not None and not is_expired(start_clean, self.timezone_name):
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
            deadline_lower == "rolling"
            or any(phrase in evidence_lower for phrase in ROLLING_EVIDENCE_PHRASES)
        ):
            opportunity.freshness_status = FreshnessStatus.ROLLING
            return opportunity

        # Rule 5: Check explicit future registration deadline
        parsed_dt = parse_date(deadline_clean)
        if parsed_dt is not None and not is_expired(deadline_clean, self.timezone_name):
            opportunity.freshness_status = FreshnessStatus.VERIFIED_OPEN
            return opportunity

        # Rule 6: Standing government scheme safeguard (OS-012 §12)
        # Never present an always-existing standing scheme description as an active open application
        # unless there is an explicit future deadline or an active open call phrase.
        is_standing = opportunity.is_standing_scheme or any(
            phrase in evidence_lower for phrase in STANDING_SCHEME_PHRASES
        )
        has_open_cta = any(phrase in evidence_lower for phrase in OPEN_EVIDENCE_PHRASES)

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
        evidence_lower = (source_evidence_text or opportunity.evidence_summary or "").lower()
        deadline_clean = (opportunity.registration_deadline or "").strip()
        parsed_dt = parse_date(deadline_clean)
        has_future_deadline = parsed_dt is not None and not is_expired(
            deadline_clean, self.timezone_name
        )

        closed_match = next((p for p in CLOSED_EVIDENCE_PHRASES if p in evidence_lower), "")
        open_match = next((p for p in OPEN_EVIDENCE_PHRASES if p in evidence_lower), "")
        rolling_match = next((p for p in ROLLING_EVIDENCE_PHRASES if p in evidence_lower), "")
        upcoming_match = next((p for p in UPCOMING_EVIDENCE_PHRASES if p in evidence_lower), "")
        standing_match = next((p for p in STANDING_SCHEME_PHRASES if p in evidence_lower), "")

        evaluated = self.evaluate_opportunity(opportunity, source_evidence_text=source_evidence_text)
        matched = closed_match or upcoming_match or rolling_match or open_match or standing_match

        return FreshnessEvidence(
            status=evaluated.freshness_status.value,
            has_explicit_future_deadline=has_future_deadline,
            has_open_cta=bool(open_match),
            has_rolling_indicator=(deadline_clean.lower() == "rolling" or bool(rolling_match)),
            has_upcoming_indicator=bool(upcoming_match),
            has_closed_indicator=bool(closed_match),
            is_standing_scheme_without_active_call=(
                (opportunity.is_standing_scheme or bool(standing_match))
                and not bool(open_match)
                and not has_future_deadline
            ),
            matched_phrase=matched,
        )
