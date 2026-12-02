"""Google GenAI SDK provider calling hosted Gemma 4 (gemma-4-26b-a4b-it)."""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from typing import Any, Optional

from app.ai.circuit_breaker import get_circuit_breaker
from app.ai.model_config import DEFAULT_GEMMA_CONFIG, GemmaModelConfig
from app.ai.schemas.opportunity_output import ExtractionResult
from app.config.settings import Settings, get_settings

logger = logging.getLogger("opportunity_scout.ai.providers.gemma")


class GemmaProviderError(RuntimeError):
    """Base error for Gemma provider issues."""


class GeminiApiKeyMissingError(GemmaProviderError):
    """Raised when GEMINI_API_KEY is not set."""


class GoogleGemmaProvider:
    """Client for Google-hosted Gemma 4 model inference via Google GenAI SDK."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        config: Optional[GemmaModelConfig] = None,
        client: Any = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.config = config or DEFAULT_GEMMA_CONFIG
        self._client = client  # Can be injected for testing

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client

        api_key = self.settings.gemini_api_key
        if not api_key:
            raise GeminiApiKeyMissingError(
                "GEMINI_API_KEY is not configured in environment settings."
            )

        try:
            from google import genai
            self._client = genai.Client(api_key=api_key)
            return self._client
        except ImportError:
            raise GemmaProviderError(
                "The 'google-genai' package is not installed. Run 'pip install google-genai'."
            )

    async def extract_opportunities(self, source_text: str, source_url: str = "") -> ExtractionResult:
        """Call Gemma 4 asynchronously to extract structured opportunities from webpage text."""
        circuit_breaker = get_circuit_breaker()
        if circuit_breaker.is_open():
            cooldown_left = circuit_breaker.remaining_cooldown()
            logger.warning("Fast-failing Gemma 4 request: circuit breaker open (%.1fs remaining).", cooldown_left)
            raise GemmaProviderError(f"AI quota limit reached (circuit breaker open, cooldown {int(cooldown_left)}s).")

        # Input budgeting: truncate source text to avoid exhausting the 16,000 TPM limit
        max_chars = getattr(self.settings, "ai_max_input_chars", None) or self.config.max_input_chars or 12000
        if len(source_text) > max_chars:
            logger.info("Source text pruned from %d to %d chars to preserve token budget.", len(source_text), max_chars)
            source_text = source_text[:max_chars] + "\n[... Content truncated to preserve token budget ...]"

        client = self._get_client()
        model_name = self.settings.ai_model or self.config.model_name

        prompt = (
            f"You are Opportunity Scout's AI analysis engine.\n"
            f"Extract all hackathons and startup opportunities from the following source text.\n"
            f"Source URL: {source_url}\n\n"
            f"--- SOURCE TEXT ---\n"
            f"{source_text}\n"
            f"--- END SOURCE TEXT ---\n\n"
            f"Output strictly valid JSON matching this schema:\n"
            f'{{"opportunities": [{{"title": "...", "category": "hackathons", "participation_mode": "...", "participation_fee": "...", "ppo_or_internship": "...", "eligibility": "...", "location": "...", "prize_pool": "...", "registration_deadline": "...", "official_source_url": "...", "evidence_snippet": "..."}}], "reasoning_summary": "..."}}'
        )

        gen_config = {
            "temperature": self.config.temperature,
            "max_output_tokens": self.config.max_output_tokens,
            "response_mime_type": self.config.response_mime_type,
        }

        attempts = 0
        # Bounded retry for 503: at most 1 retry to avoid cascading delays/token waste
        max_503_retries = min(1, max(0, self.settings.ai_max_retries))

        while True:
            try:
                # Asynchronous non-blocking invocation: use client.aio on non-Windows (avoids Windows aiodns ProactorEventLoop bug), otherwise thread offload
                if sys.platform != "win32" and hasattr(client, "aio") and hasattr(client.aio, "models") and hasattr(client.aio.models, "generate_content"):
                    response = await client.aio.models.generate_content(
                        model=model_name,
                        contents=prompt,
                        config=gen_config,
                    )
                else:
                    # Threaded offload for synchronous mock/legacy clients
                    response = await asyncio.to_thread(
                        client.models.generate_content,
                        model=model_name,
                        contents=prompt,
                        config=gen_config,
                    )

                response_text = getattr(response, "text", "") or ""
                clean_text = response_text.strip()
                # Strip markdown code fences if wrapped by the model
                if clean_text.startswith("```"):
                    lines = clean_text.splitlines()
                    if lines and lines[0].startswith("```"):
                        lines = lines[1:]
                    if lines and lines[-1].startswith("```"):
                        lines = lines[:-1]
                    clean_text = "\n".join(lines).strip()

                parsed_json = json.loads(clean_text)
                result = ExtractionResult.model_validate(parsed_json)
                circuit_breaker.record_success()
                return result

            except json.JSONDecodeError as err:
                logger.error("Failed to parse Gemma 4 JSON response: %s", err)
                return ExtractionResult(opportunities=[], reasoning_summary="Parse failure: invalid JSON from model.")
            except Exception as err:
                err_str = str(err).lower()
                # 1. 503 Service Unavailable / Model Overloaded: Single bounded retry, then fail fast
                if ("503" in err_str or "unavailable" in err_str or "overloaded" in err_str):
                    if attempts < max_503_retries:
                        attempts += 1
                        delay = 1.0
                        logger.warning(
                            "Gemma 4 service unavailable (503/overloaded). Retrying once in %.2fs (attempt %d/%d)...",
                            delay,
                            attempts,
                            max_503_retries,
                        )
                        await asyncio.sleep(delay)
                        continue
                    raise GemmaProviderError(f"AI service unavailable (503): {err}") from err

                # 2. 429 Resource Exhausted / Quota: Immediate circuit breaker trip
                if "429" in err_str or "quota" in err_str or "resource_exhausted" in err_str:
                    logger.error("Gemma 4 quota exceeded (429 / resource_exhausted): %s", err)
                    cooldown = getattr(self.settings, "ai_circuit_breaker_cooldown_seconds", 60.0)
                    circuit_breaker.trip(cooldown_seconds=cooldown, reason="Quota limit reached (429 RESOURCE_EXHAUSTED)")
                    raise GemmaProviderError("AI quota limit reached (429).") from err

                logger.error("Gemma 4 generation failed: %s", err)
                raise GemmaProviderError(f"Model generation error: {err}") from err
