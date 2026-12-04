"""Research coordination service for Opportunity Scout."""

from __future__ import annotations

from app.runtime.metrics import Metrics, metrics_scope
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
        self.metrics = Metrics(enabled=self.settings.metrics_enabled,
                               source_ids=[s.id for s in self.orchestrator.registry.load_all_sources()] if hasattr(self.orchestrator, "registry") else ())

    async def execute_research(
        self,
        context: RequestContext,
        filter_criteria: Optional[FilterCriteria] = None,
        progress_callback: Optional[Callable[[str], Awaitable[None]]] = None,
    ) -> ResearchResponse:
        """Run research for the provided request context."""
        with metrics_scope(self.metrics):
            return await self.orchestrator.execute_research(
                context, filter_criteria=filter_criteria,
                **({"progress_callback": progress_callback} if progress_callback is not None else {}),
            )

    async def close(self) -> None:
        """Release orchestrator AI and browser/HTTP resources."""
        if hasattr(self.orchestrator, "close"):
            await self.orchestrator.close()
