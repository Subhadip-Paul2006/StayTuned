"""Filter evaluation engine for discovered opportunities (OS-005, OS-012)."""

from __future__ import annotations
from app.runtime.metrics import timed

from typing import List

from app.opportunities.enums import CATEGORY_COMPATIBILITY_MAP, FreshnessStatus
from app.opportunities.schemas import FilterCriteria, Opportunity
from app.utils.text import normalize_query


class FilterEngine:
    """Applies in-memory filter criteria to discovered opportunity lists."""

    @timed("filtering")
    def apply(self, opportunities: List[Opportunity], criteria: FilterCriteria) -> List[Opportunity]:
        """Filter list of opportunities based on user-specified criteria."""
        results = []

        keyword_norm = normalize_query(criteria.keyword) if criteria.keyword else ""

        for opp in opportunities:
            # 1. Verified openness filter (supports VERIFIED_OPEN / OPEN and optionally ROLLING / UPCOMING)
            if criteria.verified_only:
                allowed_statuses = {FreshnessStatus.VERIFIED_OPEN}
                if criteria.include_rolling:
                    allowed_statuses.add(FreshnessStatus.ROLLING)
                if criteria.include_upcoming:
                    allowed_statuses.add(FreshnessStatus.UPCOMING)
                if opp.freshness_status not in allowed_statuses:
                    continue

            # 2. Category filter (with backward-compatible alias mapping)
            if criteria.category and criteria.category.lower() != "all":
                target_cat = criteria.category.lower().strip()
                opp_cat = opp.category.lower().strip()
                compatible = CATEGORY_COMPATIBILITY_MAP.get(target_cat, {target_cat})

                # Strict career separation: never allow internships_ppo into non-internship queries
                if opp_cat == "internships_ppo" and target_cat not in (
                    "internships_ppo",
                    "internships",
                    "ppo",
                    "jobs",
                ):
                    continue
                if target_cat in ("internships_ppo", "internships", "ppo", "jobs") and opp_cat != "internships_ppo":
                    continue
                if opp_cat not in compatible:
                    continue

            # 3. Subtype filter
            if criteria.opportunity_subtype:
                if (opp.opportunity_subtype or "").lower() != criteria.opportunity_subtype.lower():
                    continue

            # 4. Mode filter
            if criteria.participation_mode:
                if (opp.participation_mode or "").lower() != criteria.participation_mode.lower():
                    continue

            # 5. Geography filter
            if criteria.geography:
                geo_target = criteria.geography.lower()
                if geo_target not in (opp.geography or "").lower() and geo_target not in (opp.location or "").lower():
                    continue

            # 6. Fee filter (free only)
            if criteria.free_only:
                fee_lower = (opp.participation_fee or "").lower()
                if "paid" in fee_lower or any(c.isdigit() and c != "0" for c in fee_lower):
                    continue

            # 7. PPO / Internship filter
            if criteria.ppo_only:
                ppo_lower = (opp.ppo_internship_info or "").lower()
                if "yes" not in ppo_lower:
                    continue

            # 8. Keyword search
            if keyword_norm:
                searchable_text = f"{opp.title} {opp.description} {opp.location} {opp.geography}".lower()
                if keyword_norm not in searchable_text:
                    continue

            results.append(opp)

        return results
