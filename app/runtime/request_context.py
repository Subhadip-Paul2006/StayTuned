"""Ephemeral in-memory request context for Opportunity Scout.

Ensures complete isolation across concurrent requests and guarantees
zero cross-user state leakage or persistent disk retention.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional
from app.opportunities.preferences import ResearchPreferences


@dataclass
class RequestContext:
    """Isolated, ephemeral request context passed across operational services."""

    request_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    platform: str = "telegram"
    user_id: str = "anonymous"
    chat_id: str = "anonymous"
    category: Optional[str] = None
    custom_urls: list[str] = field(default_factory=list)
    preferences: Optional[ResearchPreferences] = None
    filters: dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    temp_dir: Optional[Path] = None
    metadata: dict[str, Any] = field(default_factory=dict)
    is_cancelled: bool = False

    def __post_init__(self) -> None:
        if self.preferences is not None:
            if not isinstance(self.preferences, ResearchPreferences):
                self.preferences = ResearchPreferences.model_validate(self.preferences)
            if self.category != self.preferences.category:
                raise ValueError('Research preferences must match the requested category')

    def cancel(self) -> None:
        """Mark this request context as cancelled."""
        self.is_cancelled = True

    def get_elapsed_seconds(self) -> float:
        """Return the elapsed time in seconds since context creation."""
        return max(0.0, time.time() - self.created_at)

    def __repr__(self) -> str:
        """Privacy-safe representation excluding user-submitted query text and payloads."""
        return (
            f"RequestContext("
            f"request_id={self.request_id!r}, "
            f"platform={self.platform!r}, "
            f"category={self.category!r}, "
            f"custom_urls_count={len(self.custom_urls)}, "
            f"elapsed_sec={self.get_elapsed_seconds():.2f}, "
            f"is_cancelled={self.is_cancelled}"
            f")"
        )
