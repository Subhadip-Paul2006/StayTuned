"""Intelligent sequential AI ProviderManager with deterministic-first failover and global budget (OS-020)."""

from __future__ import annotations

from app.runtime.metrics import record, stage
import asyncio
from dataclasses import dataclass, field
import logging
from typing import Any, Dict, List, Optional

from app.ai.budget import GlobalAIBudget, get_global_ai_budget
from app.ai.providers.base import (
    AIProvider,
    ProviderEnrichmentResponse,
    ProviderError,
    ProviderErrorCategory,
    ProviderHealth,
    ProviderUsage,
)
from app.ai.providers.google_gemma import GoogleGemmaProvider
from app.ai.providers.groq import GroqProvider
from app.config.settings import Settings, get_settings
from app.runtime.request_context import RequestContext

logger = logging.getLogger("opportunity_scout.ai.manager")


@dataclass
class ProviderManagerResult:
    """Result from sequential provider enrichment including routing & usage diagnostics."""

    items: List[Any] = field(default_factory=list)
    provider_used: Optional[str] = None
    selection_reason: str = "deterministic_sufficient"
    failover_occurred: bool = False
    requests_made: int = 0
    usage: ProviderUsage = field(default_factory=ProviderUsage)
    error_summary: Optional[str] = None


class ProviderManager:
    """Routes optional AI metadata enrichment sequentially across Groq (primary) -> Gemini (fallback)."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        groq_provider: Optional[GroqProvider] = None,
        gemini_provider: Optional[GoogleGemmaProvider] = None,
        budget: Optional[GlobalAIBudget] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.groq: AIProvider = groq_provider or GroqProvider(self.settings)
        self.gemini: AIProvider = gemini_provider or GoogleGemmaProvider(self.settings)
        self.budget = budget or get_global_ai_budget()

    def get_health_report(self) -> Dict[str, ProviderHealth]:
        """Return independent health snapshots for Groq and Gemini."""
        return {
            "groq": self.groq.get_health(),
            "gemini": self.gemini.get_health(),
        }

    async def close(self) -> None:
        for prov in (self.groq, self.gemini):
            if hasattr(prov, "close"):
                try:
                    await prov.close()
                except Exception as err:
                    logger.debug("Error closing provider %s: %s", getattr(prov, "name", "?"), err)

    def _ordered_providers(self) -> List[AIProvider]:
        primary = (getattr(self.settings, "ai_primary_provider", "groq") or "groq").strip().lower()
        fallback = (getattr(self.settings, "ai_fallback_provider", "gemini") or "gemini").strip().lower()
        mapping = {"groq": self.groq, "gemini": self.gemini}
        order: List[AIProvider] = []
        if primary in mapping:
            order.append(mapping[primary])
        if fallback in mapping and mapping[fallback] not in order:
            order.append(mapping[fallback])
        return order

    async def enrich_metadata_sequentially(
        self,
        source_text: str,
        candidates_payload: List[Dict[str, Any]],
        context: RequestContext,
        *,
        job_requests_made: int = 0,
        remaining_deadline_seconds: float = 15.0,
    ) -> ProviderManagerResult:
        """Attempt sequential enrichment: Primary (Groq) -> Fallback (Gemini) -> Deterministic.

        Never calls both providers simultaneously for the same request.
        """
        if context.is_cancelled:
            return ProviderManagerResult(selection_reason="cancelled")

        if not getattr(self.settings, "ai_enrichment_enabled", False):
            return ProviderManagerResult(selection_reason="ai_enrichment_disabled")

        if remaining_deadline_seconds <= 1.0:
            return ProviderManagerResult(selection_reason="insufficient_job_deadline")

        max_per_job = max(0, int(getattr(self.settings, "ai_max_requests_per_job", 1)))
        max_per_process = max(0, int(getattr(self.settings, "ai_max_requests_per_process", 6)))
        max_concurrent = max(1, int(getattr(self.settings, "ai_max_concurrent_requests", 1)))
        failover_mode = (getattr(self.settings, "ai_provider_failover_mode", "sequential") or "sequential").strip().lower()
        task_id = getattr(context, "job_id", None) or f"enrich-{id(candidates_payload) & 0xFFFF:04x}"
        call_start = asyncio.get_running_loop().time()

        providers = self._ordered_providers()
        requests_this_call = 0
        last_error: Optional[str] = None
        failover_occurred = False
        skipped_reason: Optional[str] = None

        sem = self.budget.get_semaphore(max_concurrent)

        for idx, provider in enumerate(providers):
            elapsed = asyncio.get_running_loop().time() - call_start
            effective_remaining = max(0.0, remaining_deadline_seconds - elapsed)
            slot_num = getattr(getattr(provider, "credential_manager", None), "active_slot_number", None)
            selection_reason_tag = "primary" if idx == 0 else "sequential_failover"

            if context.is_cancelled:
                self.budget.record_cancelled(provider.name)
                return ProviderManagerResult(
                    selection_reason="cancelled",
                    requests_made=requests_this_call,
                    failover_occurred=failover_occurred,
                )

            health = provider.get_health()
            if not provider.is_configured():
                last_error = f"{provider.name}: not configured"
                continue
            if not health.available:
                record(f"provider.{provider.name}.circuit_open")
                last_error = f"{provider.name}: circuit breaker {health.state}"
                if idx == 0 and failover_mode == "sequential":
                    failover_occurred = True
                continue

            if provider.name == "gemini" and effective_remaining < 10.0:
                logger.info(
                    "AI_SKIPPED_INSUFFICIENT_DEADLINE: task=%s provider=gemini slot=%s remaining=%.2fs (<10.0s min) fallback_attempted=%s",
                    task_id,
                    slot_num,
                    effective_remaining,
                    failover_occurred,
                )
                self.budget.record_skipped("gemini")
                last_error = "AI_SKIPPED_INSUFFICIENT_DEADLINE"
                skipped_reason = "AI_SKIPPED_INSUFFICIENT_DEADLINE"
                continue

            if provider.name == "groq":
                prov_timeout = float(getattr(self.settings, "groq_request_timeout_seconds", 5))
            elif provider.name == "gemini":
                prov_timeout = float(
                    getattr(self.settings, "gemini_request_timeout_seconds", 0)
                    or getattr(self.settings, "ai_request_timeout_seconds", 12)
                )
            else:
                prov_timeout = float(getattr(self.settings, "ai_request_timeout_seconds", 12))
            req_timeout = min(prov_timeout, effective_remaining)
            if req_timeout <= 0.5:
                self.budget.record_skipped(provider.name)
                last_error = "AI_SKIPPED_INSUFFICIENT_DEADLINE"
                skipped_reason = "AI_SKIPPED_INSUFFICIENT_DEADLINE"
                continue

            if (job_requests_made + requests_this_call) >= max_per_job:
                self.budget.record_skipped(provider.name)
                return ProviderManagerResult(
                    selection_reason="per_job_budget_reached",
                    requests_made=requests_this_call,
                    failover_occurred=failover_occurred,
                    error_summary=last_error,
                )

            logger.info(
                "AI_ROUTING_START: task=%s provider=%s slot=%s reason=%s timeout=%.1fs fallback_attempted=%s",
                task_id,
                provider.name,
                slot_num,
                selection_reason_tag,
                req_timeout,
                failover_occurred,
            )
            try:
                # The remaining job budget includes time spent waiting for admission.
                async with asyncio.timeout(effective_remaining):
                    queued_at = asyncio.get_running_loop().time()
                    async with sem:
                        record("stage.provider_queue.seconds", asyncio.get_running_loop().time()-queued_at)
                        if context.is_cancelled:
                            self.budget.record_cancelled(provider.name)
                            return ProviderManagerResult(
                                selection_reason="cancelled",
                                requests_made=requests_this_call,
                            )
                        after_queue = max(0.0, remaining_deadline_seconds - (asyncio.get_running_loop().time() - call_start))
                        req_timeout = min(prov_timeout, after_queue)
                        if req_timeout <= 0.5 or (provider.name == "gemini" and req_timeout < 10.0):
                            self.budget.record_skipped(provider.name)
                            return ProviderManagerResult(
                                selection_reason="AI_SKIPPED_INSUFFICIENT_DEADLINE",
                                requests_made=requests_this_call,
                                failover_occurred=failover_occurred,
                            )
                        if not self.budget.try_acquire(max_per_process, provider_name=provider.name):
                            return ProviderManagerResult(
                                selection_reason="global_budget_reached",
                                requests_made=requests_this_call,
                                failover_occurred=failover_occurred,
                                error_summary=last_error,
                            )

                        requests_this_call += 1
                        if idx > 0:
                            record(f"provider.{provider.name}.failover")
                        resp: ProviderEnrichmentResponse = await asyncio.wait_for(
                            provider.enrich_metadata(
                                source_text,
                                candidates_payload,
                                timeout_seconds=req_timeout,
                            ),
                            timeout=req_timeout,
                        )
                self.budget.record_success(provider.name, resp.usage)
                reason = "failover_success" if failover_occurred else "primary_success"
                logger.info(
                    "AI_ROUTING_END: task=%s provider=%s slot=%s status=success reason=%s fallback_attempted=%s",
                    task_id,
                    provider.name,
                    slot_num,
                    reason,
                    failover_occurred,
                )
                return ProviderManagerResult(
                    items=resp.items,
                    provider_used=provider.name,
                    selection_reason=reason,
                    failover_occurred=failover_occurred,
                    requests_made=requests_this_call,
                    usage=resp.usage,
                )
            except asyncio.CancelledError:
                self.budget.record_cancelled(provider.name)
                logger.info(
                    "AI_ROUTING_END: task=%s provider=%s slot=%s status=cancelled fallback_attempted=%s",
                    task_id,
                    provider.name,
                    slot_num,
                    failover_occurred,
                )
                raise
            except asyncio.TimeoutError:
                self.budget.record_failure(provider.name)
                last_error = f"{provider.name}: timeout after {req_timeout:.1f}s"
                logger.warning(
                    "AI_ROUTING_FAIL: task=%s provider=%s slot=%s category=timeout fallback_attempted=%s",
                    task_id,
                    provider.name,
                    slot_num,
                    failover_occurred,
                )
                if idx == 0 and failover_mode == "sequential":
                    failover_occurred = True
                    continue
                break
            except ProviderError as err:
                self.budget.record_failure(provider.name)
                last_error = f"{provider.name}: {err.category.value}"
                logger.warning(
                    "AI_ROUTING_FAIL: task=%s provider=%s slot=%s category=%s fallback_attempted=%s",
                    task_id,
                    provider.name,
                    slot_num,
                    err.category.value,
                    failover_occurred,
                )
                if idx == 0 and failover_mode == "sequential" and err.category in (
                    ProviderErrorCategory.SERVER_5XX,
                    ProviderErrorCategory.TIMEOUT,
                    ProviderErrorCategory.RATE_LIMIT_429,
                    ProviderErrorCategory.AUTH_401,
                    ProviderErrorCategory.UNKNOWN,
                ):
                    failover_occurred = True
                    continue
                break
            except Exception as err:
                self.budget.record_failure(provider.name)
                last_error = f"{provider.name}: {type(err).__name__}"
                logger.warning(
                    "AI_ROUTING_FAIL: task=%s provider=%s slot=%s category=%s fallback_attempted=%s",
                    task_id,
                    provider.name,
                    slot_num,
                    type(err).__name__,
                    failover_occurred,
                )
                if idx == 0 and failover_mode == "sequential":
                    failover_occurred = True
                    continue
                break

        return ProviderManagerResult(
            items=[],
            provider_used=None,
            selection_reason=skipped_reason or "all_providers_unavailable_deterministic_fallback",
            failover_occurred=failover_occurred,
            requests_made=requests_this_call,
            error_summary=last_error,
        )
