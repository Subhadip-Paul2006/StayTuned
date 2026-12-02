"""Cross-platform standardized response data models for Opportunity Scout."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional


class JobStatus(str, Enum):
    """Terminal lifecycle states for a research job (OS-015)."""

    COMPLETED = "COMPLETED"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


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
    ai_requests_made: int = 0

    @property
    def total_count(self) -> int:
        return len(self.opportunities)

    @property
    def is_success(self) -> bool:
        return self.error_message is None and self.status in (
            JobStatus.COMPLETED.value,
            JobStatus.PARTIAL.value,
        )
