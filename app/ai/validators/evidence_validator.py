"""Evidence-based validation ensuring AI outputs remain grounded in real source text (OS-003, OS-012)."""

from __future__ import annotations

import logging
import re
from typing import List, Set
from urllib.parse import urlparse

from app.ai.schemas.opportunity_output import ExtractedOpportunity
from app.opportunities.enums import OpportunitySubtype, SIX_TELEGRAM_CATEGORIES
from app.sources.registry import SUNSET_OR_EXCLUDED_DOMAINS
from app.utils.urls import is_safe_url

logger = logging.getLogger("opportunity_scout.ai.validators.evidence")

VALID_CATEGORIES: Set[str] = set(SIX_TELEGRAM_CATEGORIES) | {
    "startup_pitching",
    "innovation_challenges",
}

VALID_SUBTYPES: Set[str] = {s.value for s in OpportunitySubtype}

_EMPTY_LIKE_VALUES: Set[str] = {"", "none", "null", "n/a", "na", "unknown"}

_FINANCIAL_FIELDS = ("prize_pool", "cash_prize", "grant_amount")
_DATE_FIELDS = ("registration_deadline", "registration_start_date", "event_date")
_STRING_FIELDS_TO_COERCE = (
    "participation_mode",
    "participation_fee",
    "ppo_or_internship",
    "eligibility",
    "location",
    "geography",
    "team_size_restrictions",
    "prize_pool",
    "cash_prize",
    "grant_amount",
    "investment_or_equity",
    "cloud_credits_or_perks",
    "non_cash_benefits",
    "registration_start_date",
    "registration_deadline",
    "event_date",
    "timezone_info",
)


def _is_sunset_domain(url: str) -> bool:
    """Return True if URL targets a sunset or excluded domain (including subdomains)."""
    if not url:
        return False
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return False
    hostname = (parsed.hostname or "").lower().rstrip(".")
    if not hostname:
        return False
    for domain in SUNSET_OR_EXCLUDED_DOMAINS:
        clean_domain = domain.lower().rstrip(".")
        if hostname == clean_domain or hostname.endswith(f".{clean_domain}"):
            return True
    return False


class EvidenceValidator:
    """Validates extracted opportunities against source evidence and strips hallucinated claims."""

    def validate_opportunity(
        self, item: ExtractedOpportunity, source_text: str
    ) -> ExtractedOpportunity:
        """Ground extracted fields in source text, falling back to 'Unknown' when unverified."""
        source_raw = source_text or ""
        source_lower = source_raw.lower()
        source_no_commas = source_lower.replace(",", "")

        # 1. Category validation
        cat_clean = (item.category or "").lower().replace("-", "_").strip()
        if cat_clean not in VALID_CATEGORIES:
            logger.info("Normalizing unsupported category '%s' to 'hackathons'", item.category)
            item.category = "hackathons"
        else:
            item.category = cat_clean

        # 2. Subtype normalization
        subtype_clean = (
            (item.opportunity_subtype or "")
            .lower()
            .replace("-", "_")
            .replace(" ", "_")
            .strip()
        )
        if subtype_clean in VALID_SUBTYPES:
            item.opportunity_subtype = subtype_clean
        else:
            if subtype_clean not in _EMPTY_LIKE_VALUES:
                logger.info(
                    "Normalizing unrecognized opportunity_subtype '%s' to 'Unknown'",
                    item.opportunity_subtype,
                )
            item.opportunity_subtype = "Unknown"

        # 3. Check title groundedness
        title_clean = (item.title or "").strip()
        if title_clean.lower() not in source_lower and not any(
            w in source_lower for w in title_clean.lower().split() if len(w) > 4
        ):
            logger.warning("Opportunity title '%s' has weak groundedness in source text.", item.title)

        # 4. Missing / empty / null / n/a strings coerced to Unknown
        for attr in _STRING_FIELDS_TO_COERCE:
            raw_val = getattr(item, attr, "")
            val = raw_val.strip() if isinstance(raw_val, str) else ""
            if val.lower() in _EMPTY_LIKE_VALUES:
                setattr(item, attr, "Unknown")
            else:
                setattr(item, attr, val)

        # 5. Ground financial fields (prize_pool, cash_prize, grant_amount)
        for field in _FINANCIAL_FIELDS:
            val = getattr(item, field, "Unknown")
            if val.lower() in _EMPTY_LIKE_VALUES:
                setattr(item, field, "Unknown")
                continue

            val_no_commas = val.lower().replace(",", "")
            numeric_tokens = re.findall(r"\d+(?:\.\d+)?", val_no_commas)
            if numeric_tokens:
                if not any(tok in source_no_commas for tok in numeric_tokens):
                    setattr(item, field, "Unknown")
            elif val.lower() not in source_lower:
                setattr(item, field, "Unknown")

        # 6. Ground date fields (registration_deadline, registration_start_date, event_date)
        for field in _DATE_FIELDS:
            val = getattr(item, field, "Unknown")
            if val.lower() in _EMPTY_LIKE_VALUES:
                setattr(item, field, "Unknown")
                continue

            if val.lower() == "rolling":
                if "rolling" in source_lower:
                    setattr(item, field, "Rolling")
                else:
                    setattr(item, field, "Unknown")
                continue

            year_tokens = re.findall(r"\b\d{4}\b", val)
            if val not in source_raw and val.lower() not in source_lower and not (
                year_tokens and any(yr in source_lower for yr in year_tokens)
            ):
                setattr(item, field, "Unknown")

        # 7. Validate official source URL and block sunset/excluded domains
        if item.official_source_url:
            if not is_safe_url(item.official_source_url) or _is_sunset_domain(item.official_source_url):
                logger.warning(
                    "Stripping unsafe, invalid, or sunset official source URL: %s",
                    item.official_source_url,
                )
                item.official_source_url = ""

        return item

    def validate_all(
        self, opportunities: List[ExtractedOpportunity], source_text: str
    ) -> List[ExtractedOpportunity]:
        """Validate and ground a list of extracted opportunities."""
        return [self.validate_opportunity(opp, source_text) for opp in opportunities]
