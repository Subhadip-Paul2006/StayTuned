"""Source catalog loader and ephemeral source registry."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional
import yaml

from app.runtime.request_context import RequestContext
from app.utils.urls import is_safe_url

logger = logging.getLogger("opportunity_scout.sources.registry")


@dataclass
class SourceConfig:
    """Configuration definition for a research website source."""

    id: str
    name: str
    category: str
    url: str
    enabled: bool = True
    parser_type: str = "generic_html"  # generic_html, javascript_rendered
    rate_limit_delay_seconds: float = 2.0


class SourceRegistry:
    """Manages static baseline sources and per-request ephemeral custom URLs."""

    def __init__(self, catalog_path: Optional[Path] = None) -> None:
        self.catalog_path = catalog_path or (
            Path(__file__).resolve().parent / "default_sources.yaml"
        )
        self._cached_sources: Optional[List[SourceConfig]] = None

    def load_catalog(self, force_reload: bool = False) -> List[SourceConfig]:
        """Load static catalog from default_sources.yaml."""
        if self._cached_sources is not None and not force_reload:
            return self._cached_sources

        if not self.catalog_path.exists():
            logger.warning("Sources catalog %s does not exist.", self.catalog_path)
            self._cached_sources = []
            return self._cached_sources

        try:
            with open(self.catalog_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}

            raw_sources = data.get("sources", [])
            sources: List[SourceConfig] = []
            for item in raw_sources:
                if not item.get("enabled", True):
                    continue
                sources.append(
                    SourceConfig(
                        id=str(item.get("id", "")),
                        name=str(item.get("name", "")),
                        category=str(item.get("category", "")).lower(),
                        url=str(item.get("url", "")),
                        enabled=bool(item.get("enabled", True)),
                        parser_type=str(item.get("parser_type", "generic_html")),
                        rate_limit_delay_seconds=float(item.get("rate_limit_delay_seconds", 2.0)),
                    )
                )
            self._cached_sources = sources
            return sources
        except Exception as err:
            logger.error("Failed to load sources catalog: %s", err)
            self._cached_sources = []
            return self._cached_sources

    def get_sources_for_request(
        self, context: Optional[RequestContext] = None, category: Optional[str] = None
    ) -> List[SourceConfig]:
        """Return sources matching the category plus any ephemeral custom URLs from RequestContext."""
        catalog = self.load_catalog()

        matched_sources: List[SourceConfig] = []
        target_cat = (category or (context.category if context else None) or "").lower()

        for s in catalog:
            if not target_cat or s.category == target_cat:
                matched_sources.append(s)

        # Merge ephemeral custom URLs from context without persisting
        if context and context.custom_urls:
            for idx, raw_url in enumerate(context.custom_urls):
                if is_safe_url(raw_url):
                    matched_sources.append(
                        SourceConfig(
                            id=f"custom_{context.request_id[:8]}_{idx}",
                            name=f"Custom Source #{idx + 1}",
                            category=target_cat or "custom",
                            url=raw_url,
                            enabled=True,
                            parser_type="generic_html",
                            rate_limit_delay_seconds=1.0,
                        )
                    )

        return matched_sources
