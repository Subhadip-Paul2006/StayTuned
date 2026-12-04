"""Research workflow orchestrator coordinating sources, fetching, AI, freshness, and filtering (OS-005, OS-011, OS-012)."""

from __future__ import annotations
from app.opportunities.preferences import matches, ground_preferences


import asyncio
import inspect
import logging
import time
import hashlib
import json
import re
from dataclasses import asdict
from datetime import datetime, timezone
from app.research.optimization import SourceObservations, compact_input
from app.research.reuse import PublicDiscoveryReuse, ReuseCapacityError
from app.runtime.in_memory_task_manager import request_deadline
from app.runtime.metrics import record, timed, stage, source_timed, source_scope, count_provider_attempts, provider_attempt_count
from typing import Any, Awaitable, Callable, Dict, List, Optional

from app.ai.budget import get_global_ai_budget
from app.ai.circuit_breaker import AICircuitBreaker
from app.ai.client import AIClient
from app.ai.schemas.opportunity_output import ExtractedOpportunity
from app.config.settings import Settings, get_settings
from app.filters.engine import FilterEngine
from app.freshness.checker import FreshnessChecker
from app.opportunities.deduplication import OpportunityDeduplicator
from app.opportunities.enums import (
    CATEGORY_COMPATIBILITY_MAP,
    LEGACY_CATEGORY_ALIASES,
    SIX_TELEGRAM_CATEGORIES,
    SUBTYPE_TO_TELEGRAM_CATEGORY,
    FreshnessStatus,
    get_family_for_category,
    get_family_for_subtype,
)
from app.opportunities.schemas import FilterCriteria, Opportunity
from app.platforms.common.response_models import (
    JobStatus,
    OpportunityItem,
    ResearchResponse,
    SourceDiagnostic,
    SourceOutcome,
    VerificationDiagnostics,
)
from app.research.enrichment import MetadataEnricher
from app.research.extractors import DeterministicExtractorRegistry
from app.research.fetchers import PageFetcher, classify_fetch_error
from app.research.search import SearchProvider, TavilySearchProvider, build_category_queries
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
        enricher: Optional[MetadataEnricher] = None,
        search_provider: Optional[SearchProvider] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.source_observations = SourceObservations()
        self.reuse = PublicDiscoveryReuse(entries=self.settings.public_cache_entries,
            max_bytes=self.settings.public_cache_bytes, max_inflight=self.settings.public_cache_inflight,
            max_waiters=self.settings.public_cache_waiters,
            lifetime=min(self.settings.research_source_timeout_seconds, self.settings.research_job_deadline_seconds))
        self.registry = source_registry or SourceRegistry()
        self.fetcher = fetcher or PageFetcher(self.settings)
        self._injected_ai_client = ai_client is not None
        self.ai = ai_client or AIClient(self.settings)
        self.freshness = freshness_checker or FreshnessChecker(self.settings.app_timezone)
        self.deduplicator = deduplicator or OpportunityDeduplicator()
        self.filters = filter_engine or FilterEngine()
        self.deterministic_extractor = deterministic_extractor or DeterministicExtractorRegistry()
        self.enricher = enricher or MetadataEnricher(
            self.settings,
            fetcher=self.fetcher,
            validator=getattr(self.ai, "validator", None),
        )
        self.search_provider: SearchProvider = search_provider or TavilySearchProvider(self.settings)

    _DETERMINISTIC_PRIORITY_IDS = frozenset(
        {"devfolio", "hackindia", "unstop", "hack2skill", "ukri_innovate_uk"}
    )

    async def close(self) -> None:
        """Close owned AI and fetcher resources after active tasks have terminated."""
        reuse_error = None
        try:
            await self.reuse.close()
        except Exception as err:
            reuse_error = err
            logger.warning('Shared discovery cleanup incomplete; closing remaining owned resources')
        self.source_observations.rows.clear()
        if hasattr(self.ai, "close"):
            try:
                await self.ai.close()
            except Exception as err:
                logger.debug("Error closing AIClient: %s", err)
        if hasattr(self.fetcher, "close"):
            try:
                await self.fetcher.close()
            except Exception as err:
                logger.debug("Error closing PageFetcher: %s", err)
        if hasattr(self.enricher, "close"):
            try:
                await self.enricher.close()
            except Exception as err:
                logger.debug("Error closing MetadataEnricher: %s", err)
        if hasattr(self.search_provider, "close"):
            try:
                await self.search_provider.close()
            except Exception as err:
                logger.debug("Error closing SearchProvider: %s", err)

        if reuse_error is not None:
            raise RuntimeError('Shared discovery cleanup incomplete') from reuse_error

    @timed("research")
    async def execute_research(
        self,
        context: RequestContext,
        filter_criteria: Optional[FilterCriteria] = None,
        progress_callback: Optional[Callable[[str], Awaitable[None]]] = None,
    ) -> ResearchResponse:
        """Run the end-to-end bounded stateless research pipeline for a request context (OS-012, OS-015)."""
        start_time = time.monotonic()
        record("research.logical")
        logger.info("RESEARCH_RUN_STARTED: %s (category=%s)", context.request_id, context.category)

        async def _emit_progress(stage: str) -> None:
            if progress_callback is None:
                return
            try:
                await progress_callback(stage)
            except Exception as cb_err:
                logger.debug("Progress callback error (non-fatal): %s", cb_err)

        cat_label = (
            "hackathon"
            if (context.category or "").lower() == "hackathons"
            else (context.category or "verified").replace("_", " ")
        )

        try:
            await _emit_progress(f"Selecting {cat_label} sources")

            # 1. Resolve automated-fetch eligible sources for requested category + custom URLs
            # Excludes MANUAL_LINK_ONLY, DISCOVERY_ONLY, DISABLED_NEEDS_REVIEW, and sunset sources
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
                    execution_time_seconds=time.monotonic() - start_time,
                    status=JobStatus.COMPLETED.value,
                    sources_selected=0,
                )

            if context.is_cancelled:
                return ResearchResponse(
                    request_id=context.request_id,
                    category=context.category,
                    opportunities=[],
                    error_message="Research job was cancelled.",
                    execution_time_seconds=time.monotonic() - start_time,
                    status=JobStatus.CANCELLED.value,
                    sources_selected=len(sources),
                )

            # Prioritize sources with proven deterministic adapters within the same priority tier
            sources = sorted(
                sources,
                key=lambda s: (
                    getattr(s, "priority", 2),
                    0 if s.id.lower() in self._DETERMINISTIC_PRIORITY_IDS else 1,
                    s.id,
                ),
            )

            if self.settings.source_routing_enabled and not context.custom_urls:
                # Hostname browser transport is still fail-closed. No source is
                # removed: deep search retains full fallback/coverage.
                sources = self.source_observations.rank(sources,context.category,browser_available=False)
            await _emit_progress("Fetching selected sources")

            # 2. Bounded concurrency + per-source timeout + overall job deadline
            warnings: List[str] = []
            source_timeout = float(getattr(self.settings, "research_source_timeout_seconds", 15.0))
            job_deadline = float(getattr(self.settings, "research_job_deadline_seconds", 45.0))
            if request_deadline.get() is not None:
                job_deadline = max(0.0, min(job_deadline, request_deadline.get() - start_time))
            max_concurrent = min(len(sources), max(1, self.settings.research_max_concurrent_sources))
            sem = asyncio.Semaphore(max_concurrent)

            job_ai_state: Dict[str, Any] = {
                "requests_made": 0,
                "max_requests": int(getattr(self.settings, "ai_max_requests_per_job", 0)),
                "max_process_requests": int(getattr(self.settings, "ai_max_requests_per_process", 3)),
                "tavily_queries_made": 0,
                "max_tavily_queries": int(getattr(self.settings, "tavily_max_queries_per_job", 2)),
                "extraction_errors": 0,
                "lock": asyncio.Lock(),
            }

            diagnostics_by_id: Dict[str, SourceDiagnostic] = {
                s.id: SourceDiagnostic(source_id=s.id, source_name=s.name, url=s.url)
                for s in sources
            }

            async def process_source(source: SourceConfig) -> List[Opportunity]:
                diag = diagnostics_by_id[source.id]
                src_start = time.perf_counter()
                async with sem:
                    if context.is_cancelled:
                        diag.duration_seconds = time.perf_counter() - src_start
                        diag.failure_reason = "Cancelled"
                        return []
                    remaining_job = job_deadline - (time.monotonic() - start_time)
                    if remaining_job <= 0.05:
                        diag.duration_seconds = time.perf_counter() - src_start
                        diag.fetch_result = SourceOutcome.TIMEOUT.value
                        diag.outcome = SourceOutcome.TIMEOUT.value
                        diag.failure_reason = f"Skipped: insufficient remaining job deadline ({remaining_job:.1f}s)"
                        return []
                    try:
                        opps = await asyncio.wait_for(
                            self._research_reusable_source(
                                source,
                                context,
                                warnings=warnings,
                                job_ai_state=job_ai_state,
                                diag=diag,
                                source_timeout=min(source_timeout, max(1.0, remaining_job)),
                            ),
                            timeout=min(source_timeout, max(1.0, remaining_job)),
                        )
                        diag.duration_seconds = time.perf_counter() - src_start
                        return opps
                    except asyncio.TimeoutError:
                        diag.duration_seconds = time.perf_counter() - src_start
                        diag.fetch_result = SourceOutcome.TIMEOUT.value
                        diag.outcome = SourceOutcome.TIMEOUT.value
                        diag.failure_reason = f"Source timed out after {source_timeout:.1f}s"
                        warn_msg = f"{source.name}: Source timed out after {source_timeout:.0f}s"
                        logger.warning("SOURCE_TIMEOUT: %s (%s)", source.id, warn_msg)
                        warnings.append(warn_msg)
                        return []
                    except asyncio.CancelledError:
                        diag.duration_seconds = time.perf_counter() - src_start
                        if not diag.failure_reason:
                            diag.failure_reason = "Cancelled"
                        raise
                    except Exception as src_err:
                        diag.duration_seconds = time.perf_counter() - src_start
                        diag.outcome = SourceOutcome.FAILED.value
                        diag.failure_reason = f"{type(src_err).__name__}: {src_err}"
                        warn_msg = f"{source.name}: Source processing error ({type(src_err).__name__})"
                        logger.error("SOURCE_ERROR: %s - %s", source.id, src_err)
                        warnings.append(warn_msg)
                        return []

            budget_limited = False
            def sufficient(completed):
                if self.settings.research_strategy != 'standard' or context.custom_urls:
                    return False
                if len(completed) < min(len(sources),self.settings.research_min_source_coverage):
                    return False
                coverage={s.id for s,task in zip(sources,source_tasks) if task in completed
                    and diagnostics_by_id[s.id].fetch_result==SourceOutcome.FETCHED_WITH_CONTENT.value
                    and not diagnostics_by_id[s.id].failure_reason}
                if len(coverage)<min(len(sources),self.settings.research_min_source_coverage):
                    return False
                candidates=[]
                for task in completed:
                    if not task.cancelled() and task.exception() is None:
                        candidates.extend(task.result())
                unique=self.deduplicator.deduplicate(candidates)
                verified=[self.freshness.evaluate_opportunity(o,o.evidence_summary) for o in unique]
                criteria=FilterCriteria.model_validate(filter_criteria.model_dump()) if filter_criteria else FilterCriteria(
                    category=context.category, free_only=(context.filters or {}).get('free_only',False))
                criteria.verified_only=True
                if not filter_criteria:
                    mode=str((context.filters or {}).get('mode','')).lower()
                    criteria.participation_mode={'online':'Online','offline':'Offline','in-person':'Offline','hybrid':'Hybrid'}.get(mode)
                matching=self.filters.apply(verified,criteria)
                if context.preferences:
                    matching=[o for o in matching if matches(o,context.preferences,timezone_name=self.settings.app_timezone)]
                return len(matching)>=self.settings.research_verified_result_target

            source_tasks = [asyncio.create_task(process_source(s), name=f"src_{s.id}") for s in sources]
            try:
                done, pending = set(), set(source_tasks)
                while pending:
                    completed, pending = await asyncio.wait(pending,
                        timeout=max(0.0,job_deadline-(time.monotonic()-start_time)),
                        return_when=asyncio.FIRST_COMPLETED)
                    done.update(completed)
                    if sufficient(done) and pending:
                        budget_limited=True
                        record('optimization.early_stop')
                        warnings.append('Configured standard-search budget reached after verified results and minimum source coverage; remaining sources were not fully researched.')
                        break
                    if not completed:
                        break
            except asyncio.CancelledError:
                context.cancel()
                for t in source_tasks:
                    if not t.done():
                        t.cancel()
                await asyncio.gather(*source_tasks, return_exceptions=True)
                raise

            deadline_reached = bool(pending) and not budget_limited
            if pending:
                logger.warning(
                    ("RESEARCH_BUDGET_REACHED: %s after %.1fs (%d pending sources cancelled)" if budget_limited else "RESEARCH_JOB_DEADLINE_REACHED: %s after %.1fs (%d pending sources cancelled)"),
                    context.request_id,
                    time.monotonic()-start_time if budget_limited else job_deadline,
                    len(pending),
                )
                for p in pending:
                    p.cancel()
                await asyncio.gather(*pending, return_exceptions=True)
                for s, task in zip(sources, source_tasks):
                    d = diagnostics_by_id[s.id]
                    if task in pending and budget_limited:
                        d.fetch_result = SourceOutcome.BUDGET_LIMITED.value
                        d.outcome = SourceOutcome.BUDGET_LIMITED.value
                        d.failure_reason = 'Configured standard-search result/coverage budget'
                    elif d.failure_reason is None and d.fetch_result == SourceOutcome.FAILED.value:
                        d.fetch_result = SourceOutcome.TIMEOUT.value
                        d.outcome = SourceOutcome.TIMEOUT.value
                        d.failure_reason = f"Job deadline ({job_deadline:.0f}s) reached"
                if not budget_limited:
                    warnings.append(f"Reached {job_deadline:.0f}s time limit; skipped {len(pending)} slow source(s).")

            if context.is_cancelled:
                diag_list = [diagnostics_by_id[s.id] for s in sources]
                fetched_cnt = sum(1 for d in diag_list if d.fetch_result == SourceOutcome.FETCHED_WITH_CONTENT.value)
                blocked_to_cnt = sum(
                    1 for d in diag_list if d.outcome in (SourceOutcome.BLOCKED_403.value, SourceOutcome.TIMEOUT.value)
                )
                extracted_src_cnt = sum(1 for d in diag_list if d.extracted_count > 0)
                return ResearchResponse(
                    request_id=context.request_id,
                    category=context.category,
                    opportunities=[],
                    error_message="Research job was cancelled.",
                    warnings=warnings,
                    execution_time_seconds=time.monotonic() - start_time,
                    status=JobStatus.CANCELLED.value,
                    sources_selected=len(sources),
                    sources_succeeded=fetched_cnt,
                    sources_failed=len(sources) - fetched_cnt,
                    sources_fetched_with_content=fetched_cnt,
                    sources_blocked_or_timed_out=blocked_to_cnt,
                    sources_extracted=extracted_src_cnt,
                    ai_requests_made=job_ai_state["requests_made"],
                    source_diagnostics=diag_list,
                )

            await _emit_progress("Extracting opportunities")

            all_raw_opps: List[Opportunity] = []
            for task in done:
                if task.cancelled():
                    continue
                exc = task.exception()
                if exc is not None:
                    logger.error("Source task exception: %s", exc)
                    warnings.append(f"Source processing error: {exc}")
                else:
                    res = task.result()
                    if isinstance(res, list):
                        all_raw_opps.extend(res)

            await _emit_progress("Verifying eligibility and deadlines")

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

            if context.preferences:
                criteria = FilterCriteria.model_validate(criteria.model_dump())
                # Do not let legacy freshness/mode rules discard candidates before enrichment.
                criteria.verified_only = False
                criteria.participation_mode = None
                verified_opps = [o for o in verified_opps if matches(
                    o, context.preferences, timezone_name=self.settings.app_timezone, early=True)]
            filtered_opps = self.filters.apply(verified_opps, criteria)

            # Compute detailed OS-018 verification rejection diagnostics
            v_diag = self._compute_verification_diagnostics(
                raw_count=len(all_raw_opps),
                deduped_opps=deduped_opps,
                evaluated_opps=verified_opps,
                filtered_opps=filtered_opps,
                criteria=criteria,
                extraction_errors=job_ai_state.get("extraction_errors", 0),
            )

            # 5b. Bounded metadata enrichment (official detail pages + optional Groq)
            groq_search_calls = 0
            groq_extract_calls = 0
            remaining_for_enrich = max(0.0, job_deadline - (time.monotonic() - start_time))
            context.metadata['ai_requests_made']=job_ai_state['requests_made']
            if filtered_opps and remaining_for_enrich > 1.5 and not context.is_cancelled:
                try:
                    groq_search_calls, groq_extract_calls = await asyncio.wait_for(
                        self.enricher.enrich_opportunities(
                            filtered_opps,
                            context,
                            remaining_budget_seconds=remaining_for_enrich,
                        ),
                        timeout=remaining_for_enrich,
                    )
                except asyncio.TimeoutError:
                    deadline_reached = True
                    logger.warning("Enrichment bounded at job deadline (%.1fs).", job_deadline)
                except asyncio.CancelledError:
                    raise
                except Exception as enrich_err:
                    logger.warning("Non-fatal metadata enrichment error: %s", enrich_err)

            if context.preferences:
                filtered_opps = [o for o in filtered_opps if matches(
                    o, context.preferences, timezone_name=self.settings.app_timezone)]
                for o in filtered_opps:
                    o.freshness_status = FreshnessStatus.VERIFIED_OPEN
                v_diag = self._compute_verification_diagnostics(
                    raw_count=len(all_raw_opps), deduped_opps=deduped_opps,
                    evaluated_opps=verified_opps, filtered_opps=filtered_opps,
                    criteria=criteria, extraction_errors=job_ai_state.get("extraction_errors", 0))

            if not job_ai_state["requests_made"] and not groq_search_calls and not groq_extract_calls:
                record("research.deterministic")
            verified_by_source: Dict[str, int] = {}
            for o in filtered_opps:
                verified_by_source[o.source_id] = verified_by_source.get(o.source_id, 0) + 1

            diag_list: List[SourceDiagnostic] = []
            for s in sources:
                d = diagnostics_by_id[s.id]
                v_cnt = verified_by_source.get(s.id, 0)
                d.verified_count = v_cnt
                if self.settings.source_routing_enabled and d.cache_result in ('load','disabled') and isinstance(self.registry.get_source_by_id(s.id),SourceConfig):
                    evidence=[ev for o in filtered_opps if o.source_id==s.id for ev in o.field_evidence.values()]
                    completeness=sum(ev.status=='VERIFIED_VALUE' for ev in evidence)/max(1,len(evidence))
                    self.source_observations.observe((s.id,context.category),success=d.fetch_result==SourceOutcome.FETCHED_WITH_CONTENT.value,
                        useful=v_cnt>0,evidence=completeness,duration=d.duration_seconds)
                with source_scope(s.id):
                    record("source.candidates", d.extracted_count)
                    record("source.duplicates", max(0, sum(o.source_id == s.id for o in all_raw_opps) - sum(o.source_id == s.id for o in deduped_opps)))
                    record("source.verified", v_cnt)
                    record("source.rejected", max(0, d.extracted_count-v_cnt))
                if v_cnt > 0:
                    d.verification_result = SourceOutcome.VERIFIED_WITH_RESULTS.value
                    d.outcome = SourceOutcome.VERIFIED_WITH_RESULTS.value
                elif d.extracted_count > 0:
                    d.verification_result = "VERIFIED_WITHOUT_RESULTS"
                diag_list.append(d)

            sources_fetched_with_content = sum(
                1 for d in diag_list if d.fetch_result == SourceOutcome.FETCHED_WITH_CONTENT.value
            )
            sources_blocked_or_timed_out = sum(
                1 for d in diag_list if d.outcome in (SourceOutcome.BLOCKED_403.value, SourceOutcome.TIMEOUT.value)
            )
            sources_extracted = sum(1 for d in diag_list if d.extracted_count > 0)
            sources_succeeded = sources_fetched_with_content
            sources_failed = len(sources) - sources_succeeded

            await _emit_progress("Preparing results")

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
                    event_date=o.event_date,
                    event_end_date=o.event_end_date,
                    organizer=o.organizer,
                    opportunity_subtype=o.opportunity_subtype,
                    grant_amount=o.grant_amount,
                    eligibility=o.eligibility,
                    geography=o.geography,
                    application_channel=(
                        "Online official application portal"
                        if (o.category == "grants" and (o.official_source_url or "").startswith("https://"))
                        else "Unknown"
                    ),
                    field_evidence=dict(o.field_evidence or {}),
                )
                for o in filtered_opps
            ]

            elapsed = time.monotonic() - start_time
            if items:
                record("stage.first_result.seconds", elapsed)
            for opp in filtered_opps:
                with source_scope(opp.source_id):
                    evidence = list((opp.field_evidence or {}).values())
                    record("source.evidence_complete", sum(e.status == "VERIFIED_VALUE" and bool(e.source_url) and bool(e.evidence_excerpt) for e in evidence) / max(1, len(evidence)))
            if budget_limited:
                final_status = JobStatus.PARTIAL.value
                err_msg = None
            elif deadline_reached:
                if items:
                    final_status = JobStatus.PARTIAL.value
                    err_msg = None
                else:
                    final_status = JobStatus.FAILED.value
                    err_msg = (
                        f"Research reached the {job_deadline:.0f}s time limit before verified "
                        "opportunities could be retrieved."
                    )
            else:
                final_status = JobStatus.COMPLETED.value
                err_msg = None

            total_ai_calls = job_ai_state["requests_made"] + groq_search_calls + groq_extract_calls
            logger.info(
                "RESEARCH_RUN_%s: %s, selected=%d, fetched=%d, blocked_or_timeout=%d, extracted_sources=%d, found=%d, verified=%d, ai_reqs=%d, elapsed=%.2fs",
                final_status,
                context.request_id,
                len(sources),
                sources_fetched_with_content,
                sources_blocked_or_timed_out,
                sources_extracted,
                len(all_raw_opps),
                len(items),
                total_ai_calls,
                elapsed,
            )

            return ResearchResponse(
                request_id=context.request_id,
                category=context.category,
                opportunities=items,
                error_message=err_msg,
                warnings=warnings,
                execution_time_seconds=elapsed,
                status=final_status,
                sources_selected=len(sources),
                sources_succeeded=sources_succeeded,
                sources_failed=sources_failed,
                sources_fetched_with_content=sources_fetched_with_content,
                sources_blocked_or_timed_out=sources_blocked_or_timed_out,
                sources_extracted=sources_extracted,
                opportunities_extracted=len(all_raw_opps),
                opportunities_verified=len(items),
                ai_requests_made=total_ai_calls,
                groq_browser_search_calls_made=groq_search_calls,
                groq_extraction_calls_made=groq_extract_calls,
                tavily_requests_made=job_ai_state.get("tavily_queries_made", 0),
                ai_budget_snapshot=get_global_ai_budget().snapshot(),
                verification_diagnostics=v_diag,
                source_diagnostics=diag_list,
            )

        except asyncio.CancelledError:
            logger.info("RESEARCH_RUN_CANCELLED: %s", context.request_id)
            return ResearchResponse(
                request_id=context.request_id,
                category=context.category,
                opportunities=[],
                error_message="Research job was cancelled.",
                execution_time_seconds=time.monotonic() - start_time,
                status=JobStatus.CANCELLED.value,
            )
        except Exception as err:
            logger.error("RESEARCH_RUN_FAILED: %s - %s", context.request_id, err)
            return ResearchResponse(
                request_id=context.request_id,
                category=context.category,
                opportunities=[],
                error_message=str(err),
                execution_time_seconds=time.monotonic() - start_time,
                status=JobStatus.FAILED.value,
            )
        finally:
            cleanup_request(context)

    async def _fetch_source_page(
        self,
        source: SourceConfig,
        timeout_seconds: Optional[float] = None,
    ) -> Any:
        """Invoke PageFetcher.fetch safely, preserving compatibility with simple mocked fetchers."""
        try:
            sig = inspect.signature(self.fetcher.fetch)
            kwargs: Dict[str, Any] = {}
            if "access_method" in sig.parameters:
                kwargs["access_method"] = source.access_method
            if "timeout_seconds" in sig.parameters and timeout_seconds is not None:
                kwargs["timeout_seconds"] = timeout_seconds
            if kwargs:
                return await self.fetcher.fetch(source.url, **kwargs)
        except (ValueError, TypeError):
            pass
        return await self.fetcher.fetch(source.url)

    def _discovery_key(self, source, context):
        if (not self.settings.public_cache_enabled or context.custom_urls or source.auth_required
                or not source.can_auto_fetch or self._injected_ai_client):
            return None
        # One current catalog snapshot supplies identity and policy-key material.
        # Rebuilding the catalog separately for lookup was measurable overhead.
        catalog = self.registry.load_all_sources()
        registered = next((s for s in catalog if s.id == source.id), None)
        if not isinstance(registered, SourceConfig) or registered != source:
            return None
        if not self.registry.is_url_allowed_for_auto_fetch(source.url):
            return None
        # Full source/policy and config scope, including category. No credential
        # values, user preferences, IDs or request payloads enter the key.
        fields = ('ai_enabled','ai_enrichment_enabled','gemini_enrichment_enabled','groq_enrichment_enabled',
                  'groq_browser_search_enabled','ai_model','groq_structured_extraction_model',
                  'groq_browser_search_model','ai_primary_provider','ai_fallback_provider',
                  'ai_max_requests_per_job','ai_max_requests_per_process','playwright_fallback_enabled',
                  'research_source_timeout_seconds','research_request_timeout_seconds','playwright_timeout_ms',
                  'ai_max_input_chars','ai_request_timeout_seconds','gemini_request_timeout_seconds',
                  'groq_request_timeout_seconds','ai_provider_failover_mode','ai_max_concurrent_requests',
                  'app_timezone','adaptive_ai_enabled','public_cache_html_ttl_seconds',
                  'public_cache_api_ttl_seconds','public_cache_dynamic_ttl_seconds')
        scope = {'source': asdict(source), 'category': context.category or 'all',
                 'policies': [(s.id,s.url,s.canonical_base_url,s.enabled,s.access_method,s.auth_required,s.robots_tos_status,s.health_status) for s in catalog],
                 'config': {f:getattr(self.settings,f,None) for f in fields},
                 'schema': 'public-discovery-v1:structured-ref-v3:evidence-v3'}
        return hashlib.sha256(json.dumps(scope,sort_keys=True).encode()).hexdigest()

    async def _enrich_page(self, text, payload, context, job_ai_state, timeout):
        started=time.monotonic()
        budget=float(timeout or self.settings.research_source_timeout_seconds)
        async def call():
            result=await self.enricher.provider_manager.enrich_metadata_sequentially(
                text,payload,context,job_requests_made=job_ai_state['requests_made'] if job_ai_state else 0,
                remaining_deadline_seconds=max(0.,budget-(time.monotonic()-started)))
            if job_ai_state is not None:
                job_ai_state['requests_made']+=result.requests_made
            context.metadata['source_ai_dispatches']=context.metadata.get('source_ai_dispatches',0)+result.requests_made
            return result
        if job_ai_state is not None and job_ai_state.get('lock') is not None:
            # Per-job serialization protects its cumulative budget across sources;
            # no global/cache lock is held during a provider operation.
            async with job_ai_state['lock']:
                return await call()
        return await call()

    def _reuse_ttl(self, source, opportunities):
        from app.utils.dates import deadline_instant
        ttl = (self.settings.public_cache_api_ttl_seconds if source.access_method == 'OFFICIAL_API'
               else self.settings.public_cache_dynamic_ttl_seconds if source.access_method in {'PLAYWRIGHT_PUBLIC','JAVASCRIPT_RENDERED'} or source.parser_type == 'javascript_rendered'
               else self.settings.public_cache_html_ttl_seconds)
        for opp in opportunities:
            deadline = deadline_instant(opp.registration_deadline, self.settings.app_timezone, end_of_day=True)
            if deadline is not None:
                remaining = (deadline-datetime.now(timezone.utc)).total_seconds()
                ttl = min(ttl, max(0., remaining))
                if remaining < 3600:
                    ttl = min(ttl, 15.)
        return ttl

    async def _research_reusable_source(self, source, context, warnings=None, job_ai_state=None, diag=None, source_timeout=None):
        if not self.registry.is_url_allowed_for_auto_fetch(source.url):
            if diag is not None:
                diag.failure_reason = 'SOURCE_POLICY_REJECTED'
            return []
        key = self._discovery_key(source, context)
        public_category = context.category
        if key is None:
            return await self._research_single_source(source, context, warnings, job_ai_state, diag, source_timeout)
        async def discover():
            public_context = RequestContext(category=public_category, user_id='public', chat_id='public')
            diagnostics = SourceDiagnostic(source_id=source.id, source_name=source.name, url=source.url)
            local_warnings = []
            token = request_deadline.set(None)
            try:
                with count_provider_attempts() as attempts:
                    opportunities = await self._research_single_source(source, public_context,
                        local_warnings, job_ai_state, diagnostics, self.reuse.lifetime)
                requests = attempts[0] if attempts[0] or not public_context.metadata.get('source_ai_dispatches') else None
                payload = {'opportunities':[o.model_dump() for o in opportunities],
                           'diagnostics':asdict(diagnostics), 'warnings':local_warnings, 'ai_requests':requests}
                # Errors, timeouts, blocked/empty documents and degraded provider
                # calls are never cached as successful empty discoveries.
                good = (diagnostics.fetch_result == SourceOutcome.FETCHED_WITH_CONTENT.value
                    and not diagnostics.failure_reason and not local_warnings
                    and not public_context.metadata.get('incomplete_enrichment')
                    and bool(opportunities or public_context.metadata.get('verified_empty')))
                return payload, self._reuse_ttl(source, opportunities) if good else 0
            finally:
                request_deadline.reset(token)
                cleanup_request(public_context)
        payload, origin = await self.reuse.get(key, discover)
        # Policy checked again after awaits, including concurrent configuration changes.
        if self._discovery_key(source, context) != key:
            return []
        if diag is not None:
            for field, value in payload['diagnostics'].items():
                setattr(diag, field, value)
            diag.cache_result=origin
        if warnings is not None:
            warnings.extend(payload['warnings'])
        return [Opportunity.model_validate(o) for o in payload['opportunities']]

    @source_timed
    async def _research_single_source(
        self,
        source: SourceConfig,
        context: RequestContext,
        warnings: Optional[List[str]] = None,
        job_ai_state: Optional[Dict[str, Any]] = None,
        diag: Optional[SourceDiagnostic] = None,
        source_timeout: Optional[float] = None,
    ) -> List[Opportunity]:
        """Fetch, parse, and extract opportunities from a single website source."""
        source_diag = diag
        if not source.can_auto_fetch:
            logger.info("SKIP_NON_FETCHABLE_SOURCE: %s (%s)", source.id, source.access_method)
            if source_diag is not None:
                source_diag.outcome = SourceOutcome.FAILED.value
                source_diag.failure_reason = f"Non-fetchable access_method: {source.access_method}"
            return []

        record("source.attempt")
        page = await self._fetch_source_page(source, timeout_seconds=source_timeout)
        record("source.success" if page.is_success else "source.failure")
        if page.engine_used == "http_lightweight":
            record("source.transport_http")
        elif page.engine_used == "playwright":
            record("source.transport_browser")
        if page.status_code == 403 or "POLICY" in (page.error_code or "") or "PINNING_UNAVAILABLE" in (page.error_code or "") or page.error_code == "PLAYWRIGHT_UNAVAILABLE":
            record("source.blocked")
        if "TIMEOUT" in (page.error_code or ""):
            record("source.timeout")
        err_desc = page.error_code or ""
        status_code = getattr(page, "status_code", 0) or 0
        if source_diag is not None:
            source_diag.status_code = status_code
            source_diag.engine_used = getattr(page, "engine_used", "") or ""

        if err_desc == "PLAYWRIGHT_BROWSER_NOT_INSTALLED":
            warn_msg = (
                f"{source.name}: Playwright Chromium not installed. "
                "Run 'playwright install chromium' to enable dynamic browser rendering."
            )
            logger.info("FETCH_FAILED_FOR_SOURCE: %s (%s)", source.id, warn_msg)
            if source_diag is not None:
                source_diag.fetch_result = SourceOutcome.FAILED.value
                source_diag.outcome = SourceOutcome.FAILED.value
                source_diag.failure_reason = "PLAYWRIGHT_BROWSER_NOT_INSTALLED"
            if warnings is not None:
                warnings.append(warn_msg)
            return []

        if not page.is_success or not page.has_content:
            classified_err = classify_fetch_error(page)
            is_403 = classified_err == "HTTP_403_BLOCKED"
            is_timeout = classified_err == "NETWORK_TIMEOUT"
            if is_403:
                warn_msg = f"{source.name}: Temporarily blocked by website anti-bot protection (HTTP 403)"
                if source_diag is not None:
                    source_diag.fetch_result = SourceOutcome.BLOCKED_403.value
                    source_diag.outcome = SourceOutcome.BLOCKED_403.value
                    source_diag.failure_reason = "HTTP_403_BLOCKED"
                # Bounded Tavily fallback discovery (never claims to bypass 403; fetches permitted event/organizer URLs)
                fallback_opps = await self._tavily_fallback_for_blocked_source(
                    source=source,
                    context=context,
                    job_ai_state=job_ai_state,
                    source_diag=source_diag,
                    source_timeout=source_timeout,
                )
                if fallback_opps:
                    return fallback_opps
            elif is_timeout:
                warn_msg = f"{source.name}: Fetch timed out ({classified_err})"
                if source_diag is not None:
                    source_diag.fetch_result = SourceOutcome.TIMEOUT.value
                    source_diag.outcome = SourceOutcome.TIMEOUT.value
                    source_diag.failure_reason = classified_err
            elif page.is_success and not page.has_content:
                warn_msg = f"{source.name}: Page loaded with empty content"
                if source_diag is not None:
                    source_diag.fetch_result = SourceOutcome.FETCHED_EMPTY.value
                    source_diag.outcome = SourceOutcome.FETCHED_EMPTY.value
                    source_diag.failure_reason = "EMPTY_CONTENT"
            elif classified_err == "HTTP_429_RATE_LIMITED":
                warn_msg = f"{source.name}: Temporarily rate limited by website (HTTP 429)"
                if source_diag is not None:
                    source_diag.fetch_result = SourceOutcome.FAILED.value
                    source_diag.outcome = SourceOutcome.FAILED.value
                    source_diag.failure_reason = classified_err
            elif status_code >= 400:
                warn_msg = f"{source.name}: Server responded with HTTP {status_code}"
                if source_diag is not None:
                    source_diag.fetch_result = SourceOutcome.FAILED.value
                    source_diag.outcome = SourceOutcome.FAILED.value
                    source_diag.failure_reason = classified_err
            else:
                warn_msg = f"{source.name}: Could not load page content ({classified_err})"
                if source_diag is not None:
                    source_diag.fetch_result = SourceOutcome.FAILED.value
                    source_diag.outcome = SourceOutcome.FAILED.value
                    source_diag.failure_reason = classified_err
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
            if source_diag is not None:
                source_diag.fetch_result = SourceOutcome.BLOCKED_403.value
                source_diag.outcome = SourceOutcome.BLOCKED_403.value
                source_diag.failure_reason = "Anti-bot verification challenge"
            if warnings is not None:
                warnings.append(warn_msg)
            return []

        if source_diag is not None:
            source_diag.fetch_result = SourceOutcome.FETCHED_WITH_CONTENT.value
            source_diag.outcome = SourceOutcome.FETCHED_WITH_CONTENT.value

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
            if source_diag is not None:
                source_diag.extraction_result = SourceOutcome.EXTRACTED_WITHOUT_RESULTS.value
                source_diag.outcome = SourceOutcome.EXTRACTED_WITHOUT_RESULTS.value
                source_diag.failure_reason = "No relevant opportunity keywords found"
            if warnings is not None:
                warnings.append(warn_msg)
            return []

        # 3. Deterministic extraction first (OS-014, OS-018); Gemma is optional and disabled by default
        noun=(context.category or source.category).replace('_',' ')
        context.metadata['verified_empty']=bool(re.fullmatch(
            r'no (?:open|upcoming|available) (?:'+re.escape(noun)+r'|opportunities)(?: found)?[.!]?',page.text.strip(),re.I))
        discovery_key = self._discovery_key(source, context)
        fingerprint_key = None
        cached_extraction = None
        if discovery_key:
            fingerprint_key = discovery_key + ':' + hashlib.sha256((page.text+'\0'+page.raw_html).encode()).hexdigest()
            cached_extraction = self.reuse.extraction.get(fingerprint_key)
        fingerprint_ai_checked = False
        if cached_extraction is not None:
            fingerprint_ai_checked = cached_extraction.get('ai_checked',False)
            det_items = [ExtractedOpportunity.model_validate(item) for item in cached_extraction['items']]
            if fingerprint_ai_checked and isinstance(cached_extraction.get('provider_attempts'),int):
                record('cache.avoided_provider',cached_extraction['provider_attempts'])
            record('cache.fingerprint_match')
            record('cache.avoided_extraction')
        else:
            det_items = self.deterministic_extractor.extract(
                source,
                page,
                target_category=context.category,
            )
            if fingerprint_key:
                record('cache.fingerprint_changed' if any(k.startswith(discovery_key+':') for k in self.reuse.extraction.data) else 'cache.fingerprint_miss')
        if det_items:
            evidence_text = f"{page.text}\n{page.raw_html}" if page.raw_html else page.text
            det_items = self.ai.validator.validate_all(det_items, source_text=evidence_text, accessed_source_url=source.url)
            det_items = [
                item
                for item in det_items
                if (item.title or "").strip() and (item.official_source_url or "").strip()
            ]

        if fingerprint_key and cached_extraction is None and (det_items or context.metadata.get('verified_empty')):
            self.reuse.extraction.put(fingerprint_key, {'items':[it.model_dump() for it in det_items],'ai_checked':False}, 300.)

        if not det_items and context.metadata.get('verified_empty'):
            if source_diag is not None:
                source_diag.extraction_result=SourceOutcome.EXTRACTED_WITHOUT_RESULTS.value
                source_diag.outcome=SourceOutcome.EXTRACTED_WITHOUT_RESULTS.value
            return []

        if self.settings.adaptive_ai_enabled:
            had_candidates = bool(det_items)
            raw_candidate_count = len(det_items)
            unique={}
            for item in det_items:
                candidate=Opportunity.model_validate({**item.model_dump(),'evidence_summary':item.evidence_snippet})
                state=self.freshness.evaluate_opportunity(candidate,candidate.evidence_summary).freshness_status
                if state in (FreshnessStatus.EXPIRED,FreshnessStatus.CLOSED):
                    record('optimization.deterministic_rejected')
                    continue
                unique.setdefault((item.title.casefold(),item.official_source_url),item)
            det_items=list(unique.values())
            if had_candidates and not det_items:
                if source_diag is not None:
                    source_diag.extracted_count = raw_candidate_count
                    source_diag.extraction_result = SourceOutcome.EXTRACTED_WITH_RESULTS.value
                    source_diag.outcome = 'REJECTED_STALE'
                return []
        extracted_items: List[ExtractedOpportunity] = []
        breaker = getattr(self.ai, "circuit_breaker", None)
        breaker_available = (
            breaker.is_available()
            if isinstance(breaker, AICircuitBreaker)
            else True
        )
        global_budget = get_global_ai_budget()
        gemma_enrichment_allowed = bool(
            self._injected_ai_client
            or (
                self.settings.ai_enabled
                and (
                    getattr(self.settings, "ai_enrichment_enabled", False)
                    or getattr(self.settings, "gemini_enrichment_enabled", False)
                )
            )
        )

        async def _consume_ai_budget() -> bool:
            if context.is_cancelled:
                global_budget.record_cancelled()
                return False
            if self._injected_ai_client:
                if job_ai_state is None:
                    return True
                max_inj = max(3, int(job_ai_state.get("max_requests", 3)))
                lock = job_ai_state.get("lock")
                if lock is not None:
                    async with lock:
                        if job_ai_state["requests_made"] >= max_inj:
                            return False
                        job_ai_state["requests_made"] += 1
                        return True
                if job_ai_state["requests_made"] >= max_inj:
                    return False
                job_ai_state["requests_made"] += 1
                return True
            if job_ai_state is None:
                return global_budget.try_acquire(int(getattr(self.settings, "ai_max_requests_per_process", 3)))
            lock = job_ai_state.get("lock")
            max_proc = int(job_ai_state.get("max_process_requests", getattr(self.settings, "ai_max_requests_per_process", 3)))
            if lock is not None:
                async with lock:
                    if job_ai_state["requests_made"] >= job_ai_state["max_requests"]:
                        global_budget.record_skipped()
                        return False
                    if not global_budget.try_acquire(max_proc):
                        return False
                    job_ai_state["requests_made"] += 1
                    return True
            if job_ai_state["requests_made"] >= job_ai_state["max_requests"]:
                global_budget.record_skipped()
                return False
            if not global_budget.try_acquire(max_proc):
                return False
            job_ai_state["requests_made"] += 1
            return True

        if det_items:
            # Never call AI in production for sources with complete deterministic extraction;
            # when enrichment is explicitly enabled, route through ProviderManager (Groq -> Gemini).
            extracted_items = det_items
            if (
                (
                    (self._injected_ai_client and bool(self.settings.gemini_api_key))
                    or getattr(self.settings, "ai_enrichment_enabled", False)
                )
                and self.settings.ai_enabled
                and self._needs_ai_enrichment(det_items)
                and not fingerprint_ai_checked
            ):
                if self._injected_ai_client:
                    if not breaker_available:
                        diag = (
                            f"{source.name}: AI enrichment unavailable (circuit breaker active); "
                            "delivered deterministic structured extraction."
                        )
                        if warnings is not None and diag not in warnings:
                            warnings.append(diag)
                    elif await _consume_ai_budget():
                        enrichment_timeout = min(
                            5.0,
                            float(getattr(self.settings, "ai_request_timeout_seconds", 12)),
                        )
                        try:
                            extraction = await asyncio.wait_for(
                                self.ai.extract_and_validate(page.text, source_url=source.url),
                                timeout=enrichment_timeout,
                            )
                            if extraction.opportunities:
                                self._enrich_deterministic_items(extracted_items, extraction.opportunities)
                            else:
                                reason = extraction.reasoning_summary or "provider unavailable"
                                diag_msg = (
                                    f"{source.name}: AI enrichment unavailable ({reason}); "
                                    "delivered deterministic structured extraction."
                                )
                                if warnings is not None and diag_msg not in warnings:
                                    warnings.append(diag_msg)
                        except asyncio.TimeoutError:
                            diag_msg = (
                                f"{source.name}: AI enrichment timed out after {enrichment_timeout:.0f}s; "
                                "delivered deterministic structured extraction."
                            )
                            if warnings is not None and diag_msg not in warnings:
                                warnings.append(diag_msg)
                else:
                    metadata_payload=[{"title":it.title,"official_source_url":it.official_source_url or source.url,
                        "category":it.category,"accessed_source_url":source.url,
                        "missing_fields":[field for field in ('registration_deadline','prize_pool','eligibility','participation_mode','location','participation_fee') if getattr(it,field,'Unknown') in ('Unknown','',None)]} for it in det_items[:5]]
                    enrichment_text=compact_input(page.text,metadata_payload,self.settings.ai_max_input_chars) if self.settings.adaptive_ai_enabled else page.text
                    pm_res = await self._enrich_page(enrichment_text,metadata_payload,context,job_ai_state,source_timeout)
                    applied=0
                    if pm_res.provider_used in ('groq','gemini') and pm_res.items and page.is_success:
                        applied=self.enricher.apply_grounded_page_results(det_items, pm_res.items, evidence_text, source.url, provider=pm_res.provider_used)
                    context.metadata['incomplete_enrichment']=self._needs_ai_enrichment(det_items)
                    if fingerprint_key and applied and pm_res.selection_reason in ('primary_success','failover_success'):
                        self.reuse.extraction.put(fingerprint_key,{'items':[it.model_dump() for it in det_items],
                            'ai_checked':not context.metadata['incomplete_enrichment'],'provider_attempts':provider_attempt_count()},300.)
                    if not pm_res.items and pm_res.error_summary and warnings is not None:
                        diag_msg = (
                            f"{source.name}: AI enrichment unavailable ({pm_res.selection_reason}); "
                            "delivered deterministic structured extraction."
                        )
                        if diag_msg not in warnings:
                            warnings.append(diag_msg)
        else:
            # Extract opportunities via AI layer only when explicitly enabled (or injected in tests)
            if not gemma_enrichment_allowed:
                global_budget.record_skipped()
                logger.debug("AI_EXTRACTION_DISABLED_DEFAULT: %s (deterministic mode)", source.id)
            elif self._injected_ai_client:
                if not breaker_available:
                    global_budget.record_skipped()
                    logger.info("AI_EXTRACTION_SKIPPED_BREAKER: %s", source.id)
                    if warnings is not None:
                        diag = f"{source.name}: AI extraction skipped (provider temporarily unavailable)."
                        if diag not in warnings:
                            warnings.append(diag)
                elif not await _consume_ai_budget():
                    logger.info("AI_EXTRACTION_SKIPPED_BUDGET: %s (AI request budget reached)", source.id)
                    if warnings is not None:
                        diag = f"{source.name}: AI extraction skipped (AI request budget reached)."
                        if diag not in warnings:
                            warnings.append(diag)
                else:
                    try:
                        extraction = await self.ai.extract_and_validate(page.text, source_url=source.url)
                        if extraction.opportunities:
                            global_budget.record_success()
                        else:
                            global_budget.record_failure()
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
                    except asyncio.CancelledError:
                        global_budget.record_cancelled()
                        raise
                    except Exception:
                        global_budget.record_failure()
                        if job_ai_state is not None:
                            job_ai_state["extraction_errors"] = job_ai_state.get("extraction_errors", 0) + 1
                        raise
            else:
                context.metadata['incomplete_enrichment']=True
                if self.settings.adaptive_ai_enabled:
                    record('optimization.unusable_dispatch_skipped')
                    return []
                pm_res = await self._enrich_page(page.text,
                    [{"title":source.name,"official_source_url":source.url}],context,job_ai_state,source_timeout)
                if not pm_res.items and pm_res.selection_reason == "AI_SKIPPED_INSUFFICIENT_DEADLINE" and warnings is not None:
                    diag = f"{source.name}: AI enrichment skipped (insufficient remaining deadline)."
                    if diag not in warnings:
                        warnings.append(diag)

        if source_diag is not None:
            source_diag.extracted_count = len(extracted_items)
            if extracted_items:
                source_diag.extraction_result = SourceOutcome.EXTRACTED_WITH_RESULTS.value
                source_diag.outcome = SourceOutcome.EXTRACTED_WITH_RESULTS.value
            else:
                source_diag.extraction_result = SourceOutcome.EXTRACTED_WITHOUT_RESULTS.value
                source_diag.outcome = SourceOutcome.EXTRACTED_WITHOUT_RESULTS.value

        opps: List[Opportunity] = []
        for item in extracted_items:
            raw_category = (item.category or "").lower().replace("-", "_").strip()
            candidate_category = LEGACY_CATEGORY_ALIASES.get(raw_category, raw_category)
            source_categories = {
                LEGACY_CATEGORY_ALIASES.get((category or "").lower().strip(), (category or "").lower().strip())
                for category in (source.supported_categories or []) + [source.category]
            }
            if candidate_category in SIX_TELEGRAM_CATEGORIES:
                if candidate_category not in source_categories:
                    logger.info("Rejecting unsupported extracted category %s for source %s", candidate_category, source.id)
                    continue
                resolved_category = candidate_category
            else:
                resolved_category = source.category

            raw_subtype = (item.opportunity_subtype or "").strip().lower().replace("-", "_")
            subtype = raw_subtype if raw_subtype in SUBTYPE_TO_TELEGRAM_CATEGORY else "Unknown"
            subtype_category = SUBTYPE_TO_TELEGRAM_CATEGORY.get(subtype)
            if subtype_category and subtype_category != resolved_category:
                subtype = "Unknown"
            category_family = get_family_for_category(resolved_category)
            family = get_family_for_subtype(subtype) if subtype != "Unknown" else category_family
            # Enforce career isolation for career-only sources
            if source.category == "internships_ppo":
                resolved_category = "internships_ppo"

            opps.append(
                Opportunity(
                    title=item.title,
                    category=resolved_category,
                    opportunity_family=family.value if family else "Unknown",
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
                    event_end_date=getattr(item, "event_end_date", "Unknown"),
                    timezone_info=item.timezone_info,
                    city=getattr(item, "city", "Unknown"),
                    state=getattr(item, "state", "Unknown"),
                    country=getattr(item, "country", "Unknown"),
                    venue=getattr(item, "venue", "Unknown"),
                    organizer=getattr(item, "organizer", "Unknown"),
                    prize_currency=getattr(item, "prize_currency", "Unknown"),
                    official_source_url=item.official_source_url or source.url,
                    discovery_source_url=source.url if source.is_discovery_only else "",
                    source_id=source.id,
                    source_name=source.name,
                    source_authority=source.authority_level,
                    is_standing_scheme=source.is_standing_scheme,
                    evidence_summary=item.evidence_snippet or page.text[:400],
                    field_evidence=dict(getattr(item, "field_evidence", None) or {}),
                    description=item.evidence_snippet or "",
                )
            )

        from app.research.extractors.structured_evidence import ground_structured_fields
        for opp in opps:
            ground_structured_fields(opp, page)
            ground_preferences(opp, page.text)
        return opps

    @staticmethod
    def _needs_ai_enrichment(det_items: List[ExtractedOpportunity]) -> bool:
        """Return True only when deterministic candidates are missing key user-facing fields."""
        key_fields = (
            "registration_deadline",
            "prize_pool",
            "eligibility",
            "participation_mode",
            "location",
        )
        for item in det_items:
            for field_name in key_fields:
                val = getattr(item, field_name, "Unknown")
                if val in ("Unknown", "", None):
                    return True
        return False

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

    async def _tavily_fallback_for_blocked_source(
        self,
        source: SourceConfig,
        context: RequestContext,
        job_ai_state: Optional[Dict[str, Any]] = None,
        source_diag: Optional[SourceDiagnostic] = None,
        source_timeout: Optional[float] = None,
    ) -> List[Opportunity]:
        """Bounded Tavily discovery + direct permitted fetch when a source (e.g., Devpost) returns 403."""
        if not hasattr(self.search_provider, "is_available") or not self.search_provider.is_available():
            return []

        if job_ai_state is not None:
            lock = job_ai_state.get("lock")
            max_q = int(job_ai_state.get("max_tavily_queries", 2))
            if lock is not None:
                async with lock:
                    if job_ai_state.get("tavily_queries_made", 0) >= max_q:
                        return []
                    job_ai_state["tavily_queries_made"] = job_ai_state.get("tavily_queries_made", 0) + 1
            else:
                if job_ai_state.get("tavily_queries_made", 0) >= max_q:
                    return []
                job_ai_state["tavily_queries_made"] = job_ai_state.get("tavily_queries_made", 0) + 1

        queries = build_category_queries(context.category, source_id=source.id)
        if not queries:
            return []

        search_resp = await self.search_provider.search(
            queries[0],
            max_results=int(getattr(self.settings, "tavily_max_results", 5)),
            search_depth=getattr(self.settings, "tavily_search_depth", "basic"),
            timeout_seconds=min(float(source_timeout or 10.0), float(getattr(self.settings, "tavily_timeout_seconds", 15.0))),
        )
        if not search_resp.is_success or not search_resp.results:
            return []

        discovered_opps: List[Opportunity] = []
        fetch_timeout = min(6.0, float(source_timeout or 10.0))
        for res in search_resp.results[:3]:
            if context.is_cancelled:
                break
            page = await self.fetcher.fetch(res.url, access_method="PUBLIC_HTML", timeout_seconds=fetch_timeout)
            if not page.is_success or not page.has_content:
                continue
            ext_items = self.deterministic_extractor.extract(source, page, target_category=context.category)
            if not ext_items:
                continue
            evidence_text = f"{page.text}\n{page.raw_html}" if page.raw_html else page.text
            validated = self.ai.validator.validate_all(ext_items, source_text=evidence_text)
            for item in validated:
                if not (item.title or "").strip():
                    continue
                raw_cat = (item.category or "").lower().replace("-", "_").strip()
                candidate_cat = LEGACY_CATEGORY_ALIASES.get(raw_cat, raw_cat)
                source_categories = {
                    LEGACY_CATEGORY_ALIASES.get((category or "").lower().strip(), (category or "").lower().strip())
                    for category in (source.supported_categories or []) + [source.category]
                }
                if candidate_cat in SIX_TELEGRAM_CATEGORIES and candidate_cat not in source_categories:
                    continue
                opp_cat = candidate_cat if candidate_cat in SIX_TELEGRAM_CATEGORIES else source.category
                candidate_subtype = (getattr(item, "opportunity_subtype", "") or "").lower().replace("-", "_")
                opp_subtype = candidate_subtype if candidate_subtype in SUBTYPE_TO_TELEGRAM_CATEGORY else "Unknown"
                if SUBTYPE_TO_TELEGRAM_CATEGORY.get(opp_subtype) not in (None, opp_cat):
                    opp_subtype = "Unknown"
                category_family = get_family_for_category(opp_cat)
                family = get_family_for_subtype(opp_subtype) if opp_subtype != "Unknown" else category_family
                discovered_opps.append(
                    Opportunity(
                        title=item.title,
                        category=opp_cat,
                        opportunity_subtype=opp_subtype,
                        opportunity_family=family.value if family else "Unknown",
                        participation_mode=item.participation_mode,
                        participation_fee=item.participation_fee,
                        ppo_internship_info=item.ppo_or_internship,
                        eligibility=item.eligibility,
                        geography=getattr(item, "geography", source.geographic_coverage) or source.geographic_coverage,
                        team_size_restrictions=item.team_size_restrictions,
                        location=item.location,
                        prize_pool=item.prize_pool,
                        registration_start_date=getattr(item, "registration_start_date", "Unknown"),
                        registration_deadline=item.registration_deadline,
                        event_date=getattr(item, "event_date", "Unknown"),
                        event_end_date=getattr(item, "event_end_date", "Unknown"),
                        official_source_url=item.official_source_url or res.url,
                        discovery_source_url=res.url,
                        source_id=source.id,
                        source_name=source.name,
                        source_authority=source.authority_level,
                        is_standing_scheme=source.is_standing_scheme,
                        evidence_summary=item.evidence_snippet or page.text[:400],
                        field_evidence=dict(getattr(item, "field_evidence", None) or {}),
                        description=item.evidence_snippet or "",
                    )
                )

        if discovered_opps and source_diag is not None:
            source_diag.extracted_count = len(discovered_opps)
            source_diag.extraction_result = SourceOutcome.EXTRACTED_WITH_RESULTS.value
            source_diag.failure_reason = "Primary 403; Tavily-discovered event pages fetched"
        return discovered_opps

    @staticmethod
    def _compute_verification_diagnostics(
        raw_count: int,
        deduped_opps: List[Opportunity],
        evaluated_opps: List[Opportunity],
        filtered_opps: List[Opportunity],
        criteria: FilterCriteria,
        extraction_errors: int = 0,
    ) -> VerificationDiagnostics:
        """Compute exact OS-018 verification and rejection-reason counts."""
        rejected_cat = 0
        rejected_stale = 0
        rejected_past_deadline = 0
        rejected_closed = 0
        rejected_missing_ev = 0
        rejected_ambiguous = 0
        passed_freshness = 0

        target_cat = (criteria.category or "").lower().strip()
        compatible = CATEGORY_COMPATIBILITY_MAP.get(target_cat, {target_cat}) if target_cat and target_cat != "all" else None

        allowed_statuses = {FreshnessStatus.VERIFIED_OPEN}
        if criteria.include_rolling:
            allowed_statuses.add(FreshnessStatus.ROLLING)
        if criteria.include_upcoming:
            allowed_statuses.add(FreshnessStatus.UPCOMING)

        for opp in evaluated_opps:
            ev_low = (opp.evidence_summary or "").lower()
            if opp.freshness_status in allowed_statuses:
                passed_freshness += 1
            elif opp.freshness_status == FreshnessStatus.EXPIRED:
                rejected_past_deadline += 1
            elif opp.freshness_status == FreshnessStatus.CLOSED:
                rejected_closed += 1
            elif not (opp.official_source_url or "").strip() or not ev_low.strip():
                rejected_missing_ev += 1
            elif opp.is_standing_scheme or "standing" in ev_low:
                rejected_stale += 1
            else:
                rejected_ambiguous += 1

            if compatible is not None:
                opp_cat = (opp.category or "").lower().strip()
                if opp_cat not in compatible:
                    rejected_cat += 1

        return VerificationDiagnostics(
            raw_discovered=raw_count,
            unique_after_dedup=len(deduped_opps),
            parsed=len(deduped_opps),
            rejected_category_mismatch=rejected_cat,
            rejected_stale=rejected_stale,
            rejected_past_deadline=rejected_past_deadline,
            rejected_explicit_closed=rejected_closed,
            rejected_missing_evidence=rejected_missing_ev,
            rejected_ambiguous_status=rejected_ambiguous,
            extraction_errors=extraction_errors,
            passed_freshness=passed_freshness,
            passed_evidence=passed_freshness,
            final_verified_open=len(filtered_opps),
        )
