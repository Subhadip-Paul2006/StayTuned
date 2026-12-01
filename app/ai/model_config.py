"""Model configuration and constants for Google-hosted Gemma 4 (gemma-4-26b-a4b-it)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GemmaModelConfig:
    """Configuration settings for Google-hosted Gemma 4 model inference."""

    model_name: str = "gemma-4-26b-a4b-it"
    provider: str = "google"
    thinking_level: str = "high"
    temperature: float = 0.1  # Low temperature for factual extraction
    max_output_tokens: int = 4096
    max_input_chars: int = 12000  # Token budgeting: ~3,000 tokens per request to remain within 16,000 TPM limit
    response_mime_type: str = "application/json"


DEFAULT_GEMMA_CONFIG = GemmaModelConfig()
