"""Source lifecycle, health verification, and category routing manager (OS-012)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.opportunities.enums import SIX_TELEGRAM_CATEGORIES, SourceAccessMethod
from app.runtime.request_context import RequestContext
from app.sources.registry import SourceConfig, SourceRegistry


class SourceManager:
    """Provides high-level source querying, policy filtering, and summary telemetry."""

    def __init__(self, registry: Optional[SourceRegistry] = None) -> None:
        self.registry = registry or SourceRegistry()

    def get_fetchable_sources(
        self, context: Optional[RequestContext] = None, category: Optional[str] = None
    ) -> List[SourceConfig]:
        """Return only sources eligible for automated scraping/API retrieval."""
        return self.registry.get_sources_for_request(
            context=context,
            category=category,
            fetchable_only=True,
        )

    def get_manual_reference_sources(
        self, category: Optional[str] = None
    ) -> List[SourceConfig]:
        """Return sources classified as MANUAL_LINK_ONLY for safe official link surfacing."""
        all_for_cat = self.registry.get_sources_for_request(
            category=category,
            fetchable_only=False,
            include_manual_links=True,
        )
        return [s for s in all_for_cat if s.is_manual_link_only]

    def get_discovery_only_sources(
        self, category: Optional[str] = None
    ) -> List[SourceConfig]:
        """Return enabled sources classified as DISCOVERY_ONLY."""
        all_for_cat = self.registry.get_sources_for_request(
            category=category,
            fetchable_only=False,
            include_manual_links=False,
        )
        return [
            s
            for s in all_for_cat
            if s.access_method == SourceAccessMethod.DISCOVERY_ONLY.value
        ]

    def get_category_breakdown(self) -> Dict[str, List[str]]:
        """Map each of the six canonical Telegram categories to its eligible source IDs."""
        breakdown: Dict[str, List[str]] = {}
        for cat in SIX_TELEGRAM_CATEGORIES:
            sources = self.registry.get_sources_for_request(category=cat)
            breakdown[cat] = [s.id for s in sources]
        return breakdown

    def get_catalog_summary(self) -> Dict[str, Any]:
        """Return structured counts partitioned cleanly across access policies and categories."""
        all_sources = self.registry.load_all_sources()
        enabled_sources = self.registry.load_catalog()

        primary_fetch_methods = {
            SourceAccessMethod.OFFICIAL_API.value,
            SourceAccessMethod.PUBLIC_HTML.value,
            SourceAccessMethod.PLAYWRIGHT_PUBLIC.value,
        }

        auto_fetchable = sum(
            1 for s in enabled_sources if s.access_method in primary_fetch_methods
        )
        discovery_only = sum(
            1
            for s in enabled_sources
            if s.access_method == SourceAccessMethod.DISCOVERY_ONLY.value
        )
        manual_link_only = sum(
            1
            for s in enabled_sources
            if s.access_method == SourceAccessMethod.MANUAL_LINK_ONLY.value
        )
        sunset = sum(
            1
            for s in all_sources
            if not s.enabled
            and (
                (s.health_status or "").lower().strip() == "sunset"
                or s.access_method == SourceAccessMethod.DISABLED_NEEDS_REVIEW.value
            )
        )
        fetchable_including_discovery = sum(
            1
            for s in enabled_sources
            if s.can_auto_fetch or s.access_method == SourceAccessMethod.DISCOVERY_ONLY.value
        )

        by_access_method: Dict[str, int] = {}
        for s in enabled_sources:
            by_access_method[s.access_method] = by_access_method.get(s.access_method, 0) + 1

        breakdown = self.get_category_breakdown()

        return {
            "discovered_total": len(all_sources),
            "enabled_total": len(enabled_sources),
            "auto_fetchable": auto_fetchable,
            "discovery_only": discovery_only,
            "manual_link_only": manual_link_only,
            "sunset": sunset,
            "fetchable_including_discovery": fetchable_including_discovery,
            "by_access_method": by_access_method,
            "by_category": {cat: len(ids) for cat, ids in breakdown.items()},
            "primary_categories": {
                cat: sum(1 for s in enabled_sources if s.category == cat)
                for cat in SIX_TELEGRAM_CATEGORIES
            },
        }
