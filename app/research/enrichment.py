"""Bounded post-deduplication metadata enrichment (deterministic detail pages + optional Groq) (OS-017)."""

from __future__ import annotations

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
        self.provider_manager = provider_manager or ProviderManager(
            self.settings,
            groq_provider=self.groq,
        )

    async def close(self) -> None:
        if hasattr(self.provider_manager, "close"):
            await self.provider_manager.close()
        elif hasattr(self.groq, "close"):
            await self.groq.close()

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
            )
            return 0, pm_res.requests_made

        return 0, 0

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

                self._apply_groq_results(
                    structured.items,
                    discovery_text=discovery.content,
                    accessed_urls=discovery.accessed_urls,
                    search_snippets_only=discovery.search_snippets_only,
                    opp_by_title=opp_by_title,
                    opp_by_url=opp_by_url,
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

    def _apply_groq_results(
        self,
        enriched_items: List[GroqEnrichedOpportunity],
        discovery_text: str,
        accessed_urls: List[str],
        search_snippets_only: bool,
        opp_by_title: Dict[str, Opportunity],
        opp_by_url: Dict[str, Opportunity],
    ) -> None:
        retrieved_at = utc_now_iso()
        accessed_set = {u.strip().lower().rstrip("/") for u in accessed_urls if u}

        for item in enriched_items:
            opp = opp_by_url.get((item.official_source_url or "").strip().lower()) or opp_by_title.get(
                item.title.strip().lower()
            )
            if opp is None:
                continue

            # Never treat search-result snippets alone as primary-source verification
            if search_snippets_only and not accessed_set:
                continue

            ev_map = dict(opp.field_evidence or {})
            field_pairs: List[Tuple[str, Optional[GroqEnrichedField]]] = [
                ("location", item.location),
                ("participation_mode", item.participation_mode),
                ("prize_pool", item.prize_pool),
                ("participation_fee", item.participation_fee),
                ("registration_deadline", item.registration_deadline),
                ("event_date", item.event_date),
                ("event_end_date", item.event_end_date),
                ("eligibility", item.eligibility),
                ("team_size_restrictions", item.team_size_restrictions),
                ("organizer", item.organizer),
                ("ppo_internship_info", item.ppo_or_internship),
            ]

            candidate_ext = _opportunity_to_extracted(opp)
            applied_any = False

            for opp_field, g_field in field_pairs:
                if g_field is None or not g_field.value:
                    continue
                val_clean = g_field.value.strip()
                if val_clean.lower() in ("unknown", "null", "none", "n/a", "not disclosed", "not found"):
                    continue

                # Do not overwrite an already VERIFIED_VALUE unless conflict detection applies
                existing_ev = ev_map.get(opp_field)
                if existing_ev and existing_ev.status == FieldVerificationStatus.VERIFIED_VALUE.value:
                    # Check for conflict if different value from another official source
                    src_u = g_field.source_url or opp.official_source_url
                    incoming_ev = make_field_evidence(
                        val_clean,
                        src_u,
                        g_field.evidence_excerpt or "",
                        "groq_structured_extraction",
                        retrieved_at=retrieved_at,
                        confidence=0.85 if not g_field.is_secondary_source else 0.7,
                    )
                    merge_field_evidence(ev_map, opp_field, incoming_ev)
                    if ev_map[opp_field].status == FieldVerificationStatus.CONFLICTING_EVIDENCE.value:
                        setattr(opp, opp_field, ev_map[opp_field].value or getattr(opp, opp_field))
                    continue

                # If field was SOURCE_BLOCKED, do not claim Groq accessed the blocked URL unless proven
                src_u = (g_field.source_url or "").strip()
                if existing_ev and existing_ev.status == FieldVerificationStatus.SOURCE_BLOCKED.value:
                    if src_u.lower().rstrip("/") == (existing_ev.source_url or "").strip().lower().rstrip("/"):
                        if src_u.lower().rstrip("/") not in accessed_set:
                            continue

                ext_attr = "ppo_or_internship" if opp_field == "ppo_internship_info" else opp_field
                setattr(candidate_ext, ext_attr, val_clean)
                applied_any = True

                merge_field_evidence(
                    ev_map,
                    opp_field,
                    make_field_evidence(
                        val_clean,
                        src_u or opp.official_source_url,
                        g_field.evidence_excerpt or discovery_text[:200],
                        "groq_structured_extraction",
                        status=FieldVerificationStatus.VERIFIED_VALUE.value,
                        retrieved_at=retrieved_at,
                        confidence=0.85 if not g_field.is_secondary_source else 0.7,
                    ),
                )

            if applied_any:
                # Validate against discovery_text with EvidenceValidator to strip hallucinations
                validated = self.validator.validate_opportunity(candidate_ext, discovery_text)
                for opp_field, _ in field_pairs:
                    ext_attr = "ppo_or_internship" if opp_field == "ppo_internship_info" else opp_field
                    v_val = getattr(validated, ext_attr, "Unknown")
                    if v_val not in ("Unknown", "", None):
                        setattr(opp, opp_field, v_val)
                    elif opp_field in ev_map and ev_map[opp_field].extraction_method == "groq_structured_extraction":
                        # Validator rejected it as ungrounded
                        ev_map.pop(opp_field, None)
                opp.field_evidence = ev_map
