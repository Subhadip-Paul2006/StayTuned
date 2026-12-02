"""Research workflow orchestrator coordinating sources, fetching, AI, freshness, and filtering (OS-005, OS-011, OS-012)."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import List, Optional

from app.ai.client import AIClient
from app.ai.schemas.opportunity_output import ExtractedOpportunity
from app.config.settings import Settings, get_settings
from app.filters.engine import FilterEngine
from app.freshness.checker import FreshnessChecker
from app.opportunities.deduplication import OpportunityDeduplicator
from app.opportunities.enums import get_family_for_subtype
from app.opportunities.schemas import FilterCriteria, Opportunity
from app.platforms.common.response_models import OpportunityItem, ResearchResponse
from app.research.extractors import DeterministicExtractorRegistry
from app.research.fetchers import PageFetcher
from app.runtime.cleanup import cleanup_request
from app.runtime.request_context import RequestContext
from app.sources.registry import SourceConfig, SourceRegistry

logger = logging.getLogger("opportunity_scout.research.orchestrator")


class ResearchOrchestrator:
    """Stateless coordinator for discovering, verifying, and filtering opportunities."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        source_registry: Optional[SourceRegistry] = None,
        fetcher: Optional[PageFetcher] = None,
        ai_client: Optional[AIClient] = None,
        freshness_checker: Optional[FreshnessChecker] = None,
        deduplicator: Optional[OpportunityDeduplicator] = None,
        filter_engine: Optional[FilterEngine] = None,
        deterministic_extractor: Optional[DeterministicExtractorRegistry] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.registry = source_registry or SourceRegistry()
        self.fetcher = fetcher or PageFetcher(self.settings)
        self.ai = ai_client or AIClient(self.settings)
        self.freshness = freshness_checker or FreshnessChecker(self.settings.app_timezone)
        self.deduplicator = deduplicator or OpportunityDeduplicator()
        self.filters = filter_engine or FilterEngine()
        self.deterministic_extractor = deterministic_extractor or DeterministicExtractorRegistry()

    async def execute_research(
        self,
        context: RequestContext,
        filter_criteria: Optional[FilterCriteria] = None,
    ) -> ResearchResponse:
        """Run the end-to-end stateless research pipeline for a request context (OS-012 §13)."""
        start_time = time.time()
        logger.info("RESEARCH_RUN_STARTED: %s", context.request_id)

        try:
            # 1. Resolve automated-fetch eligible sources for requested category + custom URLs
            # Do not automatically scrape MANUAL_LINK_ONLY or DISABLED_NEEDS_REVIEW sources
            sources = self.registry.get_sources_for_request(
                context=context,
                category=context.category,
                fetchable_only=True,
            )
            if not sources:
                logger.info("No fetchable sources configured for category '%s'", context.category)
                return ResearchResponse(
                    request_id=context.request_id,
                    category=context.category,
                    opportunities=[],
                    warnings=[],
                    execution_time_seconds=time.time() - start_time,
                )

            # 2. Concurrency-limited source crawling
            warnings: List[str] = []
            max_concurrent = min(len(sources), self.settings.research_max_concurrent_sources)
            sem = asyncio.Semaphore(max_concurrent)

            async def process_source(source: SourceConfig) -> List[Opportunity]:
                async with sem:
                    if context.is_cancelled:
                        return []
                    return await self._research_single_source(source, context, warnings=warnings)

            source_tasks = [process_source(s) for s in sources]
            results_nested = await asyncio.gather(*source_tasks, return_exceptions=True)

            all_raw_opps: List[Opportunity] = []
            for res in results_nested:
                if isinstance(res, list):
                    all_raw_opps.extend(res)
                elif isinstance(res, Exception):
                    logger.error("Source processing error: %s", res)
                    warnings.append(f"Source processing error: {res}")

            # 3. Intra-run deduplication (prefers official organiser authority over aggregators)
            deduped_opps = self.deduplicator.deduplicate(all_raw_opps)

            # 4. Freshness evaluation (respects standing-scheme safeguard & rolling/upcoming states)
            verified_opps: List[Opportunity] = []
            for opp in deduped_opps:
                evaluated = self.freshness.evaluate_opportunity(opp, opp.evidence_summary)
                verified_opps.append(evaluated)

            # 5. Apply filters (incorporating ephemeral context filters if not explicitly provided)
            if filter_criteria:
                criteria = filter_criteria
            else:
                ctx_filters = context.filters or {}
                raw_mode = ctx_filters.get("mode")
                mode_val = None
                if raw_mode and str(raw_mode).lower() not in ("all", "none"):
                    raw_mode_lower = str(raw_mode).lower()
                    if raw_mode_lower in ("in-person", "offline"):
                        mode_val = "Offline"
                    elif raw_mode_lower == "online":
                        mode_val = "Online"
                    elif raw_mode_lower == "hybrid":
                        mode_val = "Hybrid"

                criteria = FilterCriteria(
                    category=context.category,
                    verified_only=ctx_filters.get("verified_only", True),
                    free_only=ctx_filters.get("free_only", False),
                    participation_mode=mode_val,
                )

            filtered_opps = self.filters.apply(verified_opps, criteria)

            # 6. Map to DTOs
            items = [
                OpportunityItem(
                    title=o.title,
                    url=o.official_source_url,
                    category=o.category,
                    mode=o.participation_mode,
                    location=o.location,
                    prize_pool=o.prize_pool,
                    registration_deadline=o.registration_deadline,
                    is_verified_open=o.is_verified_open,
                    participation_fee=o.participation_fee,
                    ppo_or_internship=o.ppo_internship_info,
                    source_name=o.source_name,
                    description=o.description,
                )
                for o in filtered_opps
            ]

            elapsed = time.time() - start_time
            logger.info(
                "RESEARCH_RUN_COMPLETED: %s, found=%d, verified=%d, elapsed=%.2fs",
                context.request_id,
                len(all_raw_opps),
                len(items),
                elapsed,
            )

            return ResearchResponse(
                request_id=context.request_id,
                category=context.category,
                opportunities=items,
                warnings=warnings,
                execution_time_seconds=elapsed,
            )

        except Exception as err:
            logger.error("RESEARCH_RUN_FAILED: %s - %s", context.request_id, err)
            return ResearchResponse(
                request_id=context.request_id,
                category=context.category,
                opportunities=[],
                error_message=str(err),
                execution_time_seconds=time.time() - start_time,
            )
        finally:
            cleanup_request(context)

    async def _research_single_source(
        self,
        source: SourceConfig,
        context: RequestContext,
        warnings: Optional[List[str]] = None,
    ) -> List[Opportunity]:
        """Fetch, parse, and extract opportunities from a single website source."""
        if not source.can_auto_fetch:
            logger.info("SKIP_NON_FETCHABLE_SOURCE: %s (%s)", source.id, source.access_method)
            return []

        page = await self.fetcher.fetch(source.url)
        err_desc = page.error_code or ""

        if err_desc == "PLAYWRIGHT_BROWSER_NOT_INSTALLED":
            warn_msg = (
                f"{source.name}: Playwright Chromium not installed. "
                "Run 'playwright install chromium' to enable dynamic browser rendering."
            )
            logger.info("FETCH_FAILED_FOR_SOURCE: %s (%s)", source.id, warn_msg)
            if warnings is not None:
                warnings.append(warn_msg)
            return []

        if not page.is_success or not page.has_content:
            if "403" in err_desc or getattr(page, "status_code", 0) == 403:
                warn_msg = f"{source.name}: Temporarily blocked by website anti-bot protection (HTTP 403)"
            elif "429" in err_desc or getattr(page, "status_code", 0) == 429:
                warn_msg = f"{source.name}: Temporarily rate limited by website (HTTP 429)"
            elif getattr(page, "status_code", 0):
                warn_msg = f"{source.name}: Server responded with HTTP {page.status_code}"
            else:
                warn_msg = f"{source.name}: Could not load page content ({err_desc or 'Empty page'})"
            logger.info("FETCH_FAILED_FOR_SOURCE: %s (%s)", source.id, warn_msg)
            if warnings is not None:
                warnings.append(warn_msg)
            return []

        # Pre-filtering (OS-011 R5): Detect anti-bot splash pages or missing opportunity content
        page_text_lower = page.text.lower()
        title_lower = (page.title or "").lower()
        full_text_sample = f"{title_lower} {page_text_lower}"

        # 1. Anti-bot splash / Cloudflare challenge check
        anti_bot_signatures = (
            "access denied",
            "cloudflare",
            "verify you are human",
            "attention required",
            "just a moment...",
            "security check",
            "please wait while we verify",
            "captcha",
        )
        if any(sig in full_text_sample for sig in anti_bot_signatures) and not any(
            k in page_text_lower
            for k in ("hackathon", "competition", "ideathon", "pitch", "grant", "funding")
        ):
            warn_msg = f"{source.name}: Page blocked by anti-bot verification challenge"
            logger.info("ANTI_BOT_CHALLENGE_DETECTED: %s", source.id)
            if warnings is not None:
                warnings.append(warn_msg)
            return []

        # 2. Opportunity keyword relevance check
        opportunity_keywords = (
            "hackathon",
            "competition",
            "challenge",
            "ideathon",
            "grant",
            "fellowship",
            "internship",
            "prize",
            "deadline",
            "registration",
            "register",
            "eligibility",
            "pitch",
            "accelerator",
            "incubator",
            "summit",
            "award",
            "apply",
            "application",
            "funding",
            "seed",
            "scheme",
            "ppo",
            "startup",
        )
        if not any(kw in page_text_lower for kw in opportunity_keywords):
            warn_msg = f"{source.name}: No relevant opportunity keywords found on page"
            logger.info("PREFILTER_NO_KEYWORDS: %s", source.id)
            if warnings is not None:
                warnings.append(warn_msg)
            return []

        # 3. Deterministic extraction first (OS-014); Gemma enriches when healthy
        det_items = self.deterministic_extractor.extract(source, page)
        if det_items:
            evidence_text = f"{page.text}\n{page.raw_html}" if page.raw_html else page.text
            det_items = self.ai.validator.validate_all(det_items, source_text=evidence_text)
            det_items = [
                item
                for item in det_items
                if (item.title or "").strip() and (item.official_source_url or "").strip()
            ]

        extracted_items: List[ExtractedOpportunity] = []
        if det_items:
            extracted_items = det_items
            if self.settings.ai_enabled and self.settings.gemini_api_key:
                if not self.ai.circuit_breaker.is_available():
                    diag = (
                        f"{source.name}: AI enrichment unavailable (circuit breaker active); "
                        "delivered deterministic structured extraction."
                    )
                    logger.info("AI_ENRICHMENT_SKIPPED: %s", diag)
                    if warnings is not None and diag not in warnings:
                        warnings.append(diag)
                else:
                    extraction = await self.ai.extract_and_validate(page.text, source_url=source.url)
                    if extraction.opportunities:
                        self._enrich_deterministic_items(extracted_items, extraction.opportunities)
                    else:
                        reason = extraction.reasoning_summary or "provider unavailable"
                        diag = (
                            f"{source.name}: AI enrichment unavailable ({reason}); "
                            "delivered deterministic structured extraction."
                        )
                        logger.info("AI_ENRICHMENT_UNAVAILABLE: %s", diag)
                        if warnings is not None and diag not in warnings:
                            warnings.append(diag)
        else:
            # Extract opportunities via AI layer when no deterministic structure matched
            extraction = await self.ai.extract_and_validate(page.text, source_url=source.url)
            if extraction.reasoning_summary and warnings is not None:
                sum_lower = extraction.reasoning_summary.lower()
                if "quota" in sum_lower or "429" in sum_lower or "circuit breaker" in sum_lower:
                    quota_warn = (
                        "AI extraction reached quota limit (16k TPM free tier). Requests paused temporarily."
                    )
                    if quota_warn not in warnings:
                        warnings.append(quota_warn)
                elif "forbidden" in sum_lower:
                    warnings.append(f"AI Extraction: {extraction.reasoning_summary}")
            extracted_items = extraction.opportunities

        opps: List[Opportunity] = []
        for item in extracted_items:
            raw_subtype = (item.opportunity_subtype or "").strip()
            subtype = (
                raw_subtype
                if raw_subtype and raw_subtype.lower() != "unknown"
                else source.opportunity_subtype
            )
            family = get_family_for_subtype(subtype).value
            resolved_category = item.category or source.category
            # Enforce career isolation for career-only sources
            if source.category == "internships_ppo":
                resolved_category = "internships_ppo"

            opps.append(
                Opportunity(
                    title=item.title,
                    category=resolved_category,
                    opportunity_family=family,
                    opportunity_subtype=subtype,
                    participation_mode=item.participation_mode,
                    participation_fee=item.participation_fee,
                    ppo_internship_info=item.ppo_or_internship,
                    eligibility=item.eligibility,
                    geography=(
                        item.geography
                        if item.geography and item.geography != "Global"
                        else source.geographic_coverage
                    ),
                    team_size_restrictions=item.team_size_restrictions,
                    location=item.location,
                    prize_pool=item.prize_pool,
                    cash_prize=item.cash_prize,
                    grant_amount=item.grant_amount,
                    investment_or_equity=item.investment_or_equity,
                    cloud_credits_or_perks=item.cloud_credits_or_perks,
                    non_cash_benefits=item.non_cash_benefits,
                    registration_start_date=item.registration_start_date,
                    registration_deadline=item.registration_deadline,
                    event_date=item.event_date,
                    timezone_info=item.timezone_info,
                    official_source_url=item.official_source_url or source.url,
                    discovery_source_url=source.url if source.is_discovery_only else "",
                    source_id=source.id,
                    source_name=source.name,
                    source_authority=source.authority_level,
                    is_standing_scheme=source.is_standing_scheme,
                    evidence_summary=item.evidence_snippet or page.text[:400],
                    description=item.evidence_snippet or "",
                )
            )

        return opps

    @staticmethod
    def _enrich_deterministic_items(
        det_items: List[ExtractedOpportunity],
        ai_items: List[ExtractedOpportunity],
    ) -> None:
        """Enrich Unknown fields on deterministic candidates with grounded AI-extracted values."""
        ai_by_url = {
            (a.official_source_url or "").strip().lower(): a
            for a in ai_items
            if (a.official_source_url or "").strip()
        }
        ai_by_title = {
            (a.title or "").strip().lower(): a
            for a in ai_items
            if (a.title or "").strip()
        }
        enrichable_fields = (
            "participation_mode",
            "participation_fee",
            "ppo_or_internship",
            "eligibility",
            "team_size_restrictions",
            "location",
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
        )
        for det in det_items:
            match = ai_by_url.get((det.official_source_url or "").strip().lower()) or ai_by_title.get(
                (det.title or "").strip().lower()
            )
            if not match:
                continue
            for field_name in enrichable_fields:
                det_val = getattr(det, field_name, "Unknown")
                ai_val = getattr(match, field_name, "Unknown")
                if det_val in ("Unknown", "", None) and ai_val not in ("Unknown", "", None):
                    setattr(det, field_name, ai_val)
