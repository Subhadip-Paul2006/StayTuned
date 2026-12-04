"""Cross-platform standardized response data models for Opportunity Scout."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class JobStatus(str, Enum):
    """Terminal lifecycle states for a research job (OS-015)."""

    COMPLETED = "COMPLETED"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class SourceOutcome(str, Enum):
    """Distinct per-source diagnostic outcomes (OS-016)."""

    FETCHED_WITH_CONTENT = "FETCHED_WITH_CONTENT"
    FETCHED_EMPTY = "FETCHED_EMPTY"
    EXTRACTED_WITH_RESULTS = "EXTRACTED_WITH_RESULTS"
    EXTRACTED_WITHOUT_RESULTS = "EXTRACTED_WITHOUT_RESULTS"
    VERIFIED_WITH_RESULTS = "VERIFIED_WITH_RESULTS"
    BLOCKED_403 = "BLOCKED_403"
    TIMEOUT = "TIMEOUT"
    BUDGET_LIMITED = "BUDGET_LIMITED"
    FAILED = "FAILED"


@dataclass
class SourceDiagnostic:
    """Structured per-source execution diagnostic record (OS-016)."""

    source_id: str
    source_name: str
    url: str
    duration_seconds: float = 0.0
    fetch_result: str = SourceOutcome.FAILED.value
    extraction_result: str = "NOT_RUN"
    verification_result: str = "NOT_RUN"
    outcome: str = SourceOutcome.FAILED.value
    extracted_count: int = 0
    verified_count: int = 0
    cache_result: str = "disabled"
    status_code: int = 0
    engine_used: str = ""
    failure_reason: Optional[str] = None


@dataclass
class OpportunityItem:
    """Individual discovered opportunity."""

    title: str
    url: str
    category: str  # hackathon, pitching, challenge, accelerator, incubation, etc.
    mode: str = "Unknown"  # online, offline, hybrid
    location: str = "Unknown"
    prize_pool: str = "Unknown"
    registration_deadline: str = "Unknown"
    is_verified_open: bool = False
    participation_fee: str = "Unknown"  # Free, Paid, or Unknown
    ppo_or_internship: str = "Unknown"  # Yes, No, or Unknown
    source_name: str = "Direct Link"
    description: str = ""
    event_date: str = "Unknown"
    event_end_date: str = "Unknown"
    organizer: str = "Unknown"
    opportunity_subtype: str = "Unknown"
    grant_amount: str = "Unknown"
    eligibility: str = "Unknown"
    geography: str = "Unknown"
    application_channel: str = "Unknown"
    field_evidence: Dict[str, Any] = field(default_factory=dict)


@dataclass
class VerificationDiagnostics:
    """Detailed verification & rejection-reason telemetry for a research run (OS-018)."""

    raw_discovered: int = 0
    unique_after_dedup: int = 0
    parsed: int = 0
    rejected_category_mismatch: int = 0
    rejected_stale: int = 0
    rejected_past_deadline: int = 0
    rejected_explicit_closed: int = 0
    rejected_missing_evidence: int = 0
    rejected_ambiguous_status: int = 0
    extraction_errors: int = 0
    passed_freshness: int = 0
    passed_evidence: int = 0
    final_verified_open: int = 0


@dataclass
class ResearchResponse:
    """Standardized result returned from a research run."""

    request_id: str
    category: Optional[str] = None
    opportunities: List[OpportunityItem] = field(default_factory=list)
    error_message: Optional[str] = None
    warnings: List[str] = field(default_factory=list)
    execution_time_seconds: float = 0.0
    timestamp: float = field(default_factory=time.time)
    status: str = JobStatus.COMPLETED.value
    sources_selected: int = 0
    sources_succeeded: int = 0
    sources_failed: int = 0
    sources_fetched_with_content: int = 0
    sources_blocked_or_timed_out: int = 0
    sources_extracted: int = 0
    opportunities_extracted: int = 0
    opportunities_verified: int = 0
    ai_requests_made: int = 0
    groq_browser_search_calls_made: int = 0
    groq_extraction_calls_made: int = 0
    tavily_requests_made: int = 0
    ai_budget_snapshot: Dict[str, int] = field(default_factory=dict)
    verification_diagnostics: VerificationDiagnostics = field(default_factory=VerificationDiagnostics)
    source_diagnostics: List[SourceDiagnostic] = field(default_factory=list)

    @property
    def total_count(self) -> int:
        return len(self.opportunities)

    @property
    def is_success(self) -> bool:
        return self.error_message is None and self.status in (
            JobStatus.COMPLETED.value,
            JobStatus.PARTIAL.value,
        )
