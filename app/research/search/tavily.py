"""Tavily Search API provider for bounded category and fallback discovery (OS-018)."""

from __future__ import annotations

from app.runtime.metrics import provider_attempt, provider_model, record
import asyncio
from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional

import aiohttp
from app.utils.async_dns import OwnedResolver

from app.config.settings import Settings, get_settings
from app.research.search.base import SearchResponse, SearchResult
from app.utils.urls import is_safe_url_reference as is_safe_url

logger = logging.getLogger("opportunity_scout.research.search.tavily")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_category_queries(category: Optional[str], source_id: Optional[str] = None) -> List[str]:
    """Build bounded, category-specific, source-aware search queries."""
    cat = (category or "").strip().lower()
    if source_id == "devpost":
        return ["site:devpost.com/hackathons current open hackathons 2026 2027"]
    if source_id == "ethglobal":
        return ["site:ethglobal.com/events upcoming hackathons 2026 2027"]

    if cat == "hackathons":
        return [
            "site:devpost.com/hackathons current open hackathons 2026 2027",
            "site:devfolio.co current open hackathons registration",
        ]
    if cat == "ideathons":
        return [
            "current open ideathons innovation challenge student registration 2026 2027",
            "site:unstop.com ideathon innovation challenge apply",
        ]
    if cat in ("startup_opportunities", "startup_pitching"):
        return [
            "startup pitch competition demo day accelerator applications open 2026 2027",
            "government startup challenge accelerator open applications India",
        ]
    if cat == "grants":
        return [
            "site:gov.in startup grant call for proposals NIDHI BIRAC DST AIM iDEX open",
            "government innovation grant funding call open applications 2026 2027",
        ]
    return ["open tech hackathon innovation challenge grant applications 2026 2027"]


class TavilySearchProvider:
    """Tavily Search API client (https://api.tavily.com/search) with shared HTTP session."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        session: Optional[aiohttp.ClientSession] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._dns_resolver = None
        self._external_session = session is not None
        self._session: Optional[aiohttp.ClientSession] = session
        self.calls_made: int = 0
        self.results_returned: int = 0

    def is_available(self) -> bool:
        return bool(
            getattr(self.settings, "tavily_search_enabled", True)
            and getattr(self.settings, "tavily_api_key", None)
        )

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._dns_resolver = OwnedResolver()
            self._session = aiohttp.ClientSession(trust_env=False,
                connector=aiohttp.TCPConnector(resolver=self._dns_resolver, use_dns_cache=False, limit=4))
        return self._session

    async def close(self) -> None:
        if self._session is not None and not self._external_session and not self._session.closed:
            await self._session.close()
        if not self._external_session:
            self._session = None
            if self._dns_resolver is not None:
                await self._dns_resolver.close()
                self._dns_resolver = None

    async def search(
        self,
        query: str,
        *,
        max_results: Optional[int] = None,
        search_depth: Optional[str] = None,
        include_raw_content: bool = False,
        include_domains: Optional[List[str]] = None,
        timeout_seconds: Optional[float] = None,
    ) -> SearchResponse:
        """Query Tavily Search API without ever using generated answers as opportunity records."""
        if not self.is_available():
            return SearchResponse(query=query, results=[], is_success=False, error="TAVILY_UNAVAILABLE")

        timeout = float(
            timeout_seconds
            if timeout_seconds is not None and timeout_seconds > 0
            else getattr(self.settings, "tavily_timeout_seconds", 15.0)
        )
        depth = search_depth or getattr(self.settings, "tavily_search_depth", "basic")
        limit = int(max_results or getattr(self.settings, "tavily_max_results", 5))
        base_url = getattr(self.settings, "tavily_api_base_url", "https://api.tavily.com").rstrip("/")
        endpoint = f"{base_url}/search"

        payload: Dict[str, Any] = {
            "api_key": self.settings.tavily_api_key,
            "query": query,
            "search_depth": depth,
            "max_results": limit,
            "include_answer": False,
            "include_raw_content": include_raw_content,
        }
        if include_domains:
            payload["include_domains"] = include_domains

        self.calls_made += 1
        try:
            session = await self._get_session()
            provider_model("tavily", "search")
            with provider_attempt("tavily") as attempt:
                async with session.post(
                    endpoint,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=timeout),
                ) as resp:
                    attempt["failed"] = resp.status >= 400
                    record("provider.tavily.unknown_usage")
                    if resp.status == 429:
                        record("provider.tavily.rate_limit")
                    if resp.status >= 400:
                        err_text = await resp.text(errors="replace")
                        logger.warning("Tavily HTTP %d for query=%r: %s", resp.status, query, err_text[:200])
                        return SearchResponse(
                            query=query,
                            results=[],
                            is_success=False,
                            error=f"TAVILY_HTTP_{resp.status}",
                        )
                    data = await resp.json()
        except asyncio.CancelledError:
            raise
        except asyncio.TimeoutError:
            logger.warning("Tavily search timed out after %.1fs for query=%r", timeout, query)
            return SearchResponse(query=query, results=[], is_success=False, error="TAVILY_TIMEOUT")
        except aiohttp.ClientError as err:
            logger.warning("Tavily network error for query=%r: %s", query, err)
            return SearchResponse(
                query=query,
                results=[],
                is_success=False,
                error=f"TAVILY_NETWORK_ERROR: {type(err).__name__}",
            )
        except Exception as err:
            logger.warning("Tavily unexpected error for query=%r: %s", query, err)
            return SearchResponse(
                query=query,
                results=[],
                is_success=False,
                error=f"TAVILY_ERROR: {type(err).__name__}",
            )

        retrieved_at = _utc_now_iso()
        raw_results = data.get("results") if isinstance(data, dict) else []
        parsed: List[SearchResult] = []
        if isinstance(raw_results, list):
            for item in raw_results[:limit]:
                if not isinstance(item, dict):
                    continue
                url = str(item.get("url") or "").strip()
                if not url or not is_safe_url(url):
                    continue
                parsed.append(
                    SearchResult(
                        url=url,
                        title=str(item.get("title") or "").strip(),
                        snippet=str(item.get("content") or "").strip(),
                        raw_content=str(item.get("raw_content") or "").strip(),
                        retrieved_at=retrieved_at,
                        score=float(item.get("score") or 0.0),
                        source_query=query,
                    )
                )

        self.results_returned += len(parsed)
        usage: Dict[str, Any] = {}
        if isinstance(data, dict):
            if "usage" in data and isinstance(data["usage"], dict):
                usage = dict(data["usage"])
            if "response_time" in data:
                usage["response_time"] = data["response_time"]

        return SearchResponse(
            query=query,
            results=parsed,
            usage=usage,
            is_success=True,
        )
