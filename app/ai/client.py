"""High-level AI client coordinating Gemma 4 model inference, validation, and concurrency."""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

from app.ai.circuit_breaker import AICircuitBreaker, get_circuit_breaker
from app.ai.providers.google_gemma import GeminiApiKeyMissingError, GemmaProviderError, GoogleGemmaProvider
from app.ai.schemas.opportunity_output import ExtractionResult
from app.ai.validators.evidence_validator import EvidenceValidator
from app.config.settings import Settings, get_settings

logger = logging.getLogger("opportunity_scout.ai.client")


class AIClient:
    """Orchestrates Gemma 4 inference with concurrency, retries, and evidence validation."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        provider: Optional[GoogleGemmaProvider] = None,
        validator: Optional[EvidenceValidator] = None,
        circuit_breaker: Optional[AICircuitBreaker] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.provider = provider or GoogleGemmaProvider(self.settings)
        self.validator = validator or EvidenceValidator()
        self.circuit_breaker = circuit_breaker or get_circuit_breaker()
        self._semaphore = asyncio.Semaphore(self.settings.ai_max_concurrent_requests)

    async def close(self) -> None:
        """Close underlying AI provider HTTP resources after owned tasks have terminated."""
        if hasattr(self.provider, "close"):
            await self.provider.close()

    async def extract_and_validate(
        self, source_text: str, source_url: str = ""
    ) -> ExtractionResult:
        """Execute concurrency-bounded, retried extraction and ground results via EvidenceValidator."""
        if not self.settings.ai_enabled:
            logger.info("AI extraction is disabled via AI_ENABLED=false.")
            return ExtractionResult(opportunities=[], reasoning_summary="AI extraction disabled.")

        if not (
            self.settings.gemini_api_key
            or self.settings.gemini_api_key_fallback
            or getattr(self.settings, "gemini_api_keys", None)
        ):
            logger.warning("GEMINI_API_KEY is not set. Skipping live AI inference.")
            return ExtractionResult(
                opportunities=[], reasoning_summary="GEMINI_API_KEY not configured."
            )

        if not self.circuit_breaker.is_available():
            cooldown_left = int(self.circuit_breaker.remaining_cooldown())
            logger.warning("AI extraction suppressed by circuit breaker (%ds cooldown remaining).", cooldown_left)
            return ExtractionResult(
                opportunities=[],
                reasoning_summary=f"AI quota limit reached (circuit breaker active, cooldown {cooldown_left}s).",
            )

        async with self._semaphore:
            attempts = 0
            max_attempts = max(1, self.settings.ai_max_retries + 1)
            last_error: Optional[Exception] = None

            while attempts < max_attempts:
                attempts += 1
                try:
                    raw_result = await asyncio.wait_for(
                        self.provider.extract_opportunities(source_text, source_url=source_url),
                        timeout=float(self.settings.ai_request_timeout_seconds),
                    )

                    # Validate and ground extracted opportunities
                    grounded_opps = self.validator.validate_all(
                        raw_result.opportunities, source_text=source_text, accessed_source_url=source_url
                    )
                    self.circuit_breaker.record_success()
                    return ExtractionResult(
                        opportunities=grounded_opps,
                        reasoning_summary=raw_result.reasoning_summary,
                    )

                except asyncio.CancelledError:
                    logger.info("AI extraction cancelled on attempt %d/%d; not retrying.", attempts, max_attempts)
                    raise
                except asyncio.TimeoutError as err:
                    logger.warning("AI request timed out on attempt %d/%d.", attempts, max_attempts)
                    last_error = err
                    threshold = getattr(self.settings, "ai_circuit_breaker_503_threshold", 2)
                    cooldown = getattr(self.settings, "ai_circuit_breaker_cooldown_seconds", 60.0)
                    if self.circuit_breaker.record_transient_failure(
                        threshold=threshold,
                        cooldown_seconds=cooldown,
                        reason="Repeated AI request timeouts",
                    ):
                        return ExtractionResult(
                            opportunities=[],
                            reasoning_summary="AI request timed out (circuit breaker tripped).",
                        )
                except (GemmaProviderError, Exception) as err:
                    err_str = str(err).lower()
                    if any(q in err_str for q in ("429", "quota", "resource_exhausted", "rate limit")):
                        cooldown = getattr(self.settings, "ai_circuit_breaker_cooldown_seconds", 60.0)
                        self.circuit_breaker.trip(cooldown_seconds=cooldown, reason=str(err))
                        logger.error("AI_QUOTA_EXCEEDED: Gemma 4 quota limit reached: %s", err)
                        return ExtractionResult(
                            opportunities=[], reasoning_summary="AI quota limit reached (429)."
                        )
                    if any(q in err_str for q in ("503", "unavailable", "overloaded")):
                        threshold = getattr(self.settings, "ai_circuit_breaker_503_threshold", 2)
                        cooldown = getattr(self.settings, "ai_circuit_breaker_cooldown_seconds", 60.0)
                        self.circuit_breaker.record_transient_failure(
                            threshold=threshold,
                            cooldown_seconds=cooldown,
                            reason=str(err),
                        )
                        logger.warning("AI_UNAVAILABLE_503: Fast-failing without outer retry: %s", err)
                        return ExtractionResult(
                            opportunities=[],
                            reasoning_summary="AI service unavailable (503).",
                        )
                    if any(q in err_str for q in ("403", "forbidden", "not allowed by policy")):
                        logger.error("AI_AUTH_FORBIDDEN: Gemma 4 API access not allowed by policy: %s", err)
                        return ExtractionResult(
                            opportunities=[], reasoning_summary="AI API access forbidden by policy."
                        )

                    logger.warning("AI request error on attempt %d/%d: %s", attempts, max_attempts, err)
                    last_error = err

                if attempts < max_attempts:
                    await asyncio.sleep(0.5 * attempts)

            logger.error("AI extraction failed after %d attempts: %s", max_attempts, last_error)
            return ExtractionResult(
                opportunities=[],
                reasoning_summary=f"Extraction failed: {type(last_error).__name__}",
            )
