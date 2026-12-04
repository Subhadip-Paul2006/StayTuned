"""Unit & fixture tests for OS-017: deterministic metadata enrichment, evidence states, Groq ops, and formatter."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.ai.circuit_breaker import AICircuitBreaker
from app.ai.providers.groq import (
    GroqBrowserDiscoveryResult,
    GroqEnrichedField,
    GroqEnrichedOpportunity,
    GroqEnrichmentBatch,
    GroqProvider,
    GroqProviderError,
)
from app.ai.schemas.opportunity_output import ExtractedOpportunity
from app.config.settings import Settings, load_settings_from_env
from app.opportunities.enums import FieldVerificationStatus
from app.opportunities.schemas import FieldEvidence, Opportunity
from app.platforms.common.response_models import OpportunityItem
from app.platforms.telegram.formatters.response_formatter import format_opportunity_card
from app.research.browser import FetchedPage
from app.research.enrichment import MetadataEnricher
from app.research.extractors.adapters import DevfolioExtractor
from app.research.extractors.base import make_field_evidence, merge_field_evidence
from app.research.extractors.detail_page import enrich_opportunity_from_page
from app.runtime.request_context import RequestContext
from app.sources.registry import SourceConfig


# ---------------------------------------------------------------------------
# 1. Phase 7 Screenshot Examples (Deterministic, Independent of AI)
# ---------------------------------------------------------------------------


def test_abhyudaya_2026_deterministic_extraction():
    """ABHYUDAYA 2026: Challakere Rural, India | Free | Offline | Prize Not Disclosed."""
    next_data = {
        "props": {
            "pageProps": {
                "hackathon": {
                    "name": "ABHYUDAYA 2026",
                    "slug": "abhyudaya",
                    "is_online": False,
                    "city": "Challakere Rural",
                    "country": "India",
                    "starts_at": "2026-12-10T09:00:00+05:30",
                    "settings": {"reg_ends_at": "2099-12-08T18:00:00+05:30"},
                    "faqs": [
                        {"question": "Registration costs?", "answer": "Nada. Free entry for all."},
                    ],
                }
            }
        }
    }
    html = f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(next_data)}</script></html>'
    page = FetchedPage(
        url="https://abhyudaya.devfolio.co/overview",
        text="ABHYUDAYA 2026 Happening: Challakere Rural, India. Registration costs? Nada. Free entry.",
        raw_html=html,
        is_success=True,
    )
    src = SourceConfig(id="devfolio", name="Devfolio", category="hackathons", url="https://devfolio.co/hackathons")
    items = DevfolioExtractor().extract(src, page)
    assert len(items) == 1
    opp = items[0]
    assert opp.title == "ABHYUDAYA 2026"
    assert opp.location == "Challakere Rural, India"
    assert opp.participation_mode == "Offline"
    assert opp.participation_fee == "Free"
    assert opp.prize_pool == "Unknown"
    assert opp.field_evidence["prize_pool"].status == FieldVerificationStatus.NOT_DISCLOSED.value
    assert opp.field_evidence["location"].status == FieldVerificationStatus.VERIFIED_VALUE.value
    assert opp.field_evidence["participation_fee"].status == FieldVerificationStatus.VERIFIED_VALUE.value


def test_hack_for_tomorrow_2026_and_conflicting_prize_sources():
    """Hack For Tomorrow 2026: Kochi / Ernakulam, Kerala, India | Offline | Free | Conflict detection."""
    devfolio_page = FetchedPage(
        url="https://hft2026.devfolio.co/overview",
        text=(
            "Hack For Tomorrow 2026. Venue: Kochi / Ernakulam, Kerala, India. "
            "Mode: Offline. How much is the registration fee? Free. "
            "Available in Prizes: INR 50,000."
        ),
        is_success=True,
    )
    organizer_page = FetchedPage(
        url="https://hft.excelmec.org/",
        text=(
            "Hack For Tomorrow 2026 by Govt. Model Engineering College. "
            "Where: Kochi / Ernakulam, Kerala, India. "
            "Free registration. Total Prize Pool: ₹1,00,000."
        ),
        is_success=True,
    )
    opp = ExtractedOpportunity(
        title="Hack For Tomorrow 2026",
        official_source_url="https://hft2026.devfolio.co/overview",
    )
    enrich_opportunity_from_page(opp, devfolio_page)
    assert opp.location == "Kochi / Ernakulam, Kerala, India"
    assert opp.participation_mode == "Offline"
    assert opp.participation_fee == "Free"
    assert opp.prize_pool == "INR 50,000"

    # Merge second official organizer source with different prize amount -> CONFLICTING_EVIDENCE
    enrich_opportunity_from_page(opp, organizer_page)
    assert opp.field_evidence["prize_pool"].status == FieldVerificationStatus.CONFLICTING_EVIDENCE.value
    assert "INR 50,000" in opp.prize_pool
    assert "INR 1,00,000" in opp.prize_pool


def test_promptwaves_deterministic_extraction():
    """promptwaves: Online | Location Online | Prize pool INR 40,000 | Fee Free."""
    page = FetchedPage(
        url="https://promptwaves.devfolio.co/",
        text=(
            "promptwaves Online hackathon. ₹40,000 Available in Prizes. "
            "Free entry. Registration deadline: Dec 20, 2026."
        ),
        is_success=True,
    )
    opp = ExtractedOpportunity(
        title="promptwaves",
        official_source_url="https://promptwaves.devfolio.co/",
    )
    enrich_opportunity_from_page(opp, page)
    assert opp.participation_mode == "Online"
    assert opp.location == "Online"
    assert opp.prize_pool == "INR 40,000"
    assert opp.participation_fee == "Free"
    assert opp.registration_deadline == "2026-12-20"


def test_never_infer_location_from_organizer_institution_name():
    """Do not assume offline location from organizer's institution name."""
    page = FetchedPage(
        url="https://example.devfolio.co/overview",
        text="Campus Hack 2026. Organized by IIT Delhi. Mode: Offline. Free registration.",
        is_success=True,
    )
    opp = ExtractedOpportunity(title="Campus Hack 2026", official_source_url=page.url)
    enrich_opportunity_from_page(opp, page)
    assert opp.participation_mode == "Offline"
    assert opp.location == "Unknown"
    assert opp.field_evidence["location"].status == FieldVerificationStatus.NOT_DISCLOSED.value


# ---------------------------------------------------------------------------
# 2. Groq Operation A (browser_search) & Operation B (structured extraction)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_groq_browser_search_and_structured_extraction_are_separate_operations():
    settings = Settings(
        groq_api_key="gsk_test_key",
        groq_browser_search_enabled=True,
        groq_browser_search_model="openai/gpt-oss-20b",
        groq_structured_extraction_model="openai/gpt-oss-20b",
    )
    provider = GroqProvider(settings=settings, circuit_breaker=AICircuitBreaker())
    captured_payloads = []

    async def fake_post(payload):
        captured_payloads.append(payload)
        if "tools" in payload:
            return {
                "choices": [
                    {
                        "message": {
                            "content": "Official page https://abhyudaya.devfolio.co/overview says Happening: Challakere Rural, India. Fee: Free.",
                            "executed_tools": [{"output": "Visited https://abhyudaya.devfolio.co/overview"}],
                        }
                    }
                ]
            }
        return {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "items": [
                                    {
                                        "title": "ABHYUDAYA 2026",
                                        "official_source_url": "https://abhyudaya.devfolio.co/overview",
                                        "location": {
                                            "value": "Challakere Rural, India",
                                            "source_url": "https://abhyudaya.devfolio.co/overview",
                                            "evidence_excerpt": "Happening: Challakere Rural, India",
                                            "is_secondary_source": False,
                                        },
                                        "participation_mode": None,
                                        "prize_pool": None,
                                        "participation_fee": {
                                            "value": "Free",
                                            "source_url": "https://abhyudaya.devfolio.co/overview",
                                            "evidence_excerpt": "Fee: Free",
                                            "is_secondary_source": False,
                                        },
                                        "registration_deadline": None,
                                        "event_date": None,
                                        "event_end_date": None,
                                        "eligibility": None,
                                        "team_size_restrictions": None,
                                        "organizer": None,
                                        "ppo_or_internship": None,
                                    }
                                ]
                            }
                        )
                    }
                }
            ]
        }

    provider._post_chat_completion = fake_post  # type: ignore[method-assign]

    batch = [{"title": "ABHYUDAYA 2026", "official_source_url": "https://abhyudaya.devfolio.co/overview", "missing_fields": ["location", "participation_fee"]}]
    disc = await provider.browser_search(batch)
    assert "Challakere Rural, India" in disc.content
    assert "https://abhyudaya.devfolio.co/overview" in disc.accessed_urls

    structured = await provider.extract_structured_metadata(disc.content, batch)
    assert len(structured.items) == 1
    assert structured.items[0].location.value == "Challakere Rural, India"
    assert structured.items[0].prize_pool is None

    # Verify Operation A used browser_search WITHOUT response_format, and Operation B used json_schema WITHOUT tools
    assert len(captured_payloads) == 2
    assert captured_payloads[0]["tools"] == [{"type": "browser_search"}]
    assert "response_format" not in captured_payloads[0]
    assert captured_payloads[1]["response_format"]["type"] == "json_schema"
    assert "tools" not in captured_payloads[1]


# ---------------------------------------------------------------------------
# 3. Groq Unavailable Fallback, Bounded Limits, 403 Handling & No Hallucinations
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_groq_unavailable_preserves_deterministic_results():
    settings = Settings(groq_api_key=None, groq_browser_search_enabled=True)
    enricher = MetadataEnricher(settings=settings, fetcher=None)
    opp = Opportunity(title="Det Hack", official_source_url="https://det.devfolio.co/", participation_mode="Online", location="Online")
    ctx = RequestContext(user_id=1, chat_id=1, category="hackathons")

    s_calls, e_calls = await enricher.enrich_opportunities([opp], ctx, remaining_budget_seconds=10.0)
    assert (s_calls, e_calls) == (0, 0)
    assert opp.title == "Det Hack"
    assert opp.location == "Online"


@pytest.mark.asyncio
async def test_bounded_usage_no_duplicate_enrichment_and_no_hallucinations():
    settings = Settings(
        groq_api_key="gsk_test",
        groq_browser_search_enabled=True,
        groq_max_browser_search_calls_per_job=2,
        groq_max_enrichment_items_per_job=5,
    )
    mock_groq = MagicMock(spec=GroqProvider)
    mock_groq.is_configured.return_value = True
    mock_groq.circuit_breaker = AICircuitBreaker()
    mock_groq.browser_search = AsyncMock(
        return_value=GroqBrowserDiscoveryResult(
            content="Event 0 location is Bengaluru, India.",
            accessed_urls=["https://e0.devfolio.co/overview"],
            search_snippets_only=False,
        )
    )
    mock_groq.extract_structured_metadata = AsyncMock(
        return_value=GroqEnrichmentBatch(
            items=[
                GroqEnrichedOpportunity(
                    title="Event 0",
                    official_source_url="https://e0.devfolio.co/overview",
                    location=GroqEnrichedField(
                        value="Bengaluru, India",
                        source_url="https://e0.devfolio.co/overview",
                        evidence_excerpt="Event 0 location is Bengaluru, India.",
                    ),
                    # Hallucinated prize not in discovery_text -> must be stripped by EvidenceValidator!
                    prize_pool=GroqEnrichedField(
                        value="$999,999",
                        source_url="https://e0.devfolio.co/overview",
                        evidence_excerpt="hallucinated",
                    ),
                )
            ]
        )
    )

    # Valid claims need an application-owned fetch receipt, not a tool URL list.
    fetcher = MagicMock()
    fetcher.fetch = AsyncMock(return_value=FetchedPage(
        url="https://e0.devfolio.co/overview", status_code=200,
        text="Event 0 location is Bengaluru, India.", is_success=True))
    enricher = MetadataEnricher(settings=settings, fetcher=fetcher, groq_provider=mock_groq)

    # 7 opportunities: only 5 eligible; Event 0 has missing location & prize
    opps = [
        Opportunity(
            title=f"Event {i}",
            official_source_url=f"https://e{i}.devfolio.co/overview",
            participation_mode="Offline",
            participation_fee="Free",
            registration_deadline="2099-12-31",
            field_evidence={
                "participation_mode": make_field_evidence("Offline", f"https://e{i}.devfolio.co/", "Offline", "det"),
                "participation_fee": make_field_evidence("Free", f"https://e{i}.devfolio.co/", "Free", "det"),
                "registration_deadline": make_field_evidence("2099-12-31", f"https://e{i}.devfolio.co/", "2099-12-31", "det"),
            },
        )
        for i in range(7)
    ]
    ctx = RequestContext(user_id=1, chat_id=1, category="hackathons")
    s_calls, e_calls = await enricher.enrich_opportunities(opps, ctx, remaining_budget_seconds=15.0)
    assert s_calls <= 2
    assert e_calls <= 2
    assert opps[0].location == "Bengaluru, India"
    assert opps[0].prize_pool == "Unknown"  # Hallucinated $999,999 stripped!


def test_groq_claim_requires_accessed_url_title_excerpt_and_field_grounding():
    settings = Settings()
    enricher = MetadataEnricher(settings=settings, fetcher=None)
    source_url = "https://example.devfolio.co/overview"
    opp = Opportunity(title="Example Hack", official_source_url=source_url)
    payload = GroqEnrichedOpportunity(
        title="Example Hack",
        official_source_url=source_url,
        location=GroqEnrichedField(
            value="Online",
            source_url=source_url,
            evidence_excerpt="Example Hack location is Online.",
        ),
    )

    enricher._apply_groq_results(
        [payload], "Example Hack location is Online.", [], False,
        {opp.title.lower(): opp}, {source_url.lower(): opp},
    )
    assert opp.location == "Unknown"
    assert "location" not in opp.field_evidence

    enricher._apply_groq_results(
        [payload], "Example Hack location is Online.", [source_url], False,
        {opp.title.lower(): opp}, {source_url.lower(): opp},
        documents={source_url: "Example Hack location is Online."},
    )
    assert opp.location == "Online"
    assert opp.field_evidence["location"].status == FieldVerificationStatus.VERIFIED_VALUE.value


def test_groq_unverified_conflict_cannot_replace_trusted_value():
    settings = Settings()
    enricher = MetadataEnricher(settings=settings, fetcher=None)
    source_url = "https://example.devfolio.co/overview"
    opp = Opportunity(
        title="Example Hack",
        official_source_url=source_url,
        location="Bengaluru",
        field_evidence={
            "location": make_field_evidence(
                "Bengaluru", source_url, "Example Hack location is Bengaluru.", "deterministic_html",
                status=FieldVerificationStatus.VERIFIED_VALUE.value,
            )
        },
    )
    payload = GroqEnrichedOpportunity(
        title="Example Hack",
        location=GroqEnrichedField(
            value="Delhi", source_url=source_url,
            evidence_excerpt="Example Hack location is Delhi.",
        ),
    )

    enricher._apply_groq_results(
        [payload], "Example Hack location is Delhi.", [], False,
        {opp.title.lower(): opp}, {source_url.lower(): opp},
    )
    assert opp.location == "Bengaluru"
    assert opp.field_evidence["location"].status == FieldVerificationStatus.VERIFIED_VALUE.value


@pytest.mark.asyncio
async def test_http_403_marks_source_blocked_and_groq_does_not_claim_access():
    settings = Settings(groq_api_key="gsk_test", groq_browser_search_enabled=True)
    mock_fetcher = MagicMock()
    mock_fetcher.fetch = AsyncMock(
        return_value=FetchedPage(
            url="https://blocked.devfolio.co/overview",
            status_code=403,
            is_success=False,
            error_code="HTTP_403_FORBIDDEN",
        )
    )
    mock_groq = MagicMock(spec=GroqProvider)
    mock_groq.is_configured.return_value = True
    mock_groq.circuit_breaker = AICircuitBreaker()
    # Suppose Groq returned snippet-only without actually accessing the blocked URL
    mock_groq.browser_search = AsyncMock(
        return_value=GroqBrowserDiscoveryResult(
            content="Blocked page snippet",
            accessed_urls=[],
            search_snippets_only=True,
        )
    )
    mock_groq.extract_structured_metadata = AsyncMock(return_value=GroqEnrichmentBatch())

    enricher = MetadataEnricher(settings=settings, fetcher=mock_fetcher, groq_provider=mock_groq)
    opp = Opportunity(title="Blocked Hack", official_source_url="https://blocked.devfolio.co/")
    ctx = RequestContext(user_id=1, chat_id=1, category="hackathons")

    await enricher.enrich_opportunities([opp], ctx, remaining_budget_seconds=15.0)
    assert opp.field_evidence["location"].status == FieldVerificationStatus.SOURCE_BLOCKED.value
    assert opp.location == "Unknown"


@pytest.mark.asyncio
async def test_cancellation_propagates_without_retry():
    settings = Settings(groq_api_key="gsk_test", groq_browser_search_enabled=True)
    mock_groq = MagicMock(spec=GroqProvider)
    mock_groq.is_configured.return_value = True
    mock_groq.circuit_breaker = AICircuitBreaker()
    mock_groq.browser_search = AsyncMock(side_effect=asyncio.CancelledError())

    enricher = MetadataEnricher(settings=settings, fetcher=None, groq_provider=mock_groq)
    opp = Opportunity(title="Cancel Hack", official_source_url="https://cancel.devfolio.co/")
    ctx = RequestContext(user_id=1, chat_id=1, category="hackathons")

    with pytest.raises(asyncio.CancelledError):
        await enricher.enrich_opportunities([opp], ctx, remaining_budget_seconds=15.0)
    assert mock_groq.browser_search.call_count == 1


# ---------------------------------------------------------------------------
# 4. Telegram Formatter & Settings
# ---------------------------------------------------------------------------


def test_telegram_formatter_distinguishes_not_disclosed_not_verified_and_hides_ppo():
    item_hackathon = OpportunityItem(
        title="ABHYUDAYA 2026",
        url="https://abhyudaya.devfolio.co/overview",
        category="hackathons",
        mode="Offline",
        location="Challakere Rural, India",
        prize_pool="Unknown",
        registration_deadline="2099-12-08",
        is_verified_open=True,
        participation_fee="Free",
        ppo_or_internship="Unknown",
        field_evidence={
            "prize_pool": FieldEvidence(status=FieldVerificationStatus.NOT_DISCLOSED.value),
        },
    )
    card = format_opportunity_card(item_hackathon, index=1)
    assert "Challakere Rural, India" in card
    assert "Not disclosed" in card
    assert "Unknown" not in card
    assert "PPO/Internship" not in card

    item_blocked = OpportunityItem(
        title="Blocked Event",
        url="https://blocked.example.com/",
        category="hackathons",
        mode="Unknown",
        location="Unknown",
        prize_pool="Unknown",
        registration_deadline="Unknown",
        participation_fee="Unknown",
        field_evidence={
            "location": FieldEvidence(status=FieldVerificationStatus.SOURCE_BLOCKED.value),
        },
    )
    card_blocked = format_opportunity_card(item_blocked, index=2)
    assert "Not verified" in card_blocked
    assert "Unknown" not in card_blocked


def test_telegram_formatter_does_not_show_values_with_conflicting_provenance():
    item = OpportunityItem(
        title="Conflicted Hackathon", url="https://example.com/event", category="hackathons",
        mode="Online", prize_pool="$100", registration_deadline="Unknown",
        field_evidence={
            "prize_pool": FieldEvidence(value="$100 vs $500", status=FieldVerificationStatus.CONFLICTING_EVIDENCE.value),
        },
    )

    card = format_opportunity_card(item, index=1)

    assert "Conflicting sources" in card
    assert "$100" not in card


def test_groq_settings_loading_and_secret_masking(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_super_secret_123456")
    monkeypatch.setenv("GROQ_BROWSER_SEARCH_ENABLED", "true")
    monkeypatch.setenv("GROQ_MAX_BROWSER_SEARCH_CALLS_PER_JOB", "2")
    monkeypatch.setenv("GROQ_MAX_ENRICHMENT_ITEMS_PER_JOB", "5")
    monkeypatch.setenv("GROQ_REQUEST_TIMEOUT_SECONDS", "20")

    settings = load_settings_from_env()
    assert settings.groq_api_key == "gsk_super_secret_123456"
    assert settings.groq_browser_search_enabled is True
    assert settings.groq_max_browser_search_calls_per_job == 2
    assert settings.groq_max_enrichment_items_per_job == 5
    assert settings.groq_request_timeout_seconds == 20
    assert "gsk_super_secret" not in repr(settings)
    assert "[REDACTED]" in repr(settings)
