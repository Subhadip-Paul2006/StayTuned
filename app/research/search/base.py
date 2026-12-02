"""SearchProvider abstraction for bounded web discovery (OS-018)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol


@dataclass
class SearchResult:
    """Single search discovery result retaining provenance and retrieval timestamp."""

    url: str
    title: str = ""
    snippet: str = ""
    raw_content: str = ""
    retrieved_at: str = ""
    score: float = 0.0
    source_query: str = ""


@dataclass
class SearchResponse:
    """Bounded response from a SearchProvider query."""

    query: str
    results: List[SearchResult] = field(default_factory=list)
    usage: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    is_success: bool = True


class SearchProvider(Protocol):
    """Protocol for bounded web discovery search providers."""

    def is_available(self) -> bool:
        """Return True when the provider is enabled and configured."""
        ...

    async def search(
        self,
        query: str,
        *,
        max_results: int = 5,
        search_depth: str = "basic",
        include_raw_content: bool = False,
        include_domains: Optional[List[str]] = None,
        timeout_seconds: Optional[float] = None,
    ) -> SearchResponse:
        """Execute a bounded search query and return normalized SearchResult items."""
        ...

    async def close(self) -> None:
        """Close underlying HTTP resources."""
        ...
