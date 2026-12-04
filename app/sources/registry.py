"""Source catalog loader, policy-aware source selection, and ephemeral source registry (OS-005, OS-012)."""

from __future__ import annotations
from app.runtime.metrics import timed

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set
from urllib.parse import urlparse
import yaml

from app.opportunities.enums import (
    AUTOMATED_FETCH_ACCESS_METHODS,
    CATEGORY_COMPATIBILITY_MAP,
    LEGACY_CATEGORY_ALIASES,
    OpportunitySubtype,
    SourceAccessMethod,
    SourceAuthorityLevel,
)
from app.runtime.request_context import RequestContext
from app.utils.urls import is_safe_url_reference as is_safe_url

logger = logging.getLogger("opportunity_scout.sources.registry")

# Explicitly sunset or prohibited domains (OS-012 §7: Challenge.gov sunset 30 March 2026)
SUNSET_OR_EXCLUDED_DOMAINS: Set[str] = {
    "challenge.gov",
    "www.challenge.gov",
}


def _is_sunset_url(url: str) -> bool:
    """Return True if the URL's hostname matches or is a subdomain of a sunset domain."""
    if not url:
        return False
    parsed = urlparse(url.strip())
    hostname = (parsed.hostname or "").lower().rstrip(".")
    if not hostname:
        return False
    for domain in SUNSET_OR_EXCLUDED_DOMAINS:
        clean_domain = domain.lower().rstrip(".")
        if hostname == clean_domain or hostname.endswith(f".{clean_domain}"):
            return True
    return False

# Career-only source IDs that must NEVER be classified or fetched as hackathons or startup pitches
CAREER_ONLY_SOURCE_IDS: Set[str] = {
    "naukri",
    "linkedin",
    "linkedin_jobs",
    "internshala",
    "aicte_internship",
    "niti_aayog_internship",
    "wellfound",
}


@dataclass
class SourceConfig:
    """Structured metadata definition for an opportunity source (OS-012 §9)."""

    id: str
    name: str
    category: str
    url: str
    enabled: bool = True
    parser_type: str = "generic_html"  # generic_html, javascript_rendered
    rate_limit_delay_seconds: float = 2.0
    canonical_base_url: str = ""
    geographic_coverage: str = "Global"
    supported_categories: List[str] = field(default_factory=list)
    opportunity_subtype: str = OpportunitySubtype.ONLINE_HACKATHON.value
    priority: int = 2
    authority_level: str = SourceAuthorityLevel.OFFICIAL_PLATFORM.value
    access_method: str = SourceAccessMethod.PUBLIC_HTML.value
    auth_required: bool = False
    robots_tos_status: str = "allowed_public"
    health_status: str = "healthy"
    is_standing_scheme: bool = False
    last_verified_at: Optional[str] = None

    def __post_init__(self) -> None:
        self.category = (self.category or "hackathons").lower().strip()
        if not self.canonical_base_url and self.url:
            parsed = urlparse(self.url)
            if parsed.scheme and parsed.netloc:
                self.canonical_base_url = f"{parsed.scheme}://{parsed.netloc}/"
        if not self.supported_categories:
            self.supported_categories = [self.category]
        else:
            self.supported_categories = [c.lower().strip() for c in self.supported_categories]
            if self.category not in self.supported_categories:
                self.supported_categories.insert(0, self.category)

        # Enforce OS-012 §3B & §8: Naukri & LinkedIn must strictly remain under internships_ppo
        if self.id.lower() in CAREER_ONLY_SOURCE_IDS:
            self.category = "internships_ppo"
            self.supported_categories = ["internships_ppo"]

    @property
    def can_auto_fetch(self) -> bool:
        """Return True only if source is enabled, requires no login, and allows automated fetch."""
        if not self.enabled:
            return False
        if self.auth_required:
            return False
        if self.is_manual_link_only:
            return False
        if self.access_method in (
            SourceAccessMethod.DISABLED_NEEDS_REVIEW.value,
            SourceAccessMethod.DISCOVERY_ONLY.value,
        ):
            return False
        if self.access_method not in AUTOMATED_FETCH_ACCESS_METHODS:
            return False
        if (self.health_status or "").lower().strip() in ("disabled", "manual_only", "sunset", "rejected"):
            return False
        if _is_sunset_url(self.url) or _is_sunset_url(self.canonical_base_url):
            return False
        return True

    @property
    def is_discovery_only(self) -> bool:
        """Return True if the source is an aggregator used only for discovery links."""
        return (
            self.access_method == SourceAccessMethod.DISCOVERY_ONLY.value
            or self.authority_level == SourceAuthorityLevel.AGGREGATOR.value
        )

    @property
    def is_manual_link_only(self) -> bool:
        """Return True if the source is surfaced only as a curated manual link."""
        return self.access_method == SourceAccessMethod.MANUAL_LINK_ONLY.value or self.auth_required


class SourceRegistry:
    """Manages static baseline sources, access policies, and per-request ephemeral custom URLs."""

    def __init__(self, catalog_path: Optional[Path] = None) -> None:
        self.catalog_path = catalog_path or (
            Path(__file__).resolve().parent / "default_sources.yaml"
        )
        self._cached_sources: Optional[List[SourceConfig]] = None
        self._all_sources: Optional[List[SourceConfig]] = None

    def load_all_sources(self, force_reload: bool = False) -> List[SourceConfig]:
        """Load all sources from default_sources.yaml (including disabled/review entries)."""
        if self._all_sources is not None and not force_reload:
            return self._all_sources

        if not self.catalog_path.exists():
            logger.warning("Sources catalog %s does not exist.", self.catalog_path)
            self._all_sources = []
            self._cached_sources = []
            return self._all_sources

        try:
            with open(self.catalog_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}

            raw_sources = data.get("sources", [])
            all_loaded: List[SourceConfig] = []

            for item in raw_sources:
                raw_url = str(item.get("url", ""))
                raw_canonical_url = str(item.get("canonical_base_url", ""))

                # Guard against sunset Challenge.gov being loaded as enabled
                enabled_flag = bool(item.get("enabled", True))
                access_method = str(item.get("access_method", SourceAccessMethod.PUBLIC_HTML.value))
                health_status = str(item.get("health_status", "healthy"))
                if _is_sunset_url(raw_url) or _is_sunset_url(raw_canonical_url) or health_status.lower().strip() == "sunset":
                    logger.warning("Excluding sunset source %s (%s)", item.get("id"), raw_url)
                    enabled_flag = False
                    access_method = SourceAccessMethod.DISABLED_NEEDS_REVIEW.value
                    health_status = "sunset"

                src = SourceConfig(
                    id=str(item.get("id", "")),
                    name=str(item.get("name", "")),
                    category=str(item.get("category", "")).lower(),
                    url=raw_url,
                    enabled=enabled_flag,
                    parser_type=str(item.get("parser_type", "generic_html")),
                    rate_limit_delay_seconds=float(item.get("rate_limit_delay_seconds", 2.0)),
                    canonical_base_url=raw_canonical_url,
                    geographic_coverage=str(item.get("geographic_coverage", "Global")),
                    supported_categories=list(item.get("supported_categories", [])),
                    opportunity_subtype=str(
                        item.get("opportunity_subtype", OpportunitySubtype.ONLINE_HACKATHON.value)
                    ),
                    priority=int(item.get("priority", 2)),
                    authority_level=str(
                        item.get("authority_level", SourceAuthorityLevel.OFFICIAL_PLATFORM.value)
                    ),
                    access_method=access_method,
                    auth_required=bool(item.get("auth_required", False)),
                    robots_tos_status=str(item.get("robots_tos_status", "allowed_public")),
                    health_status=health_status,
                    is_standing_scheme=bool(item.get("is_standing_scheme", False)),
                    last_verified_at=item.get("last_verified_at"),
                )
                all_loaded.append(src)

            self._all_sources = all_loaded
            self._cached_sources = [s for s in all_loaded if s.enabled]
            return self._all_sources
        except Exception as err:
            logger.error("Failed to load sources catalog: %s", err)
            self._all_sources = []
            self._cached_sources = []
            return self._all_sources

    def load_catalog(self, force_reload: bool = False) -> List[SourceConfig]:
        """Load enabled static catalog entries from default_sources.yaml."""
        if self._cached_sources is not None and not force_reload:
            return self._cached_sources
        self.load_all_sources(force_reload=force_reload)
        return self._cached_sources or []

    def get_source_by_id(self, source_id: str) -> Optional[SourceConfig]:
        """Look up a configured source by its unique ID."""
        target = (source_id or "").lower().strip()
        for src in self.load_all_sources():
            if src.id.lower() == target:
                return src
        return None

    def _matches_category(self, source: SourceConfig, target_cat: str) -> bool:
        """Check whether a source supports the requested Telegram category or alias."""
        if not target_cat or target_cat == "all":
            return True

        target_clean = target_cat.lower().strip()
        canonical_target = LEGACY_CATEGORY_ALIASES.get(target_clean, target_clean)

        # Hard boundary: Career sources (Naukri, LinkedIn, etc.) NEVER match non-internship queries
        career_cats = ("internships_ppo", "internships", "ppo", "jobs")
        if source.id.lower() in CAREER_ONLY_SOURCE_IDS and canonical_target not in career_cats:
            return False

        # Non-career sources should not match internships_ppo unless explicitly in supported_categories
        if canonical_target in career_cats:
            return "internships_ppo" in source.supported_categories or source.category == "internships_ppo"

        compatible_cats = set(CATEGORY_COMPATIBILITY_MAP.get(target_clean, {target_clean}))
        compatible_cats |= set(CATEGORY_COMPATIBILITY_MAP.get(canonical_target, {canonical_target}))
        source_cats = set(source.supported_categories) | {source.category}
        return bool(compatible_cats & source_cats)

    def is_url_allowed_for_auto_fetch(self, url: str) -> bool:
        """Apply catalog manual, disabled and sunset rules to any destination URL."""
        if not url or not is_safe_url(url) or _is_sunset_url(url):
            return False
        host = (urlparse(url).hostname or "").lower().rstrip(".")
        if host.startswith("www."):
            host = host[4:]
        if not host:
            return False
        for source in self.load_all_sources():
            source_host = (urlparse(source.canonical_base_url or source.url).hostname or "").lower().rstrip(".")
            if source_host.startswith("www."):
                source_host = source_host[4:]
            if source_host and (host == source_host or host.endswith("." + source_host)):
                if not source.can_auto_fetch:
                    return False
        return True

    @timed("source_selection")
    def get_sources_for_request(
        self,
        context: Optional[RequestContext] = None,
        category: Optional[str] = None,
        fetchable_only: bool = False,
        include_manual_links: bool = True,
    ) -> List[SourceConfig]:
        """Return sources matching the category plus any ephemeral custom URLs from RequestContext."""
        catalog = self.load_catalog()

        matched_sources: List[SourceConfig] = []
        raw_cat = (category or (context.category if context else None) or "").lower().strip()
        target_cat = LEGACY_CATEGORY_ALIASES.get(raw_cat, raw_cat)

        for s in catalog:
            if not self._matches_category(s, raw_cat):
                continue
            if fetchable_only and not s.can_auto_fetch:
                continue
            if not include_manual_links and s.is_manual_link_only:
                continue
            matched_sources.append(s)

        # Sort by priority (1 = primary first, 3 = aggregators last)
        matched_sources.sort(key=lambda src: (src.priority, src.id))

        # Merge ephemeral custom URLs from context without persisting
        if context and context.custom_urls:
            for idx, raw_url in enumerate(context.custom_urls):
                if self.is_url_allowed_for_auto_fetch(raw_url):
                    matched_sources.append(
                        SourceConfig(
                            id=f"custom_{context.request_id[:8]}_{idx}",
                            name=f"Custom Source #{idx + 1}",
                            category=target_cat or "custom",
                            url=raw_url,
                            enabled=True,
                            parser_type="generic_html",
                            rate_limit_delay_seconds=1.0,
                            priority=1,
                            authority_level=SourceAuthorityLevel.AGGREGATOR.value,
                            access_method=SourceAccessMethod.PUBLIC_HTML.value,
                        )
                    )

        return matched_sources
