"""Google GenAI SDK provider calling hosted Gemma 4 (gemma-4-26b-a4b-it)."""

from __future__ import annotations

import json
import logging
from typing import Any, Optional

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
        config: GemmaModelConfig = DEFAULT_GEMMA_CONFIG,
        client: Any = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.config = config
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
        """Call Gemma 4 to extract structured opportunities from webpage text."""
        client = self._get_client()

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

        try:
            # Call Google GenAI SDK
            response = client.models.generate_content(
                model=self.config.model_name,
                contents=prompt,
                config={
                    "temperature": self.config.temperature,
                    "max_output_tokens": self.config.max_output_tokens,
                    "response_mime_type": self.config.response_mime_type,
                },
            )

            response_text = getattr(response, "text", "") or ""
            parsed_json = json.loads(response_text)
            return ExtractionResult.model_validate(parsed_json)

        except json.JSONDecodeError as err:
            logger.error("Failed to parse Gemma 4 JSON response: %s", err)
            return ExtractionResult(opportunities=[], reasoning_summary="Parse failure: invalid JSON from model.")
        except Exception as err:
            logger.error("Gemma 4 generation failed: %s", err)
            raise GemmaProviderError(f"Model generation error: {err}") from err
