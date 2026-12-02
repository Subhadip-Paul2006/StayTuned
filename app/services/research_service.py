"""Research coordination service for Opportunity Scout."""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

from app.config.settings import Settings, get_settings
from app.opportunities.schemas import FilterCriteria
from app.platforms.common.interfaces import ResearchServiceProtocol
from app.platforms.common.response_models import ResearchResponse
from app.research.orchestrator import ResearchOrchestrator
from app.runtime.request_context import RequestContext


class ResearchService(ResearchServiceProtocol):
    """Coordinates research requests from messaging platforms."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        orchestrator: Optional[ResearchOrchestrator] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.orchestrator = orchestrator or ResearchOrchestrator(self.settings)

    async def execute_research(
        self,
        context: RequestContext,
        filter_criteria: Optional[FilterCriteria] = None,
        progress_callback: Optional[Callable[[str], Awaitable[None]]] = None,
    ) -> ResearchResponse:
        """Run research for the provided request context."""
        if progress_callback is not None:
            return await self.orchestrator.execute_research(
                context,
                filter_criteria=filter_criteria,
                progress_callback=progress_callback,
            )
        return await self.orchestrator.execute_research(context, filter_criteria=filter_criteria)

    async def close(self) -> None:
        """Release orchestrator AI and browser/HTTP resources."""
        if hasattr(self.orchestrator, "close"):
            await self.orchestrator.close()
