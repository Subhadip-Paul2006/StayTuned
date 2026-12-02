"""Unified AIProvider interface, error classification, health, and usage models (OS-020)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Protocol


class ProviderErrorCategory(str, Enum):
    """Normalized error classifications across AI providers."""

    AUTH_401 = "AUTH_401"
    PERMISSION_403 = "PERMISSION_403"
    RATE_LIMIT_429 = "RATE_LIMIT_429"
    SERVER_5XX = "SERVER_5XX"
    TIMEOUT = "TIMEOUT"
    CANCELLED = "CANCELLED"
    INVALID_REQUEST = "INVALID_REQUEST"
    UNKNOWN = "UNKNOWN"


class ProviderError(RuntimeError):
    """Structured provider failure preserving classification and Retry-After metadata."""

    def __init__(
        self,
        message: str,
        *,
        provider: str = "unknown",
        category: ProviderErrorCategory = ProviderErrorCategory.UNKNOWN,
        status_code: int = 0,
        retry_after_seconds: Optional[float] = None,
        is_confirmed_invalid_key: bool = False,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.category = category
        self.status_code = status_code
        self.retry_after_seconds = retry_after_seconds
        self.is_confirmed_invalid_key = is_confirmed_invalid_key


@dataclass
class ProviderUsage:
    """Token usage reported by a provider (never fabricated when unavailable)."""

    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    usage_available: bool = False


@dataclass
class ProviderHealth:
    """Volatile in-memory health snapshot for a single AI provider."""

    provider_name: str
    state: str = "closed"  # closed | open | half_open
    available: bool = True
    active_credential_slot: str = "primary"
    remaining_cooldown_seconds: float = 0.0
    consecutive_failures: int = 0
    last_error_category: Optional[str] = None


@dataclass
class ProviderEnrichmentResponse:
    """Normalized response from a single AIProvider enrichment call."""

    provider: str
    items: List[Any] = field(default_factory=list)
    usage: ProviderUsage = field(default_factory=ProviderUsage)
    raw_summary: str = ""


class AIProvider(Protocol):
    """Common interface implemented by GroqProvider and GeminiProvider."""

    name: str

    def is_configured(self) -> bool:
        """Return True if the provider is enabled and has an active credential."""
        ...

    async def enrich_metadata(
        self,
        source_text: str,
        candidates_payload: List[Dict[str, Any]],
        timeout_seconds: Optional[float] = None,
    ) -> ProviderEnrichmentResponse:
        """Run bounded structured metadata enrichment on untrusted webpage text."""
        ...

    def get_health(self) -> ProviderHealth:
        """Return current provider health and active credential slot."""
        ...

    async def close(self) -> None:
        """Release underlying HTTP/SDK resources."""
        ...
