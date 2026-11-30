"""Pydantic schemas for structured AI opportunity extraction."""

from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel, Field


class ExtractedOpportunity(BaseModel):
    """Structured opportunity extracted by Google Gemma 4 from webpage evidence."""

    title: str = Field(description="Official event or program name")
    category: str = Field(
        default="hackathons",
        description="Category: hackathons, startup_pitching, innovation_challenges, startup_opportunities",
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
    location: str = Field(
        default="Unknown",
        description="Geographic location or venue, or Online / Unknown",
    )
    prize_pool: str = Field(
        default="Unknown",
        description="Total prize amount, grants, or Unknown",
    )
    registration_deadline: str = Field(
        default="Unknown",
        description="Deadline date in YYYY-MM-DD or Unknown",
    )
    official_source_url: str = Field(
        default="",
        description="Direct link to event registration or announcement",
    )
    evidence_snippet: str = Field(
        default="",
        description="Exact quote or text excerpt from the source text grounding these facts",
    )


class ExtractionResult(BaseModel):
    """Container for batch opportunity extraction output from Gemma 4."""

    opportunities: List[ExtractedOpportunity] = Field(default_factory=list)
    reasoning_summary: str = Field(
        default="",
        description="Concise factual explanation of extraction decisions",
    )
