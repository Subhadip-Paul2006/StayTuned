"""Opportunity freshness verification evidence model and patterns (OS-005, OS-012)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List


CLOSED_EVIDENCE_PHRASES: List[str] = [
    "registration closed",
    "registrations closed",
    "event concluded",
    "event ended",
    "applications closed",
    "application closed",
    "application deadline passed",
    "no longer accepting",
    "past event",
    "submissions closed",
    "call closed",
]

OPEN_EVIDENCE_PHRASES: List[str] = [
    "open now",
    "register now",
    "apply now",
    "apply by",
    "registration open",
    "registrations open",
    "applications open",
    "application open",
    "apply today",
    "submit your project",
    "join hackathon",
    "open call",
    "accepting applications",
    "submit proposal",
]

ROLLING_EVIDENCE_PHRASES: List[str] = [
    "rolling basis",
    "rolling applications",
    "rolling admission",
    "rolling admissions",
    "open year-round",
    "open all year",
    "continuous intake",
    "evaluated on a rolling basis",
    "accepting applications on a rolling basis",
]

UPCOMING_EVIDENCE_PHRASES: List[str] = [
    "registration opens soon",
    "registrations open soon",
    "applications open soon",
    "opening soon",
    "coming soon",
    "launches on",
    "registration starts on",
]

STANDING_SCHEME_PHRASES: List[str] = [
    "scheme overview",
    "about the scheme",
    "standing programme",
    "general guidelines",
    "scheme guidelines",
    "policy framework",
]


@dataclass(frozen=True)
class FreshnessEvidence:
    """Structured evidence record explaining how an opportunity's FreshnessStatus was verified."""

    status: str
    has_explicit_future_deadline: bool = False
    has_open_cta: bool = False
    has_rolling_indicator: bool = False
    has_upcoming_indicator: bool = False
    has_closed_indicator: bool = False
    is_standing_scheme_without_active_call: bool = False
    matched_phrase: str = ""
