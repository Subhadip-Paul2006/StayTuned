"""Domain service for opportunity source catalog querying and policy filtering (OS-012)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.runtime.request_context import RequestContext
from app.sources.manager import SourceManager
from app.sources.registry import SourceConfig, SourceRegistry


class SourceService:
    """Application service exposing policy-aware source selection and catalog telemetry."""

    def __init__(
        self,
        registry: Optional[SourceRegistry] = None,
        manager: Optional[SourceManager] = None,
    ) -> None:
        self.registry = registry or SourceRegistry()
        self.manager = manager or SourceManager(registry=self.registry)

    def get_sources_for_request(
        self,
        context: Optional[RequestContext] = None,
        category: Optional[str] = None,
        fetchable_only: bool = False,
        include_manual_links: bool = True,
    ) -> List[SourceConfig]:
        """Return sources matching the request context/category under access-policy constraints."""
        return self.registry.get_sources_for_request(
            context=context,
            category=category,
            fetchable_only=fetchable_only,
            include_manual_links=include_manual_links,
        )

    def get_fetchable_sources(
        self,
        context: Optional[RequestContext] = None,
        category: Optional[str] = None,
    ) -> List[SourceConfig]:
        """Return only sources eligible for automated scraping/API retrieval."""
        return self.manager.get_fetchable_sources(context=context, category=category)

    def get_manual_reference_sources(
        self, category: Optional[str] = None
    ) -> List[SourceConfig]:
        """Return sources classified as MANUAL_LINK_ONLY for safe official link surfacing."""
        return self.manager.get_manual_reference_sources(category=category)

    def get_category_source_map(self) -> Dict[str, List[str]]:
        """Map each of the six canonical Telegram categories to its eligible source IDs."""
        return self.manager.get_category_breakdown()

    def get_source_by_id(self, source_id: str) -> Optional[SourceConfig]:
        """Look up a configured source by its unique ID."""
        return self.registry.get_source_by_id(source_id)

    def get_all_sources(self, include_disabled: bool = False) -> List[SourceConfig]:
        """Return all enabled catalog sources, or all discovered sources when include_disabled=True."""
        if include_disabled:
            return list(self.registry.load_all_sources())
        return list(self.registry.load_catalog())

    def get_catalog_summary(self) -> Dict[str, Any]:
        """Return mutually exclusive summary counts and category breakdown for the source catalog."""
        return self.manager.get_catalog_summary()
