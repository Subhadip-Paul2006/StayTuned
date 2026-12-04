"""Intra-run in-memory deduplication for discovered opportunities (OS-005, OS-012)."""

from __future__ import annotations
from app.runtime.metrics import timed

from typing import Dict, List

from app.opportunities.enums import SourceAuthorityLevel
from app.opportunities.enums import FieldVerificationStatus
from app.opportunities.schemas import FieldEvidence, Opportunity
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

    @timed("deduplication")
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
        source_is_higher_authority = source_rank < target_rank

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
            target.description = source.description or ""
            # Freshness must be evaluated from the selected authoritative
            # source. Keeping an aggregator's CTA beside an upgraded official
            # URL would incorrectly transfer open-state evidence across sources.
            target.evidence_summary = source.evidence_summary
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

        # Keep field-level source citations attached to the facts that came
        # from them. A conflicting pair of verified values is represented as
        # Unknown data plus an explicit conflict record, never silently chosen.
        evidence = dict(target.field_evidence or {})
        source_evidence = source.field_evidence or {}
        conflict_fields = set()
        for field_name in set(evidence) | set(source_evidence):
            existing = evidence.get(field_name)
            incoming = source_evidence.get(field_name)
            if incoming is None:
                if existing and existing.status == FieldVerificationStatus.CONFLICTING_EVIDENCE.value:
                    conflict_fields.add(field_name)
                continue
            if existing is None:
                evidence[field_name] = incoming
                if incoming.status == FieldVerificationStatus.CONFLICTING_EVIDENCE.value:
                    conflict_fields.add(field_name)
                continue
            if existing.status == FieldVerificationStatus.CONFLICTING_EVIDENCE.value:
                conflict_fields.add(field_name)
                continue
            existing_verified = existing.status == FieldVerificationStatus.VERIFIED_VALUE.value
            incoming_verified = incoming.status == FieldVerificationStatus.VERIFIED_VALUE.value
            if existing_verified and incoming_verified:
                old_value = " ".join((existing.value or "").strip().lower().split())
                new_value = " ".join((incoming.value or "").strip().lower().split())
                if old_value and new_value and old_value != new_value:
                    evidence[field_name] = FieldEvidence(
                        value=f"{existing.value} (vs {incoming.value})",
                        source_url=existing.source_url or incoming.source_url,
                        evidence_excerpt=(
                            f"Conflicting verified values: {existing.source_url} [{existing.evidence_excerpt}] "
                            f"vs {incoming.source_url} [{incoming.evidence_excerpt}]"
                        )[:280],
                        retrieved_at=incoming.retrieved_at or existing.retrieved_at,
                        extraction_method="deduplication_conflict",
                        status=FieldVerificationStatus.CONFLICTING_EVIDENCE.value,
                        confidence=min(existing.confidence, incoming.confidence),
                    )
                    conflict_fields.add(field_name)
                elif source_is_higher_authority:
                    evidence[field_name] = incoming
            elif incoming_verified and (source_is_higher_authority or not existing_verified):
                evidence[field_name] = incoming
            elif incoming.status == FieldVerificationStatus.CONFLICTING_EVIDENCE.value:
                evidence[field_name] = incoming
                conflict_fields.add(field_name)
            if evidence[field_name].status == FieldVerificationStatus.CONFLICTING_EVIDENCE.value:
                conflict_fields.add(field_name)
        target.field_evidence = evidence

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
            "event_end_date",
            "city",
            "state",
            "country",
            "venue",
            "organizer",
            "prize_currency",
        ):
            target_val = getattr(target, field_name, "Unknown")
            source_val = getattr(source, field_name, "Unknown")
            if target_val in ("Unknown", "", None) and source_val not in ("Unknown", "", None):
                setattr(target, field_name, source_val)

        property_aliases = {"ppo_or_internship": "ppo_internship_info"}
        for field_name in conflict_fields:
            property_name = property_aliases.get(field_name, field_name)
            if hasattr(target, property_name):
                setattr(target, property_name, "Unknown")

        if not target.source_id and source.source_id:
            target.source_id = source.source_id
        if not target.official_source_url and source.official_source_url:
            target.official_source_url = source.official_source_url
        if not target.discovery_source_url and source.discovery_source_url:
            target.discovery_source_url = source.discovery_source_url
