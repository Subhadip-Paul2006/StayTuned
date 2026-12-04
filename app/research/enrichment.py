"""Bounded post-deduplication metadata enrichment (deterministic detail pages + optional Groq) (OS-017)."""

from __future__ import annotations
from app.runtime.metrics import timed

import asyncio
import logging
import time
from typing import Any, Dict, List, Optional, Tuple

from app.ai.manager import ProviderManager
from app.ai.providers.groq import GroqEnrichedField, GroqEnrichedOpportunity, GroqProvider, GroqProviderError
from app.ai.schemas.opportunity_output import ExtractedOpportunity
from app.ai.validators.evidence_validator import EvidenceValidator
from app.config.settings import Settings, get_settings
from app.opportunities.enums import FieldVerificationStatus
from app.opportunities.schemas import FieldEvidence, Opportunity
from app.research.extractors.base import make_field_evidence, merge_field_evidence, utc_now_iso
from app.research.extractors.detail_page import enrich_opportunity_from_page
from app.research.fetchers import PageFetcher
from app.runtime.request_context import RequestContext
from app.sources.registry import SourceRegistry
from app.utils.urls import is_safe_url_reference as is_safe_url

logger = logging.getLogger("opportunity_scout.research.enrichment")

_ENRICH_CHECK_FIELDS = (
    "location",
    "participation_mode",
    "prize_pool",
    "participation_fee",
    "registration_deadline",
)


def _missing_fields_for_opportunity(opp: Opportunity) -> List[str]:
    """Return list of key metadata fields that are still missing and not already VERIFIED_VALUE."""
    missing: List[str] = []
    ev_map = opp.field_evidence or {}
    for fname in _ENRICH_CHECK_FIELDS:
        ev = ev_map.get(fname)
        if ev is not None and ev.status == FieldVerificationStatus.VERIFIED_VALUE.value:
            continue
        val = getattr(opp, fname, "Unknown")
        if val in ("Unknown", "", None):
            missing.append(fname)
    return missing


def _opportunity_to_extracted(opp: Opportunity) -> ExtractedOpportunity:
    return ExtractedOpportunity(
        title=opp.title,
        category=opp.category,
        opportunity_subtype=opp.opportunity_subtype,
        participation_mode=opp.participation_mode,
        participation_fee=opp.participation_fee,
        ppo_or_internship=opp.ppo_internship_info,
        eligibility=opp.eligibility,
        geography=opp.geography,
        team_size_restrictions=opp.team_size_restrictions,
        location=opp.location,
        prize_pool=opp.prize_pool,
        cash_prize=opp.cash_prize,
        grant_amount=opp.grant_amount,
        investment_or_equity=opp.investment_or_equity,
        cloud_credits_or_perks=opp.cloud_credits_or_perks,
        non_cash_benefits=opp.non_cash_benefits,
        registration_start_date=opp.registration_start_date,
        registration_deadline=opp.registration_deadline,
        event_date=opp.event_date,
        event_end_date=opp.event_end_date,
        timezone_info=opp.timezone_info,
        city=opp.city,
        state=opp.state,
        country=opp.country,
        venue=opp.venue,
        organizer=opp.organizer,
        prize_currency=opp.prize_currency,
        official_source_url=opp.official_source_url,
        evidence_snippet=opp.evidence_summary,
        field_evidence=dict(opp.field_evidence or {}),
    )


def _apply_extracted_to_opportunity(opp: Opportunity, ext: ExtractedOpportunity) -> None:
    for fname in (
        "participation_mode",
        "participation_fee",
        "ppo_internship_info",
        "eligibility",
        "team_size_restrictions",
        "location",
        "prize_pool",
        "registration_start_date",
        "registration_deadline",
        "event_date",
        "event_end_date",
        "timezone_info",
        "city",
        "state",
        "country",
        "venue",
        "organizer",
        "prize_currency",
    ):
        ext_attr = "ppo_or_internship" if fname == "ppo_internship_info" else fname
        val = getattr(ext, ext_attr, "Unknown")
        if val not in ("Unknown", "", None):
            setattr(opp, fname, val)
    opp.field_evidence = dict(ext.field_evidence or {})


def _candidate_detail_url(opp: Opportunity) -> str:
    url = (opp.official_source_url or "").strip()
    if not url:
        return ""
    if ".devfolio.co" in url.lower() and url.rstrip("/").endswith(".devfolio.co"):
        return f"{url.rstrip('/')}/overview"
    return url


class MetadataEnricher:
    """Bounded, non-blocking metadata enricher using official detail pages and optional Groq."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        fetcher: Optional[PageFetcher] = None,
        groq_provider: Optional[GroqProvider] = None,
        validator: Optional[EvidenceValidator] = None,
        provider_manager: Optional[ProviderManager] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.fetcher = fetcher
        self.groq = groq_provider or GroqProvider(self.settings)
        self.validator = validator or EvidenceValidator()
        self.source_registry = getattr(fetcher, "source_registry", None)
        if not isinstance(self.source_registry, SourceRegistry):
            self.source_registry = SourceRegistry()
        self.provider_manager = provider_manager or ProviderManager(
            self.settings,
            groq_provider=self.groq,
        )

    async def close(self) -> None:
        if hasattr(self.provider_manager, "close"):
            await self.provider_manager.close()
        elif hasattr(self.groq, "close"):
            await self.groq.close()

    @timed("enrichment")
    async def enrich_opportunities(
        self,
        opportunities: List[Opportunity],
        context: RequestContext,
        remaining_budget_seconds: float,
    ) -> Tuple[int, int]:
        """Enrich top opportunities with missing metadata.

        Returns (groq_browser_search_calls_made, groq_extraction_calls_made).
        Never raises or drops existing opportunities.
        """
        if context.is_cancelled or not opportunities or remaining_budget_seconds <= 1.5:
            return 0, 0

        max_items = max(0, int(getattr(self.settings, "groq_max_enrichment_items_per_job", 5)))
        if max_items == 0:
            return 0, 0

        candidates = [o for o in opportunities if _missing_fields_for_opportunity(o)][:max_items]
        if not candidates:
            return 0, 0

        # Stage 1: Deterministic detail-page fetch for candidates (bounded concurrency & time)
        start_ts = time.monotonic()
        if self.fetcher is not None and remaining_budget_seconds > 2.5:
            detail_budget = min(remaining_budget_seconds * 0.45, 8.0)
            await self._enrich_from_detail_pages(candidates, context, timeout_seconds=detail_budget)

        if context.is_cancelled:
            return 0, 0

        # Stage 2: Optional AI enrichment via ProviderManager (Groq primary -> Gemini fallback) or Groq browser_search
        groq_browser_enabled = bool(getattr(self.settings, "groq_browser_search_enabled", False))
        groq_enabled = bool(
            getattr(self.settings, "groq_enrichment_enabled", False) or groq_browser_enabled
        )
        ai_enrichment_enabled = bool(getattr(self.settings, "ai_enrichment_enabled", False))
        remaining_ai = remaining_budget_seconds - (time.monotonic() - start_ts)
        still_missing = [o for o in candidates if _missing_fields_for_opportunity(o)]
        if not still_missing or remaining_ai <= 1.5:
            return 0, 0

        if groq_browser_enabled and self.groq.is_configured() and self.groq.circuit_breaker.is_available():
            max_search_calls = max(0, int(getattr(self.settings, "groq_max_browser_search_calls_per_job", 2)))
            if max_search_calls > 0:
                try:
                    return await asyncio.wait_for(
                        self._enrich_with_groq(still_missing, context, max_search_calls=max_search_calls),
                        timeout=remaining_ai,
                    )
                except asyncio.TimeoutError:
                    logger.warning("Groq enrichment bounded by remaining job deadline (%.1fs).", remaining_ai)
                    return 0, 0

        if ai_enrichment_enabled or groq_enabled:
            if self.settings.adaptive_ai_enabled:
                # This summary-only ProviderManager branch has no fetched-page
                # receipt and has never applied its output. Do not spend tokens
                # producing unusable claims; fetched-page enrichment remains.
                from app.runtime.metrics import record
                record('optimization.unusable_dispatch_skipped')
                return 0, 0
            payload = [
                {
                    "title": o.title,
                    "official_source_url": o.official_source_url,
                    "missing_fields": _missing_fields_for_opportunity(o),
                }
                for o in still_missing
            ]
            pm_res = await self.provider_manager.enrich_metadata_sequentially(
                "\n".join(f"{o.title}: {o.description or o.evidence_summary}" for o in still_missing),
                payload,
                context,
                remaining_deadline_seconds=remaining_ai,
                job_requests_made=int(context.metadata.get('ai_requests_made',0)),
            )
            return 0, pm_res.requests_made

        return 0, 0

    def _apply_provider_claims(self, target, proposed, provider: str, documents: Dict[str, str]) -> int:
        """Single mutation boundary for claims from any provider.

        documents is populated by the caller from successful authorized fetches;
        provider-supplied citation lists are never access receipts.
        """
        if proposed.title.strip().casefold() != target.title.strip().casefold():
            return 0
        proposed_url = (proposed.official_source_url or "").strip().rstrip("/")
        if not proposed_url or proposed_url != (target.official_source_url or "").strip().rstrip("/"):
            return 0
        if isinstance(proposed, ExtractedOpportunity) and proposed.category != target.category:
            return 0
        applied = 0
        ev_map = dict(target.field_evidence or {})
        fields = _ENRICH_CHECK_FIELDS + ("event_date", "event_end_date", "eligibility", "team_size_restrictions", "organizer", "ppo_or_internship")
        for ext_field in fields:
            target_field = "ppo_internship_info" if ext_field == "ppo_or_internship" and isinstance(target, Opportunity) else ext_field
            if isinstance(proposed, GroqEnrichedOpportunity):
                claim = getattr(proposed, ext_field, None)
                if claim is None:
                    continue
                value, url, excerpt = claim.value, claim.source_url, claim.evidence_excerpt
            else:
                value = getattr(proposed, ext_field, "Unknown")
                citation = (proposed.field_evidence or {}).get(ext_field)
                if citation is None:
                    # A fetched-page response has one known document. It may
                    # omit per-field citations, but must quote that document.
                    if len(documents) != 1:
                        continue
                    url = next(iter(documents))
                    excerpt = proposed.evidence_snippet
                else:
                    if citation.status != FieldVerificationStatus.VERIFIED_VALUE.value or citation.value != value:
                        continue
                    url, excerpt = citation.source_url, citation.evidence_excerpt
            if not value or str(value).lower() in ("unknown", "null", "none", "n/a", "not disclosed", "not found"):
                continue
            text = documents.get(url or "", "")
            excerpt = (excerpt or "").strip()
            if (not text or not url or not self.source_registry.is_url_allowed_for_auto_fetch(url)
                    or not excerpt or len(excerpt) > 280 or excerpt.casefold() not in text.casefold()
                    or target.title.strip().casefold() not in excerpt.casefold()
                    or str(value).casefold() not in excerpt.casefold()):
                continue
            candidate = (_opportunity_to_extracted(target) if isinstance(target, Opportunity)
                         else ExtractedOpportunity.model_validate(target.model_dump()))
            setattr(candidate, ext_field, value)
            evidence = make_field_evidence(str(value), url, excerpt, f"{provider}_structured_enrichment",
                                           retrieved_at=utc_now_iso(), confidence=0.7)
            candidate.field_evidence = {ext_field: evidence}
            validated = self.validator.validate_opportunity(candidate, excerpt)
            if getattr(validated, ext_field, "Unknown") != value:
                continue
            existing = ev_map.get(target_field)
            if existing and existing.status in (FieldVerificationStatus.SOURCE_BLOCKED.value, FieldVerificationStatus.CONFLICTING_EVIDENCE.value):
                continue
            # Preserve deterministic/trusted values. A second fully supported
            # claim may record a conflict, but cannot replace the trusted value.
            current = getattr(target, target_field, "Unknown")
            if current not in ("Unknown", "", None):
                if existing and existing.status == FieldVerificationStatus.VERIFIED_VALUE.value and current != value:
                    merge_field_evidence(ev_map, target_field, evidence)
                continue
            merge_field_evidence(ev_map, target_field, evidence)
            if ev_map[target_field].status == FieldVerificationStatus.VERIFIED_VALUE.value:
                setattr(target, target_field, value)
                applied += 1
        target.field_evidence = ev_map
        return applied

    def apply_grounded_page_results(self, deterministic_items, proposed_items, source_text, accessed_source_url, *, provider="gemini") -> int:
        by_identity = {(item.title.strip().casefold(), item.official_source_url.strip().rstrip("/")): item
                       for item in deterministic_items}
        applied = 0
        for proposed in proposed_items:
            if not isinstance(proposed, (ExtractedOpportunity,GroqEnrichedOpportunity)):
                continue
            target = by_identity.get((proposed.title.strip().casefold(), (proposed.official_source_url or '').strip().rstrip("/")))
            if target is not None:
                applied += self._apply_provider_claims(target, proposed, provider, {accessed_source_url: source_text})
        return applied

    async def _enrich_from_detail_pages(
        self,
        candidates: List[Opportunity],
        context: RequestContext,
        timeout_seconds: float,
    ) -> None:
        sem = asyncio.Semaphore(3)
        per_page_timeout = max(2.0, min(6.0, timeout_seconds))

        async def _fetch_one(opp: Opportunity) -> None:
            if context.is_cancelled:
                return
            detail_url = _candidate_detail_url(opp)
            if not detail_url:
                return
            async with sem:
                if context.is_cancelled:
                    return
                try:
                    page = await self.fetcher.fetch(
                        detail_url,
                        access_method="PUBLIC_HTML",
                        timeout_seconds=per_page_timeout,
                    )
                except asyncio.CancelledError:
                    raise
                except Exception as err:
                    logger.debug("Detail page fetch failed for %s: %s", detail_url, err)
                    return

                if page.is_success and page.has_content:
                    ext = _opportunity_to_extracted(opp)
                    enrich_opportunity_from_page(ext, page)
                    _apply_extracted_to_opportunity(opp, ext)
                elif getattr(page, "status_code", 0) == 403 or "403" in (getattr(page, "error_code", "") or ""):
                    retrieved_at = utc_now_iso()
                    ev_map = dict(opp.field_evidence or {})
                    for fname in _missing_fields_for_opportunity(opp):
                        merge_field_evidence(
                            ev_map,
                            fname,
                            make_field_evidence(
                                None,
                                detail_url,
                                "Official page returned HTTP 403 Forbidden.",
                                "http_fetch",
                                status=FieldVerificationStatus.SOURCE_BLOCKED.value,
                                retrieved_at=retrieved_at,
                                confidence=0.0,
                            ),
                        )
                    opp.field_evidence = ev_map

        tasks = [asyncio.create_task(_fetch_one(o)) for o in candidates]
        try:
            await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), timeout=timeout_seconds)
        except asyncio.TimeoutError:
            for t in tasks:
                if not t.done():
                    t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _enrich_with_groq(
        self,
        candidates: List[Opportunity],
        context: RequestContext,
        max_search_calls: int,
    ) -> Tuple[int, int]:
        search_calls_made = 0
        extraction_calls_made = 0

        # Batch candidates into at most max_search_calls batches (e.g., up to 5 items across <= 2 calls)
        batch_size = max(1, (len(candidates) + max_search_calls - 1) // max_search_calls)
        batches = [candidates[i : i + batch_size] for i in range(0, len(candidates), batch_size)][:max_search_calls]

        opp_by_title = {o.title.strip().lower(): o for o in candidates}
        opp_by_url = {(o.official_source_url or "").strip().lower(): o for o in candidates if o.official_source_url}

        for batch in batches:
            if context.is_cancelled or not self.groq.circuit_breaker.is_available():
                break

            batch_payload = [
                {
                    "title": o.title,
                    "official_source_url": o.official_source_url,
                    "missing_fields": _missing_fields_for_opportunity(o),
                }
                for o in batch
            ]

            try:
                # Operation A: browser_search
                search_calls_made += 1
                discovery = await self.groq.browser_search(batch_payload)
                if not discovery.content or context.is_cancelled:
                    continue

                # Operation B: separate structured JSON extraction
                extraction_calls_made += 1
                structured = await self.groq.extract_structured_metadata(discovery.content, batch_payload)
                if not structured.items:
                    continue

                documents = {}
                # Browser-search output and its accessed_urls are untrusted.
                # Re-fetch only a bounded number of policy-allowed citations.
                if self.fetcher is not None and not discovery.search_snippets_only:
                    for citation_url in discovery.accessed_urls[:5]:
                        if not self.source_registry.is_url_allowed_for_auto_fetch(citation_url):
                            continue
                        page = await self.fetcher.fetch(citation_url, access_method="PUBLIC_HTML", timeout_seconds=3.0)
                        if page.is_success and page.has_content:
                            documents[citation_url] = page.text
                self._apply_groq_results(
                    structured.items,
                    discovery_text=discovery.content,
                    accessed_urls=discovery.accessed_urls,
                    search_snippets_only=discovery.search_snippets_only,
                    opp_by_title=opp_by_title,
                    opp_by_url=opp_by_url,
                    documents=documents,
                )
            except asyncio.CancelledError:
                raise
            except GroqProviderError as err:
                logger.warning("Groq enrichment skipped/degraded: %s", err)
                break
            except Exception as err:
                logger.warning("Unexpected Groq enrichment error: %s", err)
                break

        return search_calls_made, extraction_calls_made

    def _apply_groq_results(self, enriched_items, discovery_text, accessed_urls, search_snippets_only,
                            opp_by_title, opp_by_url, *, documents=None) -> None:
        if search_snippets_only:
            return
        # A provider's accessed_urls is never an application access receipt.
        if documents is None:
            documents = {}
        for item in enriched_items:
            target = opp_by_title.get(item.title.strip().lower())
            if target is not None:
                self._apply_provider_claims(target, item, "groq", documents)
