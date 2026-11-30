"""Evidence-based freshness checker for registration openness and expiration."""

from __future__ import annotations

import logging
from typing import Optional

from app.opportunities.enums import FreshnessStatus
from app.opportunities.schemas import Opportunity
from app.utils.dates import is_expired, parse_date

logger = logging.getLogger("opportunity_scout.freshness.checker")

_CLOSED_PHRASES = [
    "registration closed",
    "registrations closed",
    "event concluded",
    "event ended",
    "applications closed",
    "application deadline passed",
    "no longer accepting",
    "past event",
]

_OPEN_PHRASES = [
    "register now",
    "apply now",
    "registration open",
    "registrations open",
    "apply today",
    "submit your project",
    "join hackathon",
]


class FreshnessChecker:
    """Evaluates whether an opportunity is currently open, expired, or unknown."""

    def __init__(self, timezone_name: str = "Asia/Kolkata") -> None:
        self.timezone_name = timezone_name

    def evaluate_opportunity(
        self, opportunity: Opportunity, source_evidence_text: str = ""
    ) -> Opportunity:
        """Evaluate and attach strict FreshnessStatus to the opportunity."""
        evidence_lower = (source_evidence_text or "").lower()

        # Rule 1: Check explicit past deadline
        if opportunity.registration_deadline and opportunity.registration_deadline.lower() not in ("unknown", ""):
            if is_expired(opportunity.registration_deadline, self.timezone_name):
                logger.info("EXPIRED: Opportunity '%s' deadline %s is past.", opportunity.title, opportunity.registration_deadline)
                opportunity.freshness_status = FreshnessStatus.EXPIRED
                return opportunity

        # Rule 2: Check explicit closed indicators in evidence text
        if any(phrase in evidence_lower for phrase in _CLOSED_PHRASES):
            logger.info("EXPIRED: Explicit closed indicator found for '%s'.", opportunity.title)
            opportunity.freshness_status = FreshnessStatus.EXPIRED
            return opportunity

        # Rule 3: Check explicit future deadline
        parsed_dt = parse_date(opportunity.registration_deadline)
        if parsed_dt is not None and not is_expired(opportunity.registration_deadline, self.timezone_name):
            opportunity.freshness_status = FreshnessStatus.VERIFIED_OPEN
            return opportunity

        # Rule 4: Check explicit open call to action in evidence text
        if any(phrase in evidence_lower for phrase in _OPEN_PHRASES):
            opportunity.freshness_status = FreshnessStatus.VERIFIED_OPEN
            return opportunity

        # Rule 5: If no explicit deadline and no open CTA, status is UNKNOWN (never assume open)
        opportunity.freshness_status = FreshnessStatus.UNKNOWN_STATUS
        return opportunity
