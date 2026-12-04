"""Opportunity domain enumerations and normalized taxonomy for Opportunity Scout."""

from __future__ import annotations

from enum import Enum
from typing import Dict, List, Set


class OpportunityCategory(str, Enum):
    """Canonical Telegram opportunity categories."""

    HACKATHONS = "hackathons"
    COMPETITIONS = "competitions"
    GRANTS = "grants"
    IDEATHONS = "ideathons"
    STARTUP_OPPORTUNITIES = "startup_opportunities"
    INTERNSHIPS_PPO = "internships_ppo"


LEGACY_CATEGORY_ALIASES: Dict[str, str] = {
    "startup_pitching": OpportunityCategory.STARTUP_OPPORTUNITIES.value,
    "innovation_challenges": OpportunityCategory.COMPETITIONS.value,
}


SIX_TELEGRAM_CATEGORIES: List[str] = [
    OpportunityCategory.HACKATHONS.value,
    OpportunityCategory.COMPETITIONS.value,
    OpportunityCategory.GRANTS.value,
    OpportunityCategory.IDEATHONS.value,
    OpportunityCategory.STARTUP_OPPORTUNITIES.value,
    OpportunityCategory.INTERNSHIPS_PPO.value,
]


class OpportunityFamily(str, Enum):
    """Top-level common opportunity taxonomy families (OS-012 §11)."""

    HACKATHON = "HACKATHON"
    COMPETITION = "COMPETITION"
    STARTUP_OPPORTUNITY = "STARTUP_OPPORTUNITY"
    GOVERNMENT_OPPORTUNITY = "GOVERNMENT_OPPORTUNITY"
    CAREER_OPPORTUNITY = "CAREER_OPPORTUNITY"


class OpportunitySubtype(str, Enum):
    """Normalized opportunity subtypes across all five taxonomy families (OS-012 §11)."""

    # 1. HACKATHON
    ONLINE_HACKATHON = "online_hackathon"
    OFFLINE_HACKATHON = "offline_hackathon"
    HYBRID_HACKATHON = "hybrid_hackathon"
    CORPORATE_HACKATHON = "corporate_hackathon"
    GOVERNMENT_HACKATHON = "government_hackathon"
    UNIVERSITY_HACKATHON = "university_hackathon"

    # 2. COMPETITION
    CODING_COMPETITION = "coding_competition"
    AI_ML_COMPETITION = "ai_ml_competition"
    DATA_SCIENCE_COMPETITION = "data_science_competition"
    IDEATHON = "ideathon"
    INNOVATION_CHALLENGE = "innovation_challenge"

    # 3. STARTUP OPPORTUNITY
    STARTUP_PITCH_COMPETITION = "startup_pitch_competition"
    INVESTOR_PITCH_EVENT = "investor_pitch_event"
    DEMO_DAY = "demo_day"
    ACCELERATOR_APPLICATION = "accelerator_application"
    INCUBATOR_APPLICATION = "incubator_application"
    FOUNDER_FELLOWSHIP = "founder_fellowship"
    BUSINESS_PLAN_COMPETITION = "business_plan_competition"
    STARTUP_SHOWCASE = "startup_showcase"

    # 4. GOVERNMENT OPPORTUNITY
    GOVERNMENT_INNOVATION_CHALLENGE = "government_innovation_challenge"
    GRANT = "grant"
    SEED_FUNDING = "seed_funding"
    PROTOTYPE_FUNDING = "prototype_funding"
    RESEARCH_FUNDING = "research_funding"
    GOVERNMENT_PROCUREMENT = "government_procurement"
    PSU_INNOVATION_CHALLENGE = "psu_innovation_challenge"
    STARTUP_SCHEME = "startup_scheme"

    # 5. CAREER OPPORTUNITY
    INTERNSHIP = "internship"
    RESEARCH_INTERNSHIP = "research_internship"
    GRADUATE_PROGRAMME = "graduate_programme"
    APPRENTICESHIP = "apprenticeship"
    HIRING_CHALLENGE = "hiring_challenge"
    PPO_OPPORTUNITY = "ppo_opportunity"
    ENTRY_LEVEL_STARTUP_JOB = "entry_level_startup_job"


SUBTYPE_TO_FAMILY: Dict[str, OpportunityFamily] = {
    # HACKATHON
    OpportunitySubtype.ONLINE_HACKATHON.value: OpportunityFamily.HACKATHON,
    OpportunitySubtype.OFFLINE_HACKATHON.value: OpportunityFamily.HACKATHON,
    OpportunitySubtype.HYBRID_HACKATHON.value: OpportunityFamily.HACKATHON,
    OpportunitySubtype.CORPORATE_HACKATHON.value: OpportunityFamily.HACKATHON,
    OpportunitySubtype.GOVERNMENT_HACKATHON.value: OpportunityFamily.HACKATHON,
    OpportunitySubtype.UNIVERSITY_HACKATHON.value: OpportunityFamily.HACKATHON,
    # COMPETITION
    OpportunitySubtype.CODING_COMPETITION.value: OpportunityFamily.COMPETITION,
    OpportunitySubtype.AI_ML_COMPETITION.value: OpportunityFamily.COMPETITION,
    OpportunitySubtype.DATA_SCIENCE_COMPETITION.value: OpportunityFamily.COMPETITION,
    OpportunitySubtype.IDEATHON.value: OpportunityFamily.COMPETITION,
    OpportunitySubtype.INNOVATION_CHALLENGE.value: OpportunityFamily.COMPETITION,
    # STARTUP OPPORTUNITY
    OpportunitySubtype.STARTUP_PITCH_COMPETITION.value: OpportunityFamily.STARTUP_OPPORTUNITY,
    OpportunitySubtype.INVESTOR_PITCH_EVENT.value: OpportunityFamily.STARTUP_OPPORTUNITY,
    OpportunitySubtype.DEMO_DAY.value: OpportunityFamily.STARTUP_OPPORTUNITY,
    OpportunitySubtype.ACCELERATOR_APPLICATION.value: OpportunityFamily.STARTUP_OPPORTUNITY,
    OpportunitySubtype.INCUBATOR_APPLICATION.value: OpportunityFamily.STARTUP_OPPORTUNITY,
    OpportunitySubtype.FOUNDER_FELLOWSHIP.value: OpportunityFamily.STARTUP_OPPORTUNITY,
    OpportunitySubtype.BUSINESS_PLAN_COMPETITION.value: OpportunityFamily.STARTUP_OPPORTUNITY,
    OpportunitySubtype.STARTUP_SHOWCASE.value: OpportunityFamily.STARTUP_OPPORTUNITY,
    # GOVERNMENT OPPORTUNITY
    OpportunitySubtype.GOVERNMENT_INNOVATION_CHALLENGE.value: OpportunityFamily.GOVERNMENT_OPPORTUNITY,
    OpportunitySubtype.GRANT.value: OpportunityFamily.GOVERNMENT_OPPORTUNITY,
    OpportunitySubtype.SEED_FUNDING.value: OpportunityFamily.GOVERNMENT_OPPORTUNITY,
    OpportunitySubtype.PROTOTYPE_FUNDING.value: OpportunityFamily.GOVERNMENT_OPPORTUNITY,
    OpportunitySubtype.RESEARCH_FUNDING.value: OpportunityFamily.GOVERNMENT_OPPORTUNITY,
    OpportunitySubtype.GOVERNMENT_PROCUREMENT.value: OpportunityFamily.GOVERNMENT_OPPORTUNITY,
    OpportunitySubtype.PSU_INNOVATION_CHALLENGE.value: OpportunityFamily.GOVERNMENT_OPPORTUNITY,
    OpportunitySubtype.STARTUP_SCHEME.value: OpportunityFamily.GOVERNMENT_OPPORTUNITY,
    # CAREER OPPORTUNITY
    OpportunitySubtype.INTERNSHIP.value: OpportunityFamily.CAREER_OPPORTUNITY,
    OpportunitySubtype.RESEARCH_INTERNSHIP.value: OpportunityFamily.CAREER_OPPORTUNITY,
    OpportunitySubtype.GRADUATE_PROGRAMME.value: OpportunityFamily.CAREER_OPPORTUNITY,
    OpportunitySubtype.APPRENTICESHIP.value: OpportunityFamily.CAREER_OPPORTUNITY,
    OpportunitySubtype.HIRING_CHALLENGE.value: OpportunityFamily.CAREER_OPPORTUNITY,
    OpportunitySubtype.PPO_OPPORTUNITY.value: OpportunityFamily.CAREER_OPPORTUNITY,
    OpportunitySubtype.ENTRY_LEVEL_STARTUP_JOB.value: OpportunityFamily.CAREER_OPPORTUNITY,
}

SUBTYPE_TO_TELEGRAM_CATEGORY: Dict[str, str] = {
    # HACKATHON -> hackathons
    OpportunitySubtype.ONLINE_HACKATHON.value: OpportunityCategory.HACKATHONS.value,
    OpportunitySubtype.OFFLINE_HACKATHON.value: OpportunityCategory.HACKATHONS.value,
    OpportunitySubtype.HYBRID_HACKATHON.value: OpportunityCategory.HACKATHONS.value,
    OpportunitySubtype.CORPORATE_HACKATHON.value: OpportunityCategory.HACKATHONS.value,
    OpportunitySubtype.GOVERNMENT_HACKATHON.value: OpportunityCategory.HACKATHONS.value,
    OpportunitySubtype.UNIVERSITY_HACKATHON.value: OpportunityCategory.HACKATHONS.value,
    # COMPETITION -> competitions or ideathons
    OpportunitySubtype.CODING_COMPETITION.value: OpportunityCategory.COMPETITIONS.value,
    OpportunitySubtype.AI_ML_COMPETITION.value: OpportunityCategory.COMPETITIONS.value,
    OpportunitySubtype.DATA_SCIENCE_COMPETITION.value: OpportunityCategory.COMPETITIONS.value,
    OpportunitySubtype.IDEATHON.value: OpportunityCategory.IDEATHONS.value,
    OpportunitySubtype.INNOVATION_CHALLENGE.value: OpportunityCategory.COMPETITIONS.value,
    # STARTUP OPPORTUNITY -> startup_opportunities
    OpportunitySubtype.STARTUP_PITCH_COMPETITION.value: OpportunityCategory.STARTUP_OPPORTUNITIES.value,
    OpportunitySubtype.INVESTOR_PITCH_EVENT.value: OpportunityCategory.STARTUP_OPPORTUNITIES.value,
    OpportunitySubtype.DEMO_DAY.value: OpportunityCategory.STARTUP_OPPORTUNITIES.value,
    OpportunitySubtype.ACCELERATOR_APPLICATION.value: OpportunityCategory.STARTUP_OPPORTUNITIES.value,
    OpportunitySubtype.INCUBATOR_APPLICATION.value: OpportunityCategory.STARTUP_OPPORTUNITIES.value,
    OpportunitySubtype.FOUNDER_FELLOWSHIP.value: OpportunityCategory.STARTUP_OPPORTUNITIES.value,
    OpportunitySubtype.BUSINESS_PLAN_COMPETITION.value: OpportunityCategory.STARTUP_OPPORTUNITIES.value,
    OpportunitySubtype.STARTUP_SHOWCASE.value: OpportunityCategory.STARTUP_OPPORTUNITIES.value,
    # GOVERNMENT OPPORTUNITY -> grants or competitions
    OpportunitySubtype.GOVERNMENT_INNOVATION_CHALLENGE.value: OpportunityCategory.COMPETITIONS.value,
    OpportunitySubtype.GRANT.value: OpportunityCategory.GRANTS.value,
    OpportunitySubtype.SEED_FUNDING.value: OpportunityCategory.GRANTS.value,
    OpportunitySubtype.PROTOTYPE_FUNDING.value: OpportunityCategory.GRANTS.value,
    OpportunitySubtype.RESEARCH_FUNDING.value: OpportunityCategory.GRANTS.value,
    OpportunitySubtype.GOVERNMENT_PROCUREMENT.value: OpportunityCategory.GRANTS.value,
    OpportunitySubtype.PSU_INNOVATION_CHALLENGE.value: OpportunityCategory.COMPETITIONS.value,
    OpportunitySubtype.STARTUP_SCHEME.value: OpportunityCategory.GRANTS.value,
    # CAREER OPPORTUNITY -> internships_ppo
    OpportunitySubtype.INTERNSHIP.value: OpportunityCategory.INTERNSHIPS_PPO.value,
    OpportunitySubtype.RESEARCH_INTERNSHIP.value: OpportunityCategory.INTERNSHIPS_PPO.value,
    OpportunitySubtype.GRADUATE_PROGRAMME.value: OpportunityCategory.INTERNSHIPS_PPO.value,
    OpportunitySubtype.APPRENTICESHIP.value: OpportunityCategory.INTERNSHIPS_PPO.value,
    OpportunitySubtype.HIRING_CHALLENGE.value: OpportunityCategory.INTERNSHIPS_PPO.value,
    OpportunitySubtype.PPO_OPPORTUNITY.value: OpportunityCategory.INTERNSHIPS_PPO.value,
    OpportunitySubtype.ENTRY_LEVEL_STARTUP_JOB.value: OpportunityCategory.INTERNSHIPS_PPO.value,
}

# Mapping from each Telegram category (and legacy alias) to matching categories/aliases
CATEGORY_COMPATIBILITY_MAP: Dict[str, Set[str]] = {
    "hackathons": {"hackathons", "hackathon"},
    "competitions": {"competitions", "competition", "innovation_challenges", "coding_competitions"},
    "innovation_challenges": {"innovation_challenges", "competitions", "ideathons"},
    "grants": {"grants", "grant", "funding", "government_grants", "seed_funding"},
    "ideathons": {"ideathons", "ideathon", "innovation_challenges"},
    "startup_opportunities": {"startup_opportunities", "startup_pitching", "accelerators", "incubators"},
    "startup_pitching": {"startup_pitching", "startup_opportunities"},
    "internships_ppo": {"internships_ppo", "internships", "ppo", "jobs"},
}


def map_subtype_to_telegram_category(subtype: str, default: str | None = None) -> str | None:
    """Map an opportunity subtype to one of the six canonical Telegram categories."""
    clean = (subtype or "").lower().replace("-", "_").strip()
    return SUBTYPE_TO_TELEGRAM_CATEGORY.get(clean, default)


def get_family_for_subtype(subtype: str) -> OpportunityFamily | None:
    """Return the family for a known subtype, or None when classification is unknown."""
    clean = (subtype or "").lower().replace("-", "_").strip()
    return SUBTYPE_TO_FAMILY.get(clean)


def get_family_for_category(category: str) -> OpportunityFamily | None:
    """Return the family established by a known catalog category, or None when unknown."""
    clean = LEGACY_CATEGORY_ALIASES.get((category or "").lower().strip(), (category or "").lower().strip())
    return {
        OpportunityCategory.HACKATHONS.value: OpportunityFamily.HACKATHON,
        OpportunityCategory.COMPETITIONS.value: OpportunityFamily.COMPETITION,
        OpportunityCategory.IDEATHONS.value: OpportunityFamily.COMPETITION,
        OpportunityCategory.STARTUP_OPPORTUNITIES.value: OpportunityFamily.STARTUP_OPPORTUNITY,
        OpportunityCategory.GRANTS.value: OpportunityFamily.GOVERNMENT_OPPORTUNITY,
        OpportunityCategory.INTERNSHIPS_PPO.value: OpportunityFamily.CAREER_OPPORTUNITY,
    }.get(clean)


class SourceAccessMethod(str, Enum):
    """Source access and retrieval policy classifications (OS-012 §9)."""

    OFFICIAL_API = "OFFICIAL_API"
    PUBLIC_HTML = "PUBLIC_HTML"
    PLAYWRIGHT_PUBLIC = "PLAYWRIGHT_PUBLIC"
    DISCOVERY_ONLY = "DISCOVERY_ONLY"
    MANUAL_LINK_ONLY = "MANUAL_LINK_ONLY"
    DISABLED_NEEDS_REVIEW = "DISABLED_NEEDS_REVIEW"


AUTOMATED_FETCH_ACCESS_METHODS: Set[str] = {
    SourceAccessMethod.OFFICIAL_API.value,
    SourceAccessMethod.PUBLIC_HTML.value,
    SourceAccessMethod.PLAYWRIGHT_PUBLIC.value,
}


class SourceAuthorityLevel(str, Enum):
    """Authority level of an opportunity source (OS-012 §9 & §12)."""

    OFFICIAL_GOVERNMENT = "official_government"
    OFFICIAL_ORGANISER = "official_organiser"
    OFFICIAL_PLATFORM = "official_platform"
    JOB_BOARD = "job_board"
    AGGREGATOR = "aggregator"


class ParticipationMode(str, Enum):
    """Event participation modality."""

    ONLINE = "Online"
    OFFLINE = "Offline"
    HYBRID = "Hybrid"
    UNKNOWN = "Unknown"


class FreshnessStatus(str, Enum):
    """Factual freshness and registration openness status (OS-012 §12)."""

    VERIFIED_OPEN = "verified_open"
    OPEN = "verified_open"  # Alias matching OS-005 & OS-012
    UPCOMING = "upcoming"
    ROLLING = "rolling"
    CLOSED = "closed"
    EXPIRED = "expired"
    UNKNOWN_STATUS = "unknown_status"
    UNKNOWN = "unknown_status"  # Alias matching OS-005 & OS-012


class FieldVerificationStatus(str, Enum):
    """Field-level evidence and uncertainty status (OS-017)."""

    VERIFIED_VALUE = "VERIFIED_VALUE"
    NOT_DISCLOSED = "NOT_DISCLOSED"
    NOT_FOUND = "NOT_FOUND"
    SOURCE_BLOCKED = "SOURCE_BLOCKED"
    CONFLICTING_EVIDENCE = "CONFLICTING_EVIDENCE"
    NOT_APPLICABLE = "NOT_APPLICABLE"
