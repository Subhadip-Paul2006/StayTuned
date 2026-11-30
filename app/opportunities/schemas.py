"""Opportunity data schemas and filter criteria for Opportunity Scout."""

from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field

from app.opportunities.enums import FreshnessStatus, OpportunityCategory, ParticipationMode


class Opportunity(BaseModel):
    """Full opportunity domain model."""

    title: str
    category: str = OpportunityCategory.HACKATHONS.value
    participation_mode: str = ParticipationMode.UNKNOWN.value
    participation_fee: str = "Unknown"
    ppo_internship_info: str = "Unknown"
    eligibility: str = "Unknown"
    location: str = "Unknown"
    prize_pool: str = "Unknown"
    registration_deadline: str = "Unknown"
    announcement_date: str = "Unknown"
    official_source_url: str = ""
    freshness_status: FreshnessStatus = FreshnessStatus.UNKNOWN_STATUS
    evidence_summary: str = ""
    discovered_in_current_run: bool = True
    source_name: str = "Public Source"
    description: str = ""

    @property
    def is_verified_open(self) -> bool:
        return self.freshness_status == FreshnessStatus.VERIFIED_OPEN


class FilterCriteria(BaseModel):
    """Ephemeral user filter criteria for querying discovered opportunities."""

    category: Optional[str] = None
    participation_mode: Optional[str] = None  # Online, Offline, Hybrid
    free_only: bool = False
    ppo_only: bool = False
    keyword: Optional[str] = None
    verified_only: bool = True
