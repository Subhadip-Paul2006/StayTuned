"""Opportunity data schemas and filter criteria for Opportunity Scout (with Pydantic v1/v2 compatibility)."""

from __future__ import annotations

from typing import Any, Dict, Optional
from pydantic import BaseModel, Field

from app.opportunities.enums import (
    FieldVerificationStatus,
    FreshnessStatus,
    OpportunityCategory,
    OpportunityFamily,
    OpportunitySubtype,
    ParticipationMode,
    SourceAuthorityLevel,
)


class _CompatBaseModel(BaseModel):
    """Provides Pydantic v1/v2 compatibility helper methods (`model_validate`, `model_dump`)."""

    @classmethod
    def model_validate(cls, obj: Any) -> Any:
        if hasattr(super(), "model_validate"):
            return super().model_validate(obj)  # type: ignore[misc]
        if isinstance(obj, dict):
            return cls.parse_obj(obj)
        return cls.from_orm(obj)

    def model_dump(self, *args: Any, **kwargs: Any) -> Dict[str, Any]:
        if hasattr(super(), "model_dump"):
            return super().model_dump(*args, **kwargs)  # type: ignore[misc]
        return self.dict(*args, **kwargs)


class FieldEvidence(_CompatBaseModel):
    """Per-field provenance, evidence excerpt, and verification status (OS-017)."""

    value: Optional[str] = None
    source_url: str = ""
    evidence_excerpt: str = ""
    retrieved_at: str = ""
    extraction_method: str = ""
    status: str = FieldVerificationStatus.NOT_FOUND.value
    confidence: float = 0.0
    structured_reference: Dict[str, Any] = Field(default_factory=dict)


class Opportunity(_CompatBaseModel):
    """Full opportunity domain model supporting OS-012 taxonomy and richness requirements."""

    title: str
    category: str = OpportunityCategory.HACKATHONS.value
    opportunity_family: str = OpportunityFamily.HACKATHON.value
    opportunity_subtype: str = OpportunitySubtype.ONLINE_HACKATHON.value
    participation_mode: str = ParticipationMode.UNKNOWN.value
    participation_fee: str = "Unknown"  # Free, Paid, Unknown
    ppo_internship_info: str = "Unknown"
    eligibility: str = "Unknown"
    geography: str = "Global"
    team_size_restrictions: str = "Unknown"
    location: str = "Unknown"

    # Financial & benefit breakdown (OS-012 §12)
    prize_pool: str = "Unknown"
    cash_prize: str = "Unknown"
    grant_amount: str = "Unknown"
    investment_or_equity: str = "Unknown"
    cloud_credits_or_perks: str = "Unknown"
    non_cash_benefits: str = "Unknown"

    # Date & timezone differentiation (OS-012 §12)
    registration_start_date: str = "Unknown"
    registration_deadline: str = "Unknown"
    event_date: str = "Unknown"
    event_end_date: str = "Unknown"
    timezone_info: str = "Unknown"
    announcement_date: str = "Unknown"

    # Structured location & organizer details (OS-017)
    city: str = "Unknown"
    state: str = "Unknown"
    country: str = "Unknown"
    venue: str = "Unknown"
    organizer: str = "Unknown"
    prize_currency: str = "Unknown"

    # Source & authority attribution (OS-012 §12)
    official_source_url: str = ""
    discovery_source_url: str = ""
    source_id: str = ""
    source_name: str = "Public Source"
    source_authority: str = SourceAuthorityLevel.OFFICIAL_PLATFORM.value
    is_standing_scheme: bool = False

    freshness_status: FreshnessStatus = FreshnessStatus.UNKNOWN_STATUS
    evidence_summary: str = ""
    field_evidence: Dict[str, FieldEvidence] = Field(default_factory=dict)
    discovered_in_current_run: bool = True
    description: str = ""

    @property
    def is_verified_open(self) -> bool:
        return self.freshness_status in (
            FreshnessStatus.VERIFIED_OPEN,
            FreshnessStatus.ROLLING,
        )


class FilterCriteria(_CompatBaseModel):
    """Ephemeral user filter criteria for querying discovered opportunities."""

    category: Optional[str] = None
    opportunity_subtype: Optional[str] = None
    participation_mode: Optional[str] = None  # Online, Offline, Hybrid
    geography: Optional[str] = None
    free_only: bool = False
    ppo_only: bool = False
    include_rolling: bool = True
    include_upcoming: bool = False
    keyword: Optional[str] = None
    verified_only: bool = True
