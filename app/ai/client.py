"""High-level AI client coordinating Gemma 4 model inference, validation, and concurrency."""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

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
    ) -> None:
        self.settings = settings or get_settings()
        self.provider = provider or GoogleGemmaProvider(self.settings)
        self.validator = validator or EvidenceValidator()
        self._semaphore = asyncio.Semaphore(self.settings.ai_max_concurrent_requests)

    async def extract_and_validate(
        self, source_text: str, source_url: str = ""
    ) -> ExtractionResult:
        """Execute concurrency-bounded, retried extraction and ground results via EvidenceValidator."""
        if not self.settings.ai_enabled:
            logger.info("AI extraction is disabled via AI_ENABLED=false.")
            return ExtractionResult(opportunities=[], reasoning_summary="AI extraction disabled.")

        if not self.settings.gemini_api_key:
            logger.warning("GEMINI_API_KEY is not set. Skipping live AI inference.")
            return ExtractionResult(
                opportunities=[], reasoning_summary="GEMINI_API_KEY not configured."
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
                        raw_result.opportunities, source_text=source_text
                    )
                    return ExtractionResult(
                        opportunities=grounded_opps,
                        reasoning_summary=raw_result.reasoning_summary,
                    )

                except asyncio.TimeoutError as err:
                    logger.warning("AI request timed out on attempt %d/%d.", attempts, max_attempts)
                    last_error = err
                except (GemmaProviderError, Exception) as err:
                    err_str = str(err).lower()
                    if "429" in err_str or "quota" in err_str:
                        logger.error("AI_QUOTA_EXCEEDED: Gemma 4 quota limit reached.")
                        return ExtractionResult(
                            opportunities=[], reasoning_summary="AI quota limit reached."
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
