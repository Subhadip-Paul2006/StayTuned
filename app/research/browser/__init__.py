"""Browser research engine protocols and data models."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Protocol, runtime_checkable


@dataclass
class FetchedPage:
    """In-memory representation of a retrieved and parsed public webpage."""

    url: str
    status_code: int = 200
    title: str = ""
    text: str = ""
    links: List[str] = field(default_factory=list)
    engine_used: str = "none"
    error_code: Optional[str] = None
    is_success: bool = True
    raw_html: str = ""

    @property
    def has_content(self) -> bool:
        return bool(self.text.strip())


@runtime_checkable
class BrowserClientProtocol(Protocol):
    """Protocol for browser engines (Obscura, Playwright, HTTP)."""

    async def fetch_page(self, url: str) -> FetchedPage:
        """Fetch a single public webpage and extract text and links."""
        ...

    def is_available(self) -> bool:
        """Return True if the underlying engine binary and dependencies are available."""
        ...
