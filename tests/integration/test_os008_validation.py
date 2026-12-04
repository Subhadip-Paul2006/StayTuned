"""Validation test suite for Phase 04 / OS-008 (Live Acceptance & External Services)."""

from __future__ import annotations

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.ai.client import AIClient
from app.ai.providers.google_gemma import GemmaProviderError
from app.config.settings import Settings, get_settings
from app.opportunities.enums import OpportunityCategory
from app.research.browser.obscura_client import ObscuraClient
from app.sources.registry import SourceRegistry
from app.utils.urls import is_safe_url


def test_settings_live_configuration_integrity():
    """Verify settings defaults and persistence rejections."""
    settings = get_settings()
    assert settings.bot_access_mode == "public"
    assert settings.persist_conversations is False
    assert settings.persist_research_results is False
    assert settings.persist_user_data is False
    assert settings.ai_model == "gemma-4-26b-a4b-it"


def test_default_sources_catalog_covers_all_categories():
    """Verify default_sources.yaml provides sources for all 6 opportunity categories."""
    registry = SourceRegistry()
    sources = registry.load_catalog()

    categories_present = {s.category for s in sources if s.enabled}

    for cat in OpportunityCategory:
        assert cat.value in categories_present, f"Missing source for category: {cat.value}"


def test_ssrf_protection_for_live_custom_sources():
    """Verify SSRF protection strictly rejects private and cloud metadata addresses."""
    forbidden_targets = [
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://127.0.0.1:8080/metrics",
        "http://localhost/admin",
        "http://10.0.0.1/internal",
        "http://192.168.1.1/router",
        "http://172.16.0.1/vpc",
        "file:///etc/shadow",
        "ftp://ftp.example.com",
    ]

    for target in forbidden_targets:
        assert is_safe_url(target) is False, f"Unsafe URL was permitted: {target}"

    allowed_targets = [
        "https://devpost.com/hackathons",
        "https://mlh.io/seasons/2026/events",
        "https://unstop.com/hackathons",
        "https://www.startupindia.gov.in/content/sih/en/reinnovate-bharat.html",
    ]

    for target in allowed_targets:
        assert is_safe_url(target) is True, f"Valid public URL was rejected: {target}"


def test_obscura_gate_strictly_enforced():
    """Verify Obscura client stays gated as unverified when POC artifacts are absent."""
    client = ObscuraClient()
    assert client.is_available() is False


@pytest.mark.asyncio
async def test_ai_client_handles_policy_forbidden_gracefully():
    """Verify AIClient handles 403 policy forbidden error cleanly without retrying."""
    mock_provider = AsyncMock()
    mock_provider.extract_opportunities.side_effect = GemmaProviderError(
        "API access forbidden by policy (403): Request to POST /v1beta/models/gemma-4-26b-a4b-it not allowed by policy"
    )

    client = AIClient(provider=mock_provider)
    result = await client.extract_and_validate("sample text", source_url="https://example.com")

    assert result.opportunities == []
    assert "forbidden" in result.reasoning_summary.lower()
    # Ensure it failed fast without doing max_retries
    assert mock_provider.extract_opportunities.call_count == 1


def test_unresolved_dns_is_rejected_fail_closed():
    with patch("socket.getaddrinfo", side_effect=OSError("synthetic DNS failure")):
        assert is_safe_url("https://unresolved.invalid/resource") is False
