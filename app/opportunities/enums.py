"""Opportunity domain enumerations for Opportunity Scout."""

from __future__ import annotations

from enum import Enum


class OpportunityCategory(str, Enum):
    """Canonical opportunity categories."""

    HACKATHONS = "hackathons"
    STARTUP_PITCHING = "startup_pitching"
    INNOVATION_CHALLENGES = "innovation_challenges"
    IDEATHONS = "ideathons"
    STARTUP_OPPORTUNITIES = "startup_opportunities"
    INTERNSHIPS_PPO = "internships_ppo"


class ParticipationMode(str, Enum):
    """Event participation modality."""

    ONLINE = "Online"
    OFFLINE = "Offline"
    HYBRID = "Hybrid"
    UNKNOWN = "Unknown"


class FreshnessStatus(str, Enum):
    """Factual freshness and registration openness status."""

    VERIFIED_OPEN = "verified_open"
    EXPIRED = "expired"
    UNKNOWN_STATUS = "unknown_status"
