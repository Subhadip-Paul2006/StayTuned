"""Unit and integration tests for OS-020A Ordered Numbered Credential Pool Integration."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.ai.circuit_breaker import AICircuitBreaker
from app.ai.credentials import CredentialManager
from app.ai.manager import ProviderManager
from app.ai.providers.base import (
    ProviderEnrichmentResponse,
    ProviderErrorCategory,
    ProviderUsage,
)
from app.ai.providers.google_gemma import GoogleGemmaProvider
from app.ai.providers.groq import GroqProvider, GroqProviderError
from app.config.settings import Settings, load_settings_from_env
from app.ai.budget import GlobalAIBudget


def _clear_ai_key_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for prefix in ("GROQ_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(prefix, raising=False)
        monkeypatch.delenv(f"{prefix}_FALLBACK", raising=False)
        for i in range(1, 6):
            monkeypatch.delenv(f"{prefix}_{i}", raising=False)


class _FakeHTTPResponse:
    def __init__(self, status: int, text: str, headers: Dict[str, str] | None = None) -> None:
        self.status = status
        self._text = text
        self.headers = headers or {}

    async def text(self) -> str:
        return self._text

    async def __aenter__(self) -> "_FakeHTTPResponse":
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None


class _FakeHTTPSession:
    def __init__(self, handler) -> None:
        self._handler = handler
        self.closed = False
        self.calls: List[Dict[str, Any]] = []

    def post(self, url: str, headers: Dict[str, str], json: Dict[str, Any]):
        self.calls.append({"url": url, "auth": headers.get("Authorization"), "json": json})
        return self._handler(url, headers, json)


# 1. Loading five numbered Groq keys in order
def test_load_five_numbered_groq_keys_in_order(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_ai_key_env(monkeypatch)
    for i in range(1, 6):
        monkeypatch.setenv(f"GROQ_API_KEY_{i}", f"groq-secret-{i}")

    settings = load_settings_from_env()
    assert settings.groq_api_keys == [f"groq-secret-{i}" for i in range(1, 6)]

    provider = GroqProvider(settings=settings)
    assert provider.credential_manager.configured_slot_count == 5
    assert provider.credential_manager.active_slot == "slot_1"
    assert provider.credential_manager.active_slot_number == 1
    assert provider.credential_manager.using_legacy_config is False
    assert provider.credential_manager.get_active_key() == "groq-secret-1"


# 2. Loading five numbered Gemini keys in order
def test_load_five_numbered_gemini_keys_in_order(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_ai_key_env(monkeypatch)
    for i in range(1, 6):
        monkeypatch.setenv(f"GEMINI_API_KEY_{i}", f"gemini-secret-{i}")

    settings = load_settings_from_env()
    assert settings.gemini_api_keys == [f"gemini-secret-{i}" for i in range(1, 6)]

    provider = GoogleGemmaProvider(settings=settings)
    assert provider.credential_manager.configured_slot_count == 5
    assert provider.credential_manager.active_slot == "slot_1"
    assert provider.credential_manager.active_slot_number == 1
    assert provider.credential_manager.using_legacy_config is False
    assert provider.credential_manager.get_active_key() == "gemini-secret-1"


# 3. Skipping blank numbered slots
def test_skip_blank_numbered_slots(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_ai_key_env(monkeypatch)
    monkeypatch.setenv("GROQ_API_KEY_1", "   ")
    monkeypatch.setenv("GROQ_API_KEY_2", "groq-slot-two")
    monkeypatch.setenv("GROQ_API_KEY_3", "")
    monkeypatch.setenv("GROQ_API_KEY_4", "groq-slot-four")
    monkeypatch.setenv("GROQ_API_KEY_5", "\t")

    settings = load_settings_from_env()
    assert settings.groq_api_keys == ["groq-slot-two", "groq-slot-four"]

    cm = CredentialManager("groq", numbered_keys=settings.groq_api_keys)
    assert cm.configured_slot_count == 2
    assert cm.get_active_key() == "groq-slot-two"


# 4. Deduplicating identical keys without logging key values
def test_deduplicate_identical_keys_without_logging_values(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _clear_ai_key_env(monkeypatch)
    secret_a = "gsk_super_secret_alpha_999"
    secret_b = "gsk_super_secret_beta_888"
    monkeypatch.setenv("GROQ_API_KEY_1", secret_a)
    monkeypatch.setenv("GROQ_API_KEY_2", secret_a)
    monkeypatch.setenv("GROQ_API_KEY_3", secret_b)
    monkeypatch.setenv("GROQ_API_KEY_4", secret_a)

    with caplog.at_level(logging.DEBUG):
        settings = load_settings_from_env()
        cm = CredentialManager("groq", numbered_keys=settings.groq_api_keys)
        diag = cm.get_diagnostic_summary()

    assert settings.groq_api_keys == [secret_a, secret_b]
    assert cm.configured_slot_count == 2
    assert diag["configured_slots"] == 2
    assert secret_a not in caplog.text
    assert secret_b not in caplog.text
    assert secret_a not in repr(settings)
    assert secret_b not in repr(diag)


# 5. Falling back to GROQ_API_KEY and GROQ_API_KEY_FALLBACK when numbered keys absent
def test_groq_legacy_fallback_when_numbered_absent(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_ai_key_env(monkeypatch)
    monkeypatch.setenv("GROQ_API_KEY", "groq-legacy-1")
    monkeypatch.setenv("GROQ_API_KEY_FALLBACK", "groq-legacy-2")

    settings = load_settings_from_env()
    assert settings.groq_api_keys == []

    provider = GroqProvider(settings=settings)
    cm = provider.credential_manager
    assert cm.using_legacy_config is True
    assert cm.configured_slot_count == 2
    assert cm.active_slot == "primary"
    assert cm.get_active_key() == "groq-legacy-1"

    assert cm.handle_auth_failure(ProviderErrorCategory.AUTH_401, is_confirmed_invalid_key=True) is True
    assert cm.active_slot == "fallback"
    assert cm.get_active_key() == "groq-legacy-2"


# 6. Falling back to GEMINI_API_KEY and GEMINI_API_KEY_FALLBACK when numbered keys absent
def test_gemini_legacy_fallback_when_numbered_absent(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_ai_key_env(monkeypatch)
    monkeypatch.setenv("GEMINI_API_KEY", "gem-legacy-1")
    monkeypatch.setenv("GEMINI_API_KEY_FALLBACK", "gem-legacy-2")

    settings = load_settings_from_env()
    assert settings.gemini_api_keys == []

    provider = GoogleGemmaProvider(settings=settings)
    cm = provider.credential_manager
    assert cm.using_legacy_config is True
    assert cm.configured_slot_count == 2
    assert cm.active_slot == "primary"
    assert cm.get_active_key() == "gem-legacy-1"


# 7. Empty numbered slots never block valid legacy credentials
def test_empty_numbered_slots_do_not_block_legacy_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_ai_key_env(monkeypatch)
    for i in range(1, 6):
        monkeypatch.setenv(f"GROQ_API_KEY_{i}", "   ")
        monkeypatch.setenv(f"GEMINI_API_KEY_{i}", "")
    monkeypatch.setenv("GROQ_API_KEY", "groq-legacy-ok")
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-legacy-ok")

    settings = load_settings_from_env()
    assert settings.groq_api_keys == []
    assert settings.gemini_api_keys == []

    groq_cm = GroqProvider(settings=settings).credential_manager
    gemini_cm = GoogleGemmaProvider(settings=settings).credential_manager
    assert groq_cm.get_active_key() == "groq-legacy-ok"
    assert groq_cm.using_legacy_config is True
    assert gemini_cm.get_active_key() == "gemini-legacy-ok"
    assert gemini_cm.using_legacy_config is True


# 8 & 9. Rotating sequentially through numbered keys on 401 and never retrying invalidated credential
@pytest.mark.asyncio
async def test_sequential_401_rotation_through_numbered_pool_without_retrying_invalid() -> None:
    settings = Settings(
        ai_enabled=True,
        groq_enrichment_enabled=True,
        groq_api_keys=["k1", "k2", "k3"],
    )
    attempted_auths: List[str] = []

    def handler(url, headers, json):
        auth = headers["Authorization"]
        attempted_auths.append(auth)
        if auth in ("Bearer k1", "Bearer k2"):
            return _FakeHTTPResponse(401, '{"error": "Invalid API Key"}')
        return _FakeHTTPResponse(
            200,
            '{"choices":[{"message":{"content":"{\\"items\\": []}"}}],"usage":{"prompt_tokens":10,"completion_tokens":5,"total_tokens":15}}',
        )

    session = _FakeHTTPSession(handler)
    provider = GroqProvider(
        settings=settings,
        circuit_breaker=AICircuitBreaker(),
        session=session,  # type: ignore[arg-type]
    )

    resp = await provider._post_chat_completion({"model": "test", "messages": []})
    assert "choices" in resp
    assert attempted_auths == ["Bearer k1", "Bearer k2", "Bearer k3"]
    assert provider.credential_manager.active_slot == "slot_3"
    assert provider.credential_manager.active_slot_number == 3

    # Subsequent request starts directly on k3, never retrying k1 or k2
    attempted_auths.clear()
    await provider._post_chat_completion({"model": "test", "messages": []})
    assert attempted_auths == ["Bearer k3"]


# 10. Never rotating on 429; opening circuit breaker and failing over to independent provider
@pytest.mark.asyncio
async def test_never_rotate_on_429_opens_breaker_and_fails_over() -> None:
    settings = Settings(
        ai_enabled=True,
        ai_enrichment_enabled=True,
        groq_enrichment_enabled=True,
        gemini_enrichment_enabled=True,
        groq_api_keys=["groq-k1", "groq-k2"],
        gemini_api_keys=["gem-k1"],
        ai_max_requests_per_process=10,
        ai_max_requests_per_job=10,
    )
    groq_cb = AICircuitBreaker()
    gemini_cb = AICircuitBreaker()
    groq_calls: List[str] = []

    def handler(url, headers, json):
        groq_calls.append(headers["Authorization"])
        return _FakeHTTPResponse(429, '{"error":"rate limit"}', headers={"Retry-After": "30"})

    groq = GroqProvider(
        settings=settings,
        circuit_breaker=groq_cb,
        session=_FakeHTTPSession(handler),  # type: ignore[arg-type]
    )

    mock_gemini = MagicMock()
    mock_gemini.name = "gemini"
    mock_gemini.is_configured.return_value = True
    mock_gemini.circuit_breaker = gemini_cb
    mock_gemini.last_usage = groq.last_usage
    mock_gemini.enrich_metadata = AsyncMock(
        return_value=ProviderEnrichmentResponse(
            provider="gemini",
            items=[{"title": "Test Hack", "location": "Bengaluru"}],
            usage=ProviderUsage(usage_available=False),
        )
    )
    mock_gemini.get_health.return_value = MagicMock(state="closed", available=True)

    pm = ProviderManager(
        settings=settings,
        groq_provider=groq,
        gemini_provider=mock_gemini,  # type: ignore[arg-type]
        budget=GlobalAIBudget(),
    )

    out = await pm.enrich_metadata_sequentially(
        "Bengaluru hackathon",
        [{"title": "Test Hack"}],
        MagicMock(platform="telegram", user_id="u1", category="hackathons", is_cancelled=False),
    )

    assert groq_calls == ["Bearer groq-k1"]  # Never rotated to groq-k2
    assert groq.credential_manager.active_slot == "slot_1"
    assert groq_cb.state == "open"
    assert out.provider_used == "gemini"
    assert out.failover_occurred is True


# 11. Never rotating on 503 or timeout; failing over cleanly according to OS-020
@pytest.mark.asyncio
async def test_never_rotate_on_503_or_timeout_and_fail_over() -> None:
    settings = Settings(
        ai_enabled=True,
        ai_enrichment_enabled=True,
        groq_enrichment_enabled=True,
        gemini_enrichment_enabled=True,
        groq_api_keys=["groq-k1", "groq-k2"],
        gemini_api_keys=["gem-k1"],
        ai_max_requests_per_process=10,
        ai_max_requests_per_job=10,
    )
    groq_cb = AICircuitBreaker()
    gemini_cb = AICircuitBreaker()
    groq_calls: List[str] = []

    def handler_503(url, headers, json):
        groq_calls.append(headers["Authorization"])
        return _FakeHTTPResponse(503, "Service Unavailable")

    groq = GroqProvider(
        settings=settings,
        circuit_breaker=groq_cb,
        session=_FakeHTTPSession(handler_503),  # type: ignore[arg-type]
    )

    mock_gemini = MagicMock()
    mock_gemini.name = "gemini"
    mock_gemini.is_configured.return_value = True
    mock_gemini.circuit_breaker = gemini_cb
    mock_gemini.last_usage = groq.last_usage
    mock_gemini.enrich_metadata = AsyncMock(
        return_value=ProviderEnrichmentResponse(
            provider="gemini",
            items=[{"title": "Test Hack 503", "location": "Pune"}],
            usage=ProviderUsage(usage_available=False),
        )
    )
    mock_gemini.get_health.return_value = MagicMock(state="closed", available=True)

    pm = ProviderManager(
        settings=settings,
        groq_provider=groq,
        gemini_provider=mock_gemini,  # type: ignore[arg-type]
        budget=GlobalAIBudget(),
    )

    out = await pm.enrich_metadata_sequentially(
        "Pune hackathon",
        [{"title": "Test Hack 503"}],
        MagicMock(platform="telegram", user_id="u2", category="hackathons", is_cancelled=False),
    )

    assert groq_calls == ["Bearer groq-k1"]
    assert groq.credential_manager.active_slot == "slot_1"
    assert out.provider_used == "gemini"
    assert out.failover_occurred is True


# 12. Never rotating on generic 403
@pytest.mark.asyncio
async def test_never_rotate_on_generic_403() -> None:
    settings = Settings(
        ai_enabled=True,
        groq_enrichment_enabled=True,
        groq_api_keys=["groq-k1", "groq-k2"],
    )
    groq_calls: List[str] = []

    def handler_403(url, headers, json):
        groq_calls.append(headers["Authorization"])
        return _FakeHTTPResponse(403, '{"error":"forbidden"}')

    groq = GroqProvider(
        settings=settings,
        circuit_breaker=AICircuitBreaker(),
        session=_FakeHTTPSession(handler_403),  # type: ignore[arg-type]
    )

    with pytest.raises(GroqProviderError) as exc_info:
        await groq._post_chat_completion({"model": "test", "messages": []})

    assert exc_info.value.category == ProviderErrorCategory.PERMISSION_403
    assert groq_calls == ["Bearer groq-k1"]
    assert groq.credential_manager.active_slot == "slot_1"


# 13. Thread-safe / asyncio-safe concurrent 401 rotation
@pytest.mark.asyncio
async def test_concurrent_401_rotation_does_not_skip_slots() -> None:
    cm = CredentialManager("groq", numbered_keys=["k1", "k2", "k3"])

    async def fail_on_k1() -> bool:
        await asyncio.sleep(0)
        return cm.handle_auth_failure(
            ProviderErrorCategory.AUTH_401,
            is_confirmed_invalid_key=True,
            failed_key="k1",
        )

    results = await asyncio.gather(*(fail_on_k1() for _ in range(5)))
    assert all(results)
    # Concurrent 401s for the SAME failed key k1 must land on slot_2, NOT skip to slot_3/disabled
    assert cm.active_slot == "slot_2"
    assert cm.active_slot_number == 2
    assert cm.get_active_key() == "k2"


# 14. Masked diagnostics and zero secret exposure in logs / Settings / CredentialManager
def test_masked_diagnostics_and_zero_secret_exposure(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_ai_key_env(monkeypatch)
    secrets = [
        "gsk_secret_one_xyz",
        "gsk_secret_two_xyz",
        "AIza_secret_one_xyz",
    ]
    monkeypatch.setenv("GROQ_API_KEY_1", secrets[0])
    monkeypatch.setenv("GROQ_API_KEY_3", secrets[1])
    monkeypatch.setenv("GEMINI_API_KEY_2", secrets[2])

    settings = load_settings_from_env()
    diag = settings.get_credential_diagnostics()
    assert diag["groq"] == {
        "configured_slots": 2,
        "active_slot_number": 1,
        "using_legacy_config": False,
    }
    assert diag["gemini"] == {
        "configured_slots": 1,
        "active_slot_number": 1,
        "using_legacy_config": False,
    }
    assert diag["enabled_providers"] == ["groq", "gemini"]

    serialized = f"{diag} {repr(settings)}"
    for secret in secrets:
        assert secret not in serialized
