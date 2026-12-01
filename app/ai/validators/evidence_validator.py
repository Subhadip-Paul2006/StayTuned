"""Evidence-based validation ensuring AI outputs remain grounded in real source text."""

from __future__ import annotations

import logging
from typing import List

from app.ai.schemas.opportunity_output import ExtractedOpportunity
from app.utils.urls import is_safe_url

logger = logging.getLogger("opportunity_scout.ai.validators.evidence")

VALID_CATEGORIES = {
    "hackathons",
    "startup_pitching",
    "innovation_challenges",
    "startup_opportunities",
    "ideathons",
    "internships_ppo",
}


class EvidenceValidator:
    """Validates extracted opportunities against source evidence and strips hallucinated claims."""

    def validate_opportunity(
        self, item: ExtractedOpportunity, source_text: str
    ) -> ExtractedOpportunity:
        """Ground extracted fields in source text, falling back to 'Unknown' when unverified."""
        source_lower = (source_text or "").lower()

        # 1. Category validation
        cat_clean = item.category.lower().replace("-", "_").strip()
        if cat_clean not in VALID_CATEGORIES:
            logger.info("Normalizing unsupported category '%s' to 'hackathons'", item.category)
            item.category = "hackathons"
        else:
            item.category = cat_clean

        # 2. Check title groundedness
        if item.title.lower() not in source_lower and not any(
            w in source_lower for w in item.title.lower().split() if len(w) > 4
        ):
            logger.warning("Opportunity title '%s' has weak groundedness in source text.", item.title)

        # 3. Ground prize pool
        if item.prize_pool.lower() not in ("unknown", ""):
            # If the prize value is nowhere in the source text, reset to Unknown
            if not any(
                part in source_lower
                for part in item.prize_pool.lower().replace("$", "").replace("₹", "").split()
                if part.isdigit()
            ):
                item.prize_pool = "Unknown"

        # 4. Ground registration deadline
        if item.registration_deadline.lower() not in ("unknown", ""):
            if item.registration_deadline not in source_text and not any(
                p in source_lower
                for p in item.registration_deadline.split("-")
                if len(p) == 4 and p.isdigit()
            ):
                item.registration_deadline = "Unknown"

        # 5. Missing / empty strings coerced to Unknown
        for attr in ("participation_mode", "participation_fee", "ppo_or_internship", "eligibility", "location"):
            val = getattr(item, attr, "")
            if not val or val.lower() in ("none", "null", "n/a", ""):
                setattr(item, attr, "Unknown")

        # 6. Validate official source URL
        if item.official_source_url and not is_safe_url(item.official_source_url):
            logger.warning("Stripping unsafe or invalid official source URL: %s", item.official_source_url)
            item.official_source_url = ""

        return item

    def validate_all(
        self, opportunities: List[ExtractedOpportunity], source_text: str
    ) -> List[ExtractedOpportunity]:
        """Validate and ground a list of extracted opportunities."""
        validated = []
        for opp in opportunities:
            validated.append(self.validate_opportunity(opp, source_text))
        return validated
