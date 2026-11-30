"""Common messaging platform client and handler interface contracts.

Defines protocols shared between Telegram and future platform adapters (e.g. Discord).
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from app.runtime.request_context import RequestContext


@runtime_checkable
class PlatformBot(Protocol):
    """Protocol for messaging platform bots (Telegram, Discord, etc.)."""

    async def start(self) -> None:
        """Start the platform bot and begin polling or listening."""
        ...

    async def stop(self) -> None:
        """Gracefully stop the platform bot."""
        ...


@runtime_checkable
class ResearchServiceProtocol(Protocol):
    """Protocol for research orchestration services."""

    async def execute_research(self, context: RequestContext) -> Any:
        """Execute research for the given request context."""
        ...
