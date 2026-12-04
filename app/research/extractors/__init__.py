"""Content and metadata deterministic extractors package (OS-014)."""

from __future__ import annotations
from app.runtime.metrics import timed

from typing import List, Sequence

from app.ai.schemas.opportunity_output import ExtractedOpportunity
from app.research.browser import FetchedPage
from app.research.extractors.adapters import (
    DevfolioExtractor,
    Hack2SkillExtractor,
    HackIndiaExtractor,
    SemanticListingExtractor,
    UKRIInnovateUKExtractor,
    UnstopExtractor,
)
from app.research.extractors.base import DeterministicExtractor
from app.research.extractors.structured_data import SchemaOrgEventExtractor
from app.sources.registry import SourceConfig


class DeterministicExtractorRegistry:
    """Coordinates source-specific and Schema.org JSON-LD deterministic extractors."""

    def __init__(
        self,
        adapters: Sequence[DeterministicExtractor] | None = None,
        fallback_extractor: DeterministicExtractor | None = None,
    ) -> None:
        self.adapters: List[DeterministicExtractor] = list(
            adapters
            if adapters is not None
            else (
                DevfolioExtractor(),
                HackIndiaExtractor(),
                UnstopExtractor(),
                Hack2SkillExtractor(),
                UKRIInnovateUKExtractor(),
                SemanticListingExtractor(),
            )
        )
        self.fallback_extractor: DeterministicExtractor = (
            fallback_extractor if fallback_extractor is not None else SchemaOrgEventExtractor()
        )

    @timed("extraction")
    def extract(
        self,
        source: SourceConfig,
        page: FetchedPage,
        target_category: str | None = None,
    ) -> List[ExtractedOpportunity]:
        """Run matching deterministic extractors and return grounded candidates."""
        items: List[ExtractedOpportunity] = []
        for adapter in self.adapters:
            if adapter.can_extract(source, page):
                items = adapter.extract(source, page)
                if items:
                    break

        if not items and self.fallback_extractor.can_extract(source, page):
            items = self.fallback_extractor.extract(source, page)

        if items and target_category and target_category.lower() != "all":
            tcat = target_category.strip().lower()
            src_cats = {source.category.lower()} | {
                c.lower() for c in (getattr(source, "supported_categories", None) or [])
            }
            if not getattr(source, "is_career_source", False) and tcat in src_cats:
                for item in items:
                    # Explicit structured type outside this source's category
                    # scope must reach the normal mismatch rejection unchanged.
                    if item.category.lower() in src_cats:
                        item.category = tcat
        return items


__all__ = [
    "DeterministicExtractor",
    "DeterministicExtractorRegistry",
    "DevfolioExtractor",
    "Hack2SkillExtractor",
    "HackIndiaExtractor",
    "SchemaOrgEventExtractor",
    "SemanticListingExtractor",
    "UKRIInnovateUKExtractor",
    "UnstopExtractor",
]
