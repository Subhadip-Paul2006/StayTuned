"""Filter evaluation engine for discovered opportunities."""

from __future__ import annotations

from typing import List

from app.opportunities.enums import FreshnessStatus
from app.opportunities.schemas import FilterCriteria, Opportunity
from app.utils.text import normalize_query


class FilterEngine:
    """Applies in-memory filter criteria to discovered opportunity lists."""

    def apply(self, opportunities: List[Opportunity], criteria: FilterCriteria) -> List[Opportunity]:
        """Filter list of opportunities based on user-specified criteria."""
        results = []

        keyword_norm = normalize_query(criteria.keyword) if criteria.keyword else ""

        for opp in opportunities:
            # 1. Verified openness filter
            if criteria.verified_only and opp.freshness_status != FreshnessStatus.VERIFIED_OPEN:
                continue

            # 2. Category filter
            if criteria.category and opp.category.lower() != criteria.category.lower():
                continue

            # 3. Mode filter
            if criteria.participation_mode:
                if opp.participation_mode.lower() != criteria.participation_mode.lower():
                    continue

            # 4. Fee filter (free only)
            if criteria.free_only:
                fee_lower = opp.participation_fee.lower()
                if "paid" in fee_lower or any(c.isdigit() and c != "0" for c in fee_lower):
                    continue

            # 5. PPO / Internship filter
            if criteria.ppo_only:
                ppo_lower = opp.ppo_internship_info.lower()
                if "yes" not in ppo_lower:
                    continue

            # 6. Keyword search
            if keyword_norm:
                searchable_text = f"{opp.title} {opp.description} {opp.location}".lower()
                if keyword_norm not in searchable_text:
                    continue

            results.append(opp)

        return results
