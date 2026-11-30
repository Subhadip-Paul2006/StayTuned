"""Intra-run in-memory deduplication for discovered opportunities."""

from __future__ import annotations

from typing import Dict, List

from app.opportunities.schemas import Opportunity
from app.utils.text import normalize_query
from app.utils.urls import normalize_url


class OpportunityDeduplicator:
    """Merges duplicate opportunity candidates discovered within a single research execution."""

    def deduplicate(self, opportunities: List[Opportunity]) -> List[Opportunity]:
        """Deduplicate opportunities by normalized URL and title, merging facts."""
        seen_by_url: Dict[str, Opportunity] = {}
        seen_by_title: Dict[str, Opportunity] = {}
        deduped: List[Opportunity] = []

        for opp in opportunities:
            norm_url = normalize_url(opp.official_source_url) if opp.official_source_url else ""
            norm_title = normalize_query(opp.title)

            existing = None
            if norm_url and norm_url in seen_by_url:
                existing = seen_by_url[norm_url]
            elif norm_title and norm_title in seen_by_title:
                existing = seen_by_title[norm_title]

            if existing is not None:
                # Merge details into existing
                self._merge_details(existing, opp)
            else:
                if norm_url:
                    seen_by_url[norm_url] = opp
                if norm_title:
                    seen_by_title[norm_title] = opp
                deduped.append(opp)

        return deduped

    def _merge_details(self, target: Opportunity, source: Opportunity) -> None:
        """Merge non-Unknown facts from source into target."""
        for field_name in (
            "prize_pool",
            "registration_deadline",
            "location",
            "participation_mode",
            "participation_fee",
            "ppo_internship_info",
            "eligibility",
        ):
            target_val = getattr(target, field_name, "Unknown")
            source_val = getattr(source, field_name, "Unknown")
            if target_val in ("Unknown", "", None) and source_val not in ("Unknown", "", None):
                setattr(target, field_name, source_val)

        if not target.official_source_url and source.official_source_url:
            target.official_source_url = source.official_source_url
