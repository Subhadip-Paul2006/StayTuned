"""Automated tests for OS-020: Intelligent AI Provider Manager, Credential Recovery & Failover.

All tests in this module use mocked provider/HTTP responses ([MOCKED]).
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.ai.budget import GlobalAIBudget
from app.ai.circuit_breaker import AICircuitBreaker, get_provider_circuit_breaker
from app.ai.credentials import CredentialManager
from app.ai.manager import ProviderManager
from app.ai.providers.base import (
    ProviderEnrichmentResponse,
    ProviderError,
    ProviderErrorCategory,
    ProviderHealth,
    ProviderUsage,
)
from app.ai.providers.groq import GroqProvider
from app.config.settings import ConfigurationError, Settings
from app.research.browser import FetchedPage
from app.research.fetchers import PageFetcher
from app.research.orchestrator import ResearchOrchestrator
from app.runtime.request_context import RequestContext
from app.sources.registry import SourceConfig, SourceRegistry


def _make_mock_provider(
    name: str,
    *,
    configured: bool = True,
    available: bool = True,
    state: str = "closed",
) -> MagicMock:
    p = MagicMock()
    p.name = name
    p.is_configured.return_value = configured
    p.get_health.return_value = ProviderHealth(
        provider_name=name,
        state=state,
        available=configured and available,
    )
    p.enrich_metadata = AsyncMock()
    p.close = AsyncMock()
    return p


# 1, 10. Deterministic mode & all keys absent still deliver deterministic results without AI calls
@pytest.mark.asyncio
async def test_mocked_deterministic_and_all_keys_absent_succeed():
    src = SourceConfig(id="devfolio", name="Devfolio", url="https://devfolio.co/hackathons", category="hackathons")
    next_data = {
        "props": {"pageProps": {"dehydratedState": {"queries": [{"state": {"data": {"open_hackathons": [
            {"name": "Zero Key Hack 2099", "slug": "zero-key-2099", "is_online": True, "settings": {"reg_ends_at": "2099-12-01T00:00:00Z"}}
        ]}}}]}}}
    }
    html = f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(next_data)}</script></html>'
    fetcher = AsyncMock(spec=PageFetcher)
    fetcher.fetch.return_value = FetchedPage(
        url=src.url, status_code=200, text="Zero Key Hackathon 2099", raw_html=html, is_success=True
    )
    registry = MagicMock(spec=SourceRegistry)
    registry.get_sources_for_request.return_value = [src]

    settings = Settings(gemini_api_key=None, groq_api_key=None, ai_enrichment_enabled=False)
    orch = ResearchOrchestrator(settings=settings, source_registry=registry, fetcher=fetcher)
    resp = await orch.execute_research(RequestContext(platform="telegram", user_id="u-0", category="hackathons"))

    assert resp.opportunities_verified == 1
    assert resp.ai_requests_made == 0


# 2 & 18. Groq succeeds without calling Gemini (sequential, no duplicate parallel calls)
@pytest.mark.asyncio
async def test_mocked_groq_primary_succeeds_without_calling_gemini():
    groq = _make_mock_provider("groq")
    groq.enrich_metadata.return_value = ProviderEnrichmentResponse(
        provider="groq",
        items=["item1"],
        usage=ProviderUsage(input_tokens=100, output_tokens=40, total_tokens=140, usage_available=True),
    )
    gemini = _make_mock_provider("gemini")
    budget = GlobalAIBudget()
    settings = Settings(ai_enrichment_enabled=True, ai_max_requests_per_job=2, ai_max_requests_per_process=6)

    mgr = ProviderManager(settings=settings, groq_provider=groq, gemini_provider=gemini, budget=budget)
    ctx = RequestContext(platform="telegram", user_id="u1", category="hackathons")
    res = await mgr.enrich_metadata_sequentially("source", [{"title": "Hack"}], ctx)

    assert res.provider_used == "groq"
    assert res.failover_occurred is False
    assert res.selection_reason == "primary_success"
    groq.enrich_metadata.assert_awaited_once()
    gemini.enrich_metadata.assert_not_called()
    snap = budget.snapshot()
    assert snap["input_tokens"] == 100
    assert snap["output_tokens"] == 40
    assert snap["per_provider"]["groq"]["successful"] == 1


# 3. Groq 503 triggers one bounded Gemini fallback
@pytest.mark.asyncio
async def test_mocked_groq_503_triggers_single_gemini_failover():
    groq = _make_mock_provider("groq")
    groq.enrich_metadata.side_effect = ProviderError(
        "503 unavailable", provider="groq", category=ProviderErrorCategory.SERVER_5XX, status_code=503
    )
    gemini = _make_mock_provider("gemini")
    gemini.enrich_metadata.return_value = ProviderEnrichmentResponse(
        provider="gemini",
        items=["gemini_item"],
        usage=ProviderUsage(usage_available=False),
    )
    budget = GlobalAIBudget()
    settings = Settings(ai_enrichment_enabled=True, ai_max_requests_per_job=2, ai_max_requests_per_process=6)

    mgr = ProviderManager(settings=settings, groq_provider=groq, gemini_provider=gemini, budget=budget)
    ctx = RequestContext(platform="telegram", user_id="u2", category="hackathons")
    res = await mgr.enrich_metadata_sequentially("source", [{"title": "Hack"}], ctx)

    assert res.provider_used == "gemini"
    assert res.failover_occurred is True
    assert res.selection_reason == "failover_success"
    assert res.requests_made == 2
    groq.enrich_metadata.assert_awaited_once()
    gemini.enrich_metadata.assert_awaited_once()
    assert budget.snapshot()["usage_available"] is False


# 4 & 5. Groq 429 does NOT rotate Groq key, trips Groq breaker, and fails over to Gemini
@pytest.mark.asyncio
async def test_mocked_groq_429_does_not_rotate_groq_key_and_fails_over_to_gemini():
    cred_mgr = CredentialManager("groq", primary_key="gsk_primary", fallback_key="gsk_fallback")
    groq_breaker = AICircuitBreaker(default_cooldown_seconds=60.0)
    groq_provider = GroqProvider(
        Settings(groq_api_key="gsk_primary", groq_api_key_fallback="gsk_fallback", groq_enrichment_enabled=True),
        circuit_breaker=groq_breaker,
        credential_manager=cred_mgr,
    )

    mock_resp = AsyncMock()
    mock_resp.status = 429
    mock_resp.headers = {"Retry-After": "30"}
    mock_resp.text.return_value = "Rate limit exceeded"
    mock_post_ctx = AsyncMock()
    mock_post_ctx.__aenter__.return_value = mock_resp
    mock_session = MagicMock()
    mock_session.closed = False
    mock_session.post.return_value = mock_post_ctx
    groq_provider._session = mock_session

    gemini = _make_mock_provider("gemini")
    gemini.enrich_metadata.return_value = ProviderEnrichmentResponse(provider="gemini", items=["ok"])
    budget = GlobalAIBudget()
    settings = Settings(ai_enrichment_enabled=True, ai_max_requests_per_job=2, ai_max_requests_per_process=6)

    mgr = ProviderManager(settings=settings, groq_provider=groq_provider, gemini_provider=gemini, budget=budget)
    res = await mgr.enrich_metadata_sequentially("text", [{"title": "Hack"}], RequestContext(user_id="u3"))

    # Groq key must NOT have rotated on 429
    assert cred_mgr.active_slot == "primary"
    assert mock_session.post.call_count == 1
    assert groq_breaker.is_open()
    assert res.provider_used == "gemini"
    assert res.failover_occurred is True


# 6 & 7. Groq 401 rotates to fallback key; generic 403 does NOT rotate
def test_mocked_credential_rotation_only_on_401_not_403_or_429():
    cm = CredentialManager("groq", primary_key="k1", fallback_key="k2", rotate_on_auth_failure=True)
    assert cm.active_slot == "primary"

    # 403 must NOT rotate
    assert cm.handle_auth_failure(ProviderErrorCategory.PERMISSION_403, is_confirmed_invalid_key=True) is False
    assert cm.active_slot == "primary"

    # 429 must NOT rotate
    assert cm.handle_auth_failure(ProviderErrorCategory.RATE_LIMIT_429, is_confirmed_invalid_key=True) is False
    assert cm.active_slot == "primary"

    # Confirmed 401 activates fallback
    assert cm.handle_auth_failure(ProviderErrorCategory.AUTH_401, is_confirmed_invalid_key=True) is True
    assert cm.active_slot == "fallback"
    assert cm.get_active_key() == "k2"


# 8. Gemini 429 does NOT rotate Gemini key
def test_mocked_gemini_429_never_rotates_key():
    cm = CredentialManager("gemini", primary_key="gem_1", fallback_key="gem_2", rotate_on_auth_failure=True)
    assert cm.handle_auth_failure(ProviderErrorCategory.RATE_LIMIT_429, is_confirmed_invalid_key=False) is False
    assert cm.active_slot == "primary"


# 9. Both providers unavailable still deliver deterministic fallback
@pytest.mark.asyncio
async def test_mocked_both_providers_unavailable_returns_deterministic_fallback():
    groq = _make_mock_provider("groq", available=False, state="open")
    gemini = _make_mock_provider("gemini", available=False, state="open")
    budget = GlobalAIBudget()
    settings = Settings(ai_enrichment_enabled=True, ai_max_requests_per_job=2, ai_max_requests_per_process=6)

    mgr = ProviderManager(settings=settings, groq_provider=groq, gemini_provider=gemini, budget=budget)
    res = await mgr.enrich_metadata_sequentially("text", [{"title": "Hack"}], RequestContext(user_id="u9"))

    assert res.provider_used is None
    assert res.selection_reason == "all_providers_unavailable_deterministic_fallback"
    assert res.requests_made == 0


# 11. Global budgets shared across concurrent jobs
@pytest.mark.asyncio
async def test_mocked_global_budget_shared_across_concurrent_jobs():
    budget = GlobalAIBudget()
    groq = _make_mock_provider("groq")
    groq.enrich_metadata.return_value = ProviderEnrichmentResponse(provider="groq", items=[])
    gemini = _make_mock_provider("gemini")
    settings = Settings(ai_enrichment_enabled=True, ai_max_requests_per_job=2, ai_max_requests_per_process=2)

    mgr = ProviderManager(settings=settings, groq_provider=groq, gemini_provider=gemini, budget=budget)
    results = await asyncio.gather(
        mgr.enrich_metadata_sequentially("t", [{"title": "A"}], RequestContext(user_id="u1")),
        mgr.enrich_metadata_sequentially("t", [{"title": "B"}], RequestContext(user_id="u2")),
        mgr.enrich_metadata_sequentially("t", [{"title": "C"}], RequestContext(user_id="u3")),
    )
    assert sum(r.requests_made for r in results) == 2
    assert budget.snapshot()["rejected_by_budget"] >= 1


# 12. Concurrent key-switch attempts do not create races
def test_mocked_concurrent_key_rotation_race_free():
    cm = CredentialManager("groq", primary_key="p1", fallback_key="f1", rotate_on_auth_failure=True)
    outcomes = []

    def worker():
        outcomes.append(cm.handle_auth_failure(ProviderErrorCategory.AUTH_401, is_confirmed_invalid_key=True))

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    # Only 1 thread rotates primary->fallback; 1 more exhausts fallback->disabled; rest return False
    assert outcomes.count(True) == 1
    assert cm.active_slot in ("fallback", "disabled")


# 13 & 14. No provider request after cancellation & bounded by deadline
@pytest.mark.asyncio
async def test_mocked_cancelled_context_and_deadline_prevent_provider_calls():
    groq = _make_mock_provider("groq")
    gemini = _make_mock_provider("gemini")
    mgr = ProviderManager(settings=Settings(ai_enrichment_enabled=True, ai_max_requests_per_job=1), groq_provider=groq, gemini_provider=gemini)

    cancelled_ctx = RequestContext(user_id="uc")
    cancelled_ctx.cancel()
    res1 = await mgr.enrich_metadata_sequentially("t", [{"title": "X"}], cancelled_ctx)
    assert res1.selection_reason == "cancelled"
    groq.enrich_metadata.assert_not_called()

    res2 = await mgr.enrich_metadata_sequentially("t", [{"title": "Y"}], RequestContext(user_id="ud"), remaining_deadline_seconds=0.5)
    assert res2.selection_reason == "insufficient_job_deadline"
    groq.enrich_metadata.assert_not_called()


# 15. Secrets never appear in Settings repr or CredentialManager logs
def test_mocked_secrets_never_exposed_in_repr_or_logs(caplog):
    s = Settings(
        groq_api_key="gsk_secret_primary_123",
        groq_api_key_fallback="gsk_secret_fallback_456",
        gemini_api_key="AIzaSecretPrimary789",
        gemini_api_key_fallback="AIzaSecretFallback000",
    )
    rendered = repr(s)
    for secret in ("gsk_secret_primary_123", "gsk_secret_fallback_456", "AIzaSecretPrimary789", "AIzaSecretFallback000"):
        assert secret not in rendered

    with caplog.at_level(logging.DEBUG):
        cm = CredentialManager("groq", primary_key="gsk_secret_primary_123", fallback_key="gsk_secret_fallback_456")
        cm.handle_auth_failure(ProviderErrorCategory.AUTH_401, is_confirmed_invalid_key=True)
    assert "gsk_secret_primary_123" not in caplog.text
    assert "gsk_secret_fallback_456" not in caplog.text


# 17. Cooldown and half-open recovery
def test_mocked_circuit_breaker_half_open_recovery():
    cb = AICircuitBreaker(default_cooldown_seconds=0.05)
    cb.trip(cooldown_seconds=0.05, reason="429")
    assert cb.state == "open"
    assert cb.is_open() is True

    time.sleep(0.08)
    assert cb.state == "half_open"
    assert cb.try_acquire_half_open_probe() is True
    # Second concurrent probe blocked while half-open probe is in flight
    assert cb.try_acquire_half_open_probe() is False
    cb.record_success()
    assert cb.state == "closed"


# 20. Settings validation rejects prohibited 429 key rotation
def test_mocked_settings_rejects_429_key_rotation():
    s = Settings(groq_key_rotation_on_429=True)
    with pytest.raises(ConfigurationError):
        s.validate()
