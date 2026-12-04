"""Integration tests for OS-012 Global Source Discovery & Registry Expansion."""

from __future__ import annotations

import ast
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from app.ai.schemas.opportunity_output import ExtractedOpportunity, ExtractionResult
from app.config.settings import Settings
from app.filters.engine import FilterEngine
from app.opportunities.enums import (
    FreshnessStatus,
    SIX_TELEGRAM_CATEGORIES,
    SourceAccessMethod,
    SourceAuthorityLevel,
)
from app.opportunities.schemas import FilterCriteria, Opportunity
from app.research.fetchers import FetchedPage
from app.research.orchestrator import ResearchOrchestrator
from app.runtime.request_context import RequestContext
from app.sources.registry import CAREER_ONLY_SOURCE_IDS, SourceConfig, SourceRegistry


@pytest.mark.asyncio
async def test_category_scoped_fetching_skips_manual_link_only_and_sunset():
    """Orchestrator fetches only fetchable sources per category and never scrapes MANUAL_LINK_ONLY or sunset."""
    registry = SourceRegistry()
    settings = Settings(app_env="test", research_max_concurrent_sources=4)

    for cat in SIX_TELEGRAM_CATEGORIES:
        fetched_urls: list[str] = []

        async def _fake_fetch(url: str) -> FetchedPage:
            fetched_urls.append(url)
            return FetchedPage(
                url=url,
                status_code=200,
                title="Open Opportunity Call",
                text=(
                    f"Sample {cat} Event. Active {cat} hackathon competition grant ideathon startup internship "
                    "applications open until 2099-12-31."
                ),
            )

        mock_fetcher = AsyncMock()
        mock_fetcher.fetch.side_effect = _fake_fetch

        mock_ai = AsyncMock()
        mock_ai.extract_and_validate.side_effect = lambda text, source_url="": ExtractionResult(
            opportunities=[
                ExtractedOpportunity(
                    title=f"Sample {cat} Event",
                    category=cat,
                    registration_deadline="2099-12-31",
                    official_source_url=source_url,
                    evidence_snippet=f"Sample {cat} Event. Applications open until 2099-12-31.",
                )
            ]
        )

        orchestrator = ResearchOrchestrator(
            settings=settings,
            source_registry=registry,
            fetcher=mock_fetcher,
            ai_client=mock_ai,
        )
        ctx = RequestContext(
            platform="telegram",
            category=cat,
            metadata={"ephemeral_trace": "1"},
        )
        response = await orchestrator.execute_research(ctx)

        expected_sources = registry.get_sources_for_request(
            category=cat, fetchable_only=True
        )
        expected_urls = {s.url for s in expected_sources}
        assert set(fetched_urls) == expected_urls
        assert len(fetched_urls) >= 2

        # Never auto-fetch MANUAL_LINK_ONLY (LinkedIn, Wellfound) or sunset (Challenge.gov)
        for forbidden_substr in ("linkedin.com", "wellfound.com", "challenge.gov"):
            assert not any(forbidden_substr in u.lower() for u in fetched_urls)

        assert response.error_message is None
        assert len(response.opportunities) >= 1
        assert ctx.custom_urls == []
        assert ctx.metadata == {}
        assert ctx.temp_dir is None


@pytest.mark.asyncio
async def test_end_to_end_strict_career_isolation():
    """Career-only sources and opportunities must never leak into non-career queries, and vice versa."""
    registry = SourceRegistry()
    settings = Settings(app_env="test", research_max_concurrent_sources=2)

    # 1. Registry + Orchestrator level: non-career categories exclude all career-only source IDs
    for non_career_cat in (
        "hackathons",
        "competitions",
        "grants",
        "ideathons",
        "startup_opportunities",
        "startup_pitching",
    ):
        cat_sources = registry.get_sources_for_request(category=non_career_cat)
        assert not (
            {s.id for s in cat_sources} & CAREER_ONLY_SOURCE_IDS
        ), f"Career source leaked into {non_career_cat}"

    # 2. Orchestrator + FilterEngine end-to-end isolation even if AI misclassifies or mixes results
    mixed_sources = [
        SourceConfig(
            id="devfolio",
            name="Devfolio",
            category="hackathons",
            url="https://devfolio.co/hackathons",
            access_method=SourceAccessMethod.PUBLIC_HTML.value,
        ),
        SourceConfig(
            id="internshala",
            name="Internshala",
            category="internships_ppo",
            url="https://internshala.com/internships/",
            access_method=SourceAccessMethod.PUBLIC_HTML.value,
        ),
    ]

    class _StubRegistry(SourceRegistry):
        def load_catalog(self, force_reload: bool = False):
            return mixed_sources

    mock_fetcher = AsyncMock()
    mock_fetcher.fetch.return_value = FetchedPage(
        url="https://devfolio.co/hackathons",
        status_code=200,
        title="Build Hackathon 2099",
        text="Actual Hackathon. Join our hackathon! Registration open until 2099-10-01.",
    )
    mock_ai = AsyncMock()
    mock_ai.extract_and_validate.return_value = ExtractionResult(
        opportunities=[
            ExtractedOpportunity(
                title="Actual Hackathon",
                category="hackathons",
                registration_deadline="2099-10-01",
                official_source_url="https://devfolio.co/hackathons/actual",
                evidence_snippet="Actual Hackathon. Registration open until 2099-10-01.",
            ),
            ExtractedOpportunity(
                title="Software Engineer Intern (PPO)",
                category="internships_ppo",
                registration_deadline="2099-10-01",
                official_source_url="https://internshala.com/internships/swe",
                evidence_snippet="Software Engineer Intern (PPO). Registration open until 2099-10-01.",
            ),
        ]
    )

    orchestrator = ResearchOrchestrator(
        settings=settings,
        source_registry=_StubRegistry(),
        fetcher=mock_fetcher,
        ai_client=mock_ai,
    )

    hack_resp = await orchestrator.execute_research(
        RequestContext(platform="telegram", category="hackathons")
    )
    assert [o.title for o in hack_resp.opportunities] == ["Actual Hackathon"]

    # 3. Direct FilterEngine check for career vs non-career
    engine = FilterEngine()
    career_opp = Opportunity(
        title="Naukri Graduate Intern",
        category="internships_ppo",
        freshness_status=FreshnessStatus.VERIFIED_OPEN,
    )
    hackathon_opp = Opportunity(
        title="Global Hackathon",
        category="hackathons",
        freshness_status=FreshnessStatus.VERIFIED_OPEN,
    )
    assert engine.apply(
        [career_opp, hackathon_opp],
        FilterCriteria(category="hackathons", verified_only=True),
    ) == [hackathon_opp]
    assert engine.apply(
        [career_opp, hackathon_opp],
        FilterCriteria(category="internships_ppo", verified_only=True),
    ) == [career_opp]


@pytest.mark.asyncio
async def test_challenge_gov_sunset_blocking_in_catalog_and_custom_urls():
    """Challenge.gov and all *.challenge.gov subdomains are blocked in catalog and RequestContext.custom_urls."""
    registry = SourceRegistry()
    sunset_entry = registry.get_source_by_id("challenge_gov")
    assert sunset_entry is not None
    assert sunset_entry.enabled is False
    assert sunset_entry.can_auto_fetch is False
    assert sunset_entry.access_method == SourceAccessMethod.DISABLED_NEEDS_REVIEW.value

    fetched_urls: list[str] = []

    async def _fake_fetch(url: str) -> FetchedPage:
        fetched_urls.append(url)
        return FetchedPage(
            url=url,
            status_code=200,
            title="Valid Open Challenge",
            text="Innovation challenge applications open until 2099-11-15.",
        )

    mock_fetcher = AsyncMock()
    mock_fetcher.fetch.side_effect = _fake_fetch
    mock_ai = AsyncMock()
    mock_ai.extract_and_validate.return_value = ExtractionResult(
        opportunities=[
            ExtractedOpportunity(
                title="Valid Custom Competition",
                category="competitions",
                registration_deadline="2099-11-15",
                official_source_url="https://example.org/valid-challenge",
                evidence_snippet="Applications open until 2099-11-15.",
            )
        ]
    )

    orchestrator = ResearchOrchestrator(
        settings=Settings(app_env="test"),
        source_registry=registry,
        fetcher=mock_fetcher,
        ai_client=mock_ai,
    )
    ctx = RequestContext(
        platform="telegram",
        category="competitions",
        custom_urls=[
            "https://www.challenge.gov/challenges",
            "https://sub.challenge.gov/open-calls",
            "https://example.org/valid-challenge",
        ],
    )
    sources = registry.get_sources_for_request(
        context=ctx, category="competitions", fetchable_only=True
    )
    assert not any("challenge.gov" in s.url.lower() for s in sources)
    assert any(s.url == "https://example.org/valid-challenge" for s in sources)

    await orchestrator.execute_research(ctx)
    assert "https://example.org/valid-challenge" in fetched_urls
    assert not any("challenge.gov" in u.lower() for u in fetched_urls)


@pytest.mark.asyncio
async def test_authority_deduplication_and_standing_scheme_freshness_e2e():
    """End-to-end verification of official-over-aggregator deduplication and standing-scheme/rolling freshness."""
    sources = [
        SourceConfig(
            id="hackathonradar",
            name="Hackathon Radar Aggregator",
            category="hackathons",
            url="https://www.hackathonradar.com/",
            priority=3,
            authority_level=SourceAuthorityLevel.AGGREGATOR.value,
            access_method=SourceAccessMethod.DISCOVERY_ONLY.value,
        ),
        SourceConfig(
            id="ethglobal",
            name="ETHGlobal",
            category="hackathons",
            url="https://ethglobal.com/events",
            priority=1,
            authority_level=SourceAuthorityLevel.OFFICIAL_ORGANISER.value,
            access_method=SourceAccessMethod.PUBLIC_HTML.value,
        ),
        SourceConfig(
            id="dst_nidhi",
            name="DST NIDHI",
            category="hackathons",
            url="https://nidhi.dst.gov.in/",
            priority=1,
            authority_level=SourceAuthorityLevel.OFFICIAL_GOVERNMENT.value,
            access_method=SourceAccessMethod.PUBLIC_HTML.value,
            is_standing_scheme=True,
        ),
    ]

    class _StubRegistry(SourceRegistry):
        def load_all_sources(self, force_reload=False):
            # Policy and selection use the same explicitly controlled catalog.
            return list(sources)
        def get_sources_for_request(self, context=None, category=None, fetchable_only=False, include_manual_links=True):
            return list(sources)

    async def _fake_fetch(url: str) -> FetchedPage:
        if "hackathonradar" in url:
            return FetchedPage(
                url=url,
                status_code=200,
                title="ETHGlobal Bangkok Listing",
                text="ETHGlobal Bangkok. Hackathon event registration open until 2099-09-01.",
            )
        if "ethglobal" in url:
            return FetchedPage(
                url=url,
                status_code=200,
                title="ETHGlobal Bangkok Official",
                text="ETHGlobal Bangkok. Official hackathon prize pool $750,000, registration open until 2099-09-01. ETHGlobal Rolling Fellowship applications accepted on a rolling basis.",
            )
        return FetchedPage(
            url=url,
            status_code=200,
            title="DST NIDHI Overview",
            text="About the scheme: NIDHI is an ongoing programme supporting prototype development.",
        )

    mock_fetcher = AsyncMock()
    mock_fetcher.fetch.side_effect = _fake_fetch

    async def _fake_extract(text: str, source_url: str = "") -> ExtractionResult:
        if "hackathonradar" in source_url:
            return ExtractionResult(
                opportunities=[
                    ExtractedOpportunity(
                        title="ETHGlobal Bangkok",
                        category="hackathons",
                        prize_pool="Unknown",
                        registration_deadline="2099-09-01",
                        official_source_url="https://www.hackathonradar.com/events/ethglobal-bangkok",
                        evidence_snippet="ETHGlobal Bangkok. Registration open until 2099-09-01.",
                    )
                ]
            )
        if "ethglobal" in source_url:
            return ExtractionResult(
                opportunities=[
                    ExtractedOpportunity(
                        title="ETHGlobal Bangkok",
                        category="hackathons",
                        prize_pool="$750,000",
                        registration_deadline="2099-09-01",
                        official_source_url="https://ethglobal.com/events/bangkok",
                        evidence_snippet="ETHGlobal Bangkok. Prize pool $750,000. Registration open until 2099-09-01.",
                    ),
                    ExtractedOpportunity(
                        title="ETHGlobal Rolling Fellowship",
                        category="hackathons",
                        registration_deadline="Rolling",
                        official_source_url="https://ethglobal.com/fellowship",
                        evidence_snippet="ETHGlobal Rolling Fellowship. Applications accepted on a rolling basis.",
                    ),
                ]
            )
        return ExtractionResult(
            opportunities=[
                ExtractedOpportunity(
                    title="DST NIDHI Standing Overview",
                    category="hackathons",
                    registration_deadline="Unknown",
                    official_source_url="https://nidhi.dst.gov.in/",
                    evidence_snippet="About the scheme: NIDHI is a standing programme.",
                )
            ]
        )

    mock_ai = AsyncMock()
    mock_ai.extract_and_validate.side_effect = _fake_extract

    orchestrator = ResearchOrchestrator(
        settings=Settings(app_env="test"),
        source_registry=_StubRegistry(),
        fetcher=mock_fetcher,
        ai_client=mock_ai,
    )
    resp = await orchestrator.execute_research(
        RequestContext(platform="telegram", category="hackathons")
    )

    titles = [o.title for o in resp.opportunities]
    # Standing scheme without active open call must be excluded when verified_only=True
    assert "DST NIDHI Standing Overview" not in titles
    # Deduplicated ETHGlobal Bangkok + Rolling Fellowship must remain
    assert titles.count("ETHGlobal Bangkok") == 1
    assert "ETHGlobal Rolling Fellowship" in titles

    eth_item = next(o for o in resp.opportunities if o.title == "ETHGlobal Bangkok")
    assert eth_item.url == "https://ethglobal.com/events/bangkok"
    assert eth_item.source_name == "ETHGlobal"
    assert eth_item.prize_pool == "$750,000"


def test_ast_zero_persistence_audit_across_app():
    """AST audit: zero database, ORM, or cloud-persistence imports anywhere under app/."""
    forbidden_modules = {
        "sqlite3",
        "aiosqlite",
        "redis",
        "psycopg2",
        "asyncpg",
        "pymongo",
        "boto3",
        "sqlalchemy",
        "tortoise",
        "peewee",
    }
    app_dir = Path(__file__).resolve().parents[2] / "app"
    py_files = list(app_dir.rglob("*.py"))
    assert len(py_files) > 0

    violations: list[str] = []
    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top_mod = alias.name.split(".")[0].lower()
                    if top_mod in forbidden_modules:
                        violations.append(f"{py_file}: import {alias.name}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                top_mod = node.module.split(".")[0].lower()
                if top_mod in forbidden_modules:
                    violations.append(f"{py_file}: from {node.module} import ...")

    assert not violations, f"Forbidden persistence imports detected: {violations}"
