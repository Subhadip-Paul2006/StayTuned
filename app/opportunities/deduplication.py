"""Intra-run in-memory deduplication for discovered opportunities (OS-005, OS-012)."""

from __future__ import annotations

from typing import Dict, List

from app.opportunities.enums import SourceAuthorityLevel
from app.opportunities.schemas import Opportunity
from app.utils.text import normalize_query
from app.utils.urls import normalize_url

AUTHORITY_RANK: Dict[str, int] = {
    SourceAuthorityLevel.OFFICIAL_GOVERNMENT.value: 1,
    SourceAuthorityLevel.OFFICIAL_ORGANISER.value: 2,
    SourceAuthorityLevel.OFFICIAL_PLATFORM.value: 3,
    SourceAuthorityLevel.JOB_BOARD.value: 4,
    SourceAuthorityLevel.AGGREGATOR.value: 5,
}


class OpportunityDeduplicator:
    """Merges duplicate opportunity candidates discovered within a single research execution."""

    def deduplicate(self, opportunities: List[Opportunity]) -> List[Opportunity]:
        """Deduplicate opportunities by normalized URL and title, preferring official organiser authority."""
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
                # Merge details into existing, upgrading official URL/authority if source is higher authority
                self._merge_details(existing, opp)
                upgraded_url = normalize_url(existing.official_source_url) if existing.official_source_url else ""
                if upgraded_url and upgraded_url not in seen_by_url:
                    seen_by_url[upgraded_url] = existing
                if norm_url and norm_url not in seen_by_url:
                    seen_by_url[norm_url] = existing
            else:
                if norm_url:
                    seen_by_url[norm_url] = opp
                if norm_title:
                    seen_by_title[norm_title] = opp
                deduped.append(opp)

        return deduped

    def _merge_details(self, target: Opportunity, source: Opportunity) -> None:
        """Merge non-Unknown facts from source into target and prefer official organiser URLs."""
        target_rank = AUTHORITY_RANK.get(target.source_authority, 3)
        source_rank = AUTHORITY_RANK.get(source.source_authority, 3)

        norm_target_url = normalize_url(target.official_source_url) if target.official_source_url else ""
        norm_source_url = normalize_url(source.official_source_url) if source.official_source_url else ""

        # If source has higher authority (e.g., official organiser vs aggregator), prefer its URL & authority
        if source_rank < target_rank and source.official_source_url:
            if (
                not target.discovery_source_url
                and target.official_source_url
                and norm_source_url != norm_target_url
            ):
                target.discovery_source_url = target.official_source_url
            target.official_source_url = source.official_source_url
            target.source_authority = source.source_authority
            target.source_name = source.source_name
            target.source_id = source.source_id
        elif (
            not target.discovery_source_url
            and target.official_source_url
            and source.official_source_url
            and (
                source_rank > target_rank
                or source.source_authority == SourceAuthorityLevel.AGGREGATOR.value
            )
            and norm_source_url != norm_target_url
        ):
            target.discovery_source_url = source.official_source_url

        for field_name in (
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
            "announcement_date",
            "location",
            "geography",
            "team_size_restrictions",
            "participation_mode",
            "participation_fee",
            "ppo_internship_info",
            "eligibility",
            "description",
            "evidence_summary",
        ):
            target_val = getattr(target, field_name, "Unknown")
            source_val = getattr(source, field_name, "Unknown")
            if target_val in ("Unknown", "", None) and source_val not in ("Unknown", "", None):
                setattr(target, field_name, source_val)

        if not target.source_id and source.source_id:
            target.source_id = source.source_id
        if not target.official_source_url and source.official_source_url:
            target.official_source_url = source.official_source_url
        if not target.discovery_source_url and source.discovery_source_url:
            target.discovery_source_url = source.discovery_source_url
