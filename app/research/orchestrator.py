"""Research workflow orchestrator coordinating sources, fetching, AI, freshness, and filtering (OS-005, OS-011, OS-012)."""

from __future__ import annotations

import asyncio
import inspect
import logging
import time
from typing import Any, Awaitable, Callable, Dict, List, Optional

from app.ai.budget import get_global_ai_budget
from app.ai.circuit_breaker import AICircuitBreaker
from app.ai.client import AIClient
from app.ai.schemas.opportunity_output import ExtractedOpportunity
from app.config.settings import Settings, get_settings
from app.filters.engine import FilterEngine
from app.freshness.checker import FreshnessChecker
from app.opportunities.deduplication import OpportunityDeduplicator
from app.opportunities.enums import CATEGORY_COMPATIBILITY_MAP, FreshnessStatus, get_family_for_subtype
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

    async def execute_research(
        self,
        context: RequestContext,
        filter_criteria: Optional[FilterCriteria] = None,
        progress_callback: Optional[Callable[[str], Awaitable[None]]] = None,
    ) -> ResearchResponse:
        """Run the end-to-end bounded stateless research pipeline for a request context (OS-012, OS-015)."""
        start_time = time.time()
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
                    execution_time_seconds=time.time() - start_time,
                    status=JobStatus.COMPLETED.value,
                    sources_selected=0,
                )

            if context.is_cancelled:
                return ResearchResponse(
                    request_id=context.request_id,
                    category=context.category,
                    opportunities=[],
                    error_message="Research job was cancelled.",
                    execution_time_seconds=time.time() - start_time,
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

            await _emit_progress("Fetching selected sources")

            # 2. Bounded concurrency + per-source timeout + overall job deadline
            warnings: List[str] = []
            source_timeout = float(getattr(self.settings, "research_source_timeout_seconds", 15.0))
            job_deadline = float(getattr(self.settings, "research_job_deadline_seconds", 45.0))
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
                    remaining_job = job_deadline - (time.time() - start_time)
                    if remaining_job <= 0.05:
                        diag.duration_seconds = time.perf_counter() - src_start
                        diag.fetch_result = SourceOutcome.TIMEOUT.value
                        diag.outcome = SourceOutcome.TIMEOUT.value
                        diag.failure_reason = f"Skipped: insufficient remaining job deadline ({remaining_job:.1f}s)"
                        return []
                    try:
                        opps = await asyncio.wait_for(
                            self._research_single_source(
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

            source_tasks = [asyncio.create_task(process_source(s), name=f"src_{s.id}") for s in sources]
            try:
                done, pending = await asyncio.wait(source_tasks, timeout=job_deadline)
            except asyncio.CancelledError:
                context.cancel()
                for t in source_tasks:
                    if not t.done():
                        t.cancel()
                await asyncio.gather(*source_tasks, return_exceptions=True)
                raise

            deadline_reached = len(pending) > 0
            if pending:
                logger.warning(
                    "RESEARCH_JOB_DEADLINE_REACHED: %s after %.1fs (%d pending sources cancelled)",
                    context.request_id,
                    job_deadline,
                    len(pending),
                )
                for p in pending:
                    p.cancel()
                await asyncio.gather(*pending, return_exceptions=True)
                for s in sources:
                    d = diagnostics_by_id[s.id]
                    if d.failure_reason is None and d.fetch_result == SourceOutcome.FAILED.value:
                        d.fetch_result = SourceOutcome.TIMEOUT.value
                        d.outcome = SourceOutcome.TIMEOUT.value
                        d.failure_reason = f"Job deadline ({job_deadline:.0f}s) reached"
                warnings.append(
                    f"Reached {job_deadline:.0f}s time limit; skipped {len(pending)} slow source(s)."
                )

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
                    execution_time_seconds=time.time() - start_time,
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
            remaining_for_enrich = max(0.0, job_deadline - (time.time() - start_time))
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

            verified_by_source: Dict[str, int] = {}
            for o in filtered_opps:
                verified_by_source[o.source_id] = verified_by_source.get(o.source_id, 0) + 1

            diag_list: List[SourceDiagnostic] = []
            for s in sources:
                d = diagnostics_by_id[s.id]
                v_cnt = verified_by_source.get(s.id, 0)
                d.verified_count = v_cnt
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

            elapsed = time.time() - start_time
            if deadline_reached:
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
                execution_time_seconds=time.time() - start_time,
                status=JobStatus.CANCELLED.value,
            )
        except Exception as err:
            logger.error("RESEARCH_RUN_FAILED: %s - %s", context.request_id, err)
            return ResearchResponse(
                request_id=context.request_id,
                category=context.category,
                opportunities=[],
                error_message=str(err),
                execution_time_seconds=time.time() - start_time,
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

        page = await self._fetch_source_page(source, timeout_seconds=source_timeout)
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
        det_items = self.deterministic_extractor.extract(
            source,
            page,
            target_category=context.category,
        )
        if det_items:
            evidence_text = f"{page.text}\n{page.raw_html}" if page.raw_html else page.text
            det_items = self.ai.validator.validate_all(det_items, source_text=evidence_text)
            det_items = [
                item
                for item in det_items
                if (item.title or "").strip() and (item.official_source_url or "").strip()
            ]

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
                    pm_res = await self.enricher.provider_manager.enrich_metadata_sequentially(
                        page.text,
                        [{"title": it.title, "official_source_url": it.official_source_url or source.url} for it in det_items[:5]],
                        context,
                        job_requests_made=(job_ai_state["requests_made"] if job_ai_state else 0),
                        remaining_deadline_seconds=source_timeout,
                    )
                    if job_ai_state is not None and pm_res.requests_made > 0:
                        job_ai_state["requests_made"] += pm_res.requests_made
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
                pm_res = await self.enricher.provider_manager.enrich_metadata_sequentially(
                    page.text,
                    [{"title": source.name, "official_source_url": source.url}],
                    context,
                    job_requests_made=(job_ai_state["requests_made"] if job_ai_state else 0),
                    remaining_deadline_seconds=source_timeout,
                )
                if job_ai_state is not None and pm_res.requests_made > 0:
                    job_ai_state["requests_made"] += pm_res.requests_made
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
                opp_cat = item.category or source.category
                opp_subtype = getattr(item, "opportunity_subtype", source.opportunity_subtype) or source.opportunity_subtype
                discovered_opps.append(
                    Opportunity(
                        title=item.title,
                        category=opp_cat,
                        opportunity_subtype=opp_subtype,
                        opportunity_family=get_family_for_subtype(opp_subtype).value,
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
