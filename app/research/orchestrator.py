"""Research workflow orchestrator coordinating sources, fetching, AI, freshness, and filtering."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import List, Optional

from app.ai.client import AIClient
from app.config.settings import Settings, get_settings
from app.filters.engine import FilterEngine
from app.freshness.checker import FreshnessChecker
from app.opportunities.deduplication import OpportunityDeduplicator
from app.opportunities.enums import FreshnessStatus
from app.opportunities.schemas import FilterCriteria, Opportunity
from app.platforms.common.response_models import OpportunityItem, ResearchResponse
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
    ) -> None:
        self.settings = settings or get_settings()
        self.registry = source_registry or SourceRegistry()
        self.fetcher = fetcher or PageFetcher(self.settings)
        self.ai = ai_client or AIClient(self.settings)
        self.freshness = freshness_checker or FreshnessChecker(self.settings.app_timezone)
        self.deduplicator = deduplicator or OpportunityDeduplicator()
        self.filters = filter_engine or FilterEngine()

    async def execute_research(
        self,
        context: RequestContext,
        filter_criteria: Optional[FilterCriteria] = None,
    ) -> ResearchResponse:
        """Run the end-to-end stateless research pipeline for a request context."""
        start_time = time.time()
        logger.info("RESEARCH_RUN_STARTED: %s", context.request_id)

        try:
            # 1. Resolve sources for requested category + custom URLs
            sources = self.registry.get_sources_for_request(context=context, category=context.category)
            if not sources:
                logger.info("No sources configured for category '%s'", context.category)
                return ResearchResponse(
                    request_id=context.request_id,
                    category=context.category,
                    opportunities=[],
                    execution_time_seconds=time.time() - start_time,
                )

            # 2. Concurrency-limited source crawling
            max_concurrent = min(len(sources), self.settings.research_max_concurrent_sources)
            sem = asyncio.Semaphore(max_concurrent)

            async def process_source(source: SourceConfig) -> List[Opportunity]:
                async with sem:
                    if context.is_cancelled:
                        return []
                    return await self._research_single_source(source, context)

            source_tasks = [process_source(s) for s in sources]
            results_nested = await asyncio.gather(*source_tasks, return_exceptions=True)

            all_raw_opps: List[Opportunity] = []
            for res in results_nested:
                if isinstance(res, list):
                    all_raw_opps.extend(res)
                elif isinstance(res, Exception):
                    logger.error("Source processing error: %s", res)

            # 3. Intra-run deduplication
            deduped_opps = self.deduplicator.deduplicate(all_raw_opps)

            # 4. Freshness evaluation
            verified_opps: List[Opportunity] = []
            for opp in deduped_opps:
                evaluated = self.freshness.evaluate_opportunity(opp, opp.evidence_summary)
                verified_opps.append(evaluated)

            # 5. Apply filters
            criteria = filter_criteria or FilterCriteria(
                category=context.category,
                verified_only=True,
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
                    is_verified_open=(o.freshness_status == FreshnessStatus.VERIFIED_OPEN),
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
        self, source: SourceConfig, context: RequestContext
    ) -> List[Opportunity]:
        """Fetch, parse, and extract opportunities from a single website source."""
        page = await self.fetcher.fetch(source.url)
        if not page.is_success or not page.has_content:
            logger.info("FETCH_FAILED_FOR_SOURCE: %s (%s)", source.id, page.error_code)
            return []

        # Extract opportunities via AI layer
        extraction = await self.ai.extract_and_validate(page.text, source_url=source.url)
        opps: List[Opportunity] = []

        for item in extraction.opportunities:
            opps.append(
                Opportunity(
                    title=item.title,
                    category=item.category or source.category,
                    participation_mode=item.participation_mode,
                    participation_fee=item.participation_fee,
                    ppo_internship_info=item.ppo_or_internship,
                    eligibility=item.eligibility,
                    location=item.location,
                    prize_pool=item.prize_pool,
                    registration_deadline=item.registration_deadline,
                    official_source_url=item.official_source_url or source.url,
                    evidence_summary=item.evidence_snippet or page.text[:400],
                    source_name=source.name,
                )
            )

        return opps
