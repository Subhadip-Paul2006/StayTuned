"""Pydantic schemas for structured AI opportunity extraction (with Pydantic v1/v2 compatibility)."""

from __future__ import annotations

from typing import Any, Dict, List
from pydantic import BaseModel, Field

from app.opportunities.schemas import FieldEvidence


class _CompatBaseModel(BaseModel):
    """Provides Pydantic v1/v2 compatibility for `model_validate` and `model_dump`."""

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


class ExtractedOpportunity(_CompatBaseModel):
    """Structured opportunity extracted by Google Gemma 4 from webpage evidence."""

    title: str = Field(description="Official event or program name")
    category: str = Field(
        default="hackathons",
        description="Category: hackathons, competitions, grants, ideathons, startup_opportunities, internships_ppo",
    )
    opportunity_subtype: str = Field(
        default="online_hackathon",
        description="Normalized subtype (e.g., online_hackathon, coding_competition, grant, startup_pitch_competition, internship)",
    )
    participation_mode: str = Field(
        default="Unknown",
        description="Participation mode: Online, Offline, Hybrid, or Unknown",
    )
    participation_fee: str = Field(
        default="Unknown",
        description="Participation fee: Free, Paid, or Unknown",
    )
    ppo_or_internship: str = Field(
        default="Unknown",
        description="PPO or Internship opportunities offered: Yes, No, or Unknown",
    )
    eligibility: str = Field(
        default="Unknown",
        description="Eligibility criteria (students, startups, developers, or Unknown)",
    )
    geography: str = Field(
        default="Global",
        description="Geographic coverage or restriction (Global, India, US, EU, etc.)",
    )
    team_size_restrictions: str = Field(
        default="Unknown",
        description="Team size limits (e.g., 1-4 members) or Unknown",
    )
    location: str = Field(
        default="Unknown",
        description="Geographic location or venue, or Online / Unknown",
    )
    prize_pool: str = Field(
        default="Unknown",
        description="Total prize amount, grants, or Unknown",
    )
    cash_prize: str = Field(
        default="Unknown",
        description="Cash prize component or Unknown",
    )
    grant_amount: str = Field(
        default="Unknown",
        description="Grant or seed funding amount or Unknown",
    )
    investment_or_equity: str = Field(
        default="Unknown",
        description="Investment/equity offer or Unknown",
    )
    cloud_credits_or_perks: str = Field(
        default="Unknown",
        description="Cloud credits or non-cash perks or Unknown",
    )
    non_cash_benefits: str = Field(
        default="Unknown",
        description="Mentorship, incubation, travel, or other non-cash benefits",
    )
    registration_start_date: str = Field(
        default="Unknown",
        description="Registration opening date in YYYY-MM-DD or Unknown",
    )
    registration_deadline: str = Field(
        default="Unknown",
        description="Application/registration deadline date in YYYY-MM-DD or Unknown",
    )
    event_date: str = Field(
        default="Unknown",
        description="Actual event/hackathon start date in YYYY-MM-DD or Unknown",
    )
    event_end_date: str = Field(
        default="Unknown",
        description="Actual event/hackathon end date in YYYY-MM-DD or Unknown",
    )
    timezone_info: str = Field(
        default="Unknown",
        description="Timezone for deadlines (e.g., IST, UTC, AoE, PST) or Unknown",
    )
    city: str = Field(default="Unknown", description="Event city or Unknown")
    state: str = Field(default="Unknown", description="Event state/province or Unknown")
    country: str = Field(default="Unknown", description="Event country or Unknown")
    venue: str = Field(default="Unknown", description="Event physical venue or Unknown")
    organizer: str = Field(default="Unknown", description="Event organizer name or Unknown")
    prize_currency: str = Field(default="Unknown", description="Prize currency code/symbol or Unknown")
    official_source_url: str = Field(
        default="",
        description="Direct link to official organiser event registration or announcement",
    )
    evidence_snippet: str = Field(
        default="",
        description="Exact quote or text excerpt from the source text grounding these facts",
    )
    field_evidence: Dict[str, FieldEvidence] = Field(
        default_factory=dict,
        description="Per-field provenance, evidence excerpt, and verification status",
    )


class ExtractionResult(_CompatBaseModel):
    """Container for batch opportunity extraction output from Gemma 4."""

    opportunities: List[ExtractedOpportunity] = Field(default_factory=list)
    reasoning_summary: str = Field(
        default="",
        description="Concise factual explanation of extraction decisions",
    )
