"""Unit tests for SourceRegistry and OS-012 Global Source Expansion (OS-005, OS-012)."""

import yaml
from app.opportunities.enums import (
    FreshnessStatus,
    OpportunityCategory,
    OpportunityFamily,
    OpportunitySubtype,
    SIX_TELEGRAM_CATEGORIES,
    SourceAccessMethod,
    SourceAuthorityLevel,
    get_family_for_category,
    get_family_for_subtype,
    map_subtype_to_telegram_category,
)
from app.opportunities.deduplication import OpportunityDeduplicator
from app.opportunities.schemas import FilterCriteria, Opportunity
from app.filters.engine import FilterEngine
from app.freshness.checker import FreshnessChecker
from app.runtime.request_context import RequestContext
from app.services.source_service import SourceService
from app.sources.registry import CAREER_ONLY_SOURCE_IDS, SourceConfig, SourceRegistry


def test_load_default_sources():
    registry = SourceRegistry()
    all_sources = registry.load_all_sources()
    sources = registry.load_catalog()

    assert len(all_sources) == 49
    assert len(sources) == 48

    categories = {s.category for s in sources}
    for cat in OpportunityCategory:
        assert cat.value in categories, f"Primary category '{cat.value}' missing from enabled catalog"

    summary = SourceService(registry=registry).get_catalog_summary()
    assert summary["discovered_total"] == 49
    assert summary["enabled_total"] == 48
    assert summary["auto_fetchable"] == 41
    assert summary["discovery_only"] == 4
    assert summary["manual_link_only"] == 3
    assert summary["sunset"] == 1
    assert summary["fetchable_including_discovery"] == 45
    assert summary["by_access_method"] == {
        "PUBLIC_HTML": 30,
        "PLAYWRIGHT_PUBLIC": 10,
        "OFFICIAL_API": 1,
        "DISCOVERY_ONLY": 4,
        "MANUAL_LINK_ONLY": 3,
    }


def test_ephemeral_custom_urls_merging(monkeypatch):
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))])
    registry = SourceRegistry()
    ctx = RequestContext(
        custom_urls=["https://custom-hackathon.org/2026", "http://127.0.0.1/bad"]
    )
    sources = registry.get_sources_for_request(context=ctx, category="hackathons")

    # Safe custom URL should be merged
    custom_sources = [s for s in sources if s.url == "https://custom-hackathon.org/2026"]
    assert len(custom_sources) == 1

    # Unsafe SSRF target should NOT be merged
    assert not any(s.url == "http://127.0.0.1/bad" for s in sources)
    assert custom_sources[0].authority_level == SourceAuthorityLevel.AGGREGATOR.value


def test_custom_url_cannot_bypass_manual_host_policy(monkeypatch):
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))])
    registry = SourceRegistry()
    ctx = RequestContext(custom_urls=["https://www.linkedin.com/jobs/"])
    sources = registry.get_sources_for_request(context=ctx, category="internships_ppo")
    assert not any(s.id.startswith("custom_") and "linkedin.com" in s.url for s in sources)


def test_destination_policy_blocks_restricted_subdomains_and_allows_unknown_public_hosts():
    registry = SourceRegistry()

    assert registry.is_url_allowed_for_auto_fetch("https://jobs.linkedin.com/openings") is False
    assert registry.is_url_allowed_for_auto_fetch("https://events.custom-example.org/hackathon") is True
    assert registry.is_url_allowed_for_auto_fetch("https://challenge.gov/challenges") is False


def test_developer_provided_sources_all_present():
    """Verify all 7 developer-provided sources (OS-012 §3) exist in the registry."""
    registry = SourceRegistry()
    catalog_ids = {s.id for s in registry.load_catalog()}

    required_dev_sources = {
        "devfolio",
        "hackculture",
        "hackindia",
        "unstop",
        "hack2skill",
        "naukri",
        "linkedin",
    }
    for req_id in required_dev_sources:
        assert req_id in catalog_ids, f"Developer-provided source '{req_id}' missing from catalog"


def test_approved_international_and_government_sources_present():
    """Verify all approved international hackathons, accelerators, Indian govt, and international govt sources exist."""
    registry = SourceRegistry()
    catalog_ids = {s.id for s in registry.load_catalog()}

    required_dev_sources = {
        "devfolio",
        "hackculture",
        "hackindia",
        "unstop",
        "hack2skill",
        "naukri",
        "linkedin",
    }

    expected_sources = {
        # International hackathons & competitions (§4)
        "devpost",
        "mlh",
        "hackerearth",
        "ethglobal",
        "dorahacks",
        "kaggle",
        "aicrowd",
        "hackclub",
        "hackathonradar",
        "hackathons_fun",
        # International startup pitch, accelerators & incubators (§5)
        "f6s_programs",
        "startup_world_cup",
        "hello_tomorrow",
        "techstars",
        "ycombinator",
        "masschallenge",
        "xprize",
        # Indian government (§6)
        "startup_india",
        "ist_startup_funding",
        "dst_nidhi",
        "aim_gov",
        "idex_challenges",
        "birac_cfp",
        "innovate_india_mygov",
        "meity_startup_hub",
        # International government (§7)
        "usagov_challenges",
        "nasa_challenges",
        "eic_europe",
        "ukri_innovate_uk",
        "startup_sg",
        "australia_business_grants",
        "impact_canada",
        "japan_nedo_dtsu",
        "korea_kstartup",
        "uae_hub71",
        "uae_mbrif",
        # Internships & PPO (§8)
        "naukri",
        "linkedin_jobs",
        "internshala",
        "aicte_internship",
        "niti_aayog_internship",
        "wellfound",
    }
    all_expected = required_dev_sources | expected_sources
    assert len(all_expected) == 48
    missing = all_expected - catalog_ids
    extra = catalog_ids - all_expected
    assert not missing, f"Missing expected OS-012 sources: {missing}"
    assert not extra, f"Unexpected extra enabled sources in catalog: {extra}"


def test_challenge_gov_is_never_active():
    """Challenge.gov was sunset on 30 March 2026 and must never be active in the registry."""
    registry = SourceRegistry()
    for src in registry.load_catalog():
        assert "challenge.gov" not in src.url.lower()
        assert "challenge.gov" not in src.canonical_base_url.lower()

    # Even if injected via custom URL, sunset domain must be rejected
    ctx = RequestContext(custom_urls=["https://www.challenge.gov/challenges"])
    matched = registry.get_sources_for_request(context=ctx, category="competitions")
    assert not any("challenge.gov" in s.url.lower() for s in matched)


def test_no_naukri_or_linkedin_classified_as_hackathons():
    """Naukri and LinkedIn must strictly classify under internships_ppo and never appear in hackathons or pitches."""
    registry = SourceRegistry()

    for career_id in ("naukri", "linkedin", "linkedin_jobs", "internshala", "aicte_internship", "wellfound"):
        src = registry.get_source_by_id(career_id)
        assert src is not None
        assert src.category == "internships_ppo"
        assert src.supported_categories == ["internships_ppo"]

    for non_career_cat in ("hackathons", "competitions", "grants", "ideathons", "startup_opportunities", "startup_pitching"):
        sources = registry.get_sources_for_request(category=non_career_cat)
        source_ids = {s.id for s in sources}
        assert "naukri" not in source_ids
        assert "linkedin" not in source_ids
        assert "linkedin_jobs" not in source_ids


def test_existing_six_telegram_categories_compatibility():
    """All six canonical Telegram categories must resolve valid sources without breaking existing contracts."""
    service = SourceService()
    cat_map = service.get_category_source_map()

    for cat in SIX_TELEGRAM_CATEGORIES:
        assert cat in cat_map
        assert len(cat_map[cat]) >= 3, f"Category '{cat}' should have at least 3 mapped sources"


def test_access_policy_and_manual_only_sources_not_auto_fetched():
    """Sources marked MANUAL_LINK_ONLY or auth_required=True must not be auto-fetched."""
    registry = SourceRegistry()
    linkedin = registry.get_source_by_id("linkedin")
    assert linkedin is not None
    assert linkedin.access_method == SourceAccessMethod.MANUAL_LINK_ONLY.value
    assert linkedin.auth_required is True
    assert linkedin.can_auto_fetch is False

    fetchable_internships = registry.get_sources_for_request(
        category="internships_ppo",
        fetchable_only=True,
    )
    fetchable_ids = {s.id for s in fetchable_internships}
    assert "linkedin" not in fetchable_ids
    assert "linkedin_jobs" not in fetchable_ids
    assert "wellfound" not in fetchable_ids
    assert "internshala" in fetchable_ids
    assert "aicte_internship" in fetchable_ids
    assert "naukri" in fetchable_ids


def test_government_grants_vs_startup_competitions_and_standing_schemes():
    """Standing government schemes without an active call must not be marked OPEN."""
    checker = FreshnessChecker()

    # Standing scheme description with no active call CTA or deadline -> UNKNOWN_STATUS
    standing_scheme = Opportunity(
        title="DST NIDHI PRAYAS Standing Overview",
        category="grants",
        opportunity_subtype=OpportunitySubtype.PROTOTYPE_FUNDING.value,
        is_standing_scheme=True,
        registration_deadline="Unknown",
    )
    evaluated_standing = checker.evaluate_opportunity(
        standing_scheme,
        "About the scheme: NIDHI-PRAYAS is a standing programme supporting prototype development.",
    )
    assert evaluated_standing.freshness_status == FreshnessStatus.UNKNOWN_STATUS
    assert evaluated_standing.is_verified_open is False

    # Active call on a government grant with explicit future deadline -> VERIFIED_OPEN
    active_grant = Opportunity(
        title="BIRAC BIG 26th Call for Proposals",
        category="grants",
        opportunity_subtype=OpportunitySubtype.RESEARCH_FUNDING.value,
        is_standing_scheme=False,
        registration_deadline="2099-11-30",
    )
    evaluated_active = checker.evaluate_opportunity(
        active_grant,
        "BIRAC BIG 26th Call for Proposals. Applications open until 2099-11-30.",
    )
    assert evaluated_active.freshness_status == FreshnessStatus.VERIFIED_OPEN
    assert evaluated_active.is_verified_open is True


def test_rolling_and_upcoming_freshness_classification():
    """FreshnessChecker must distinguish ROLLING and UPCOMING from OPEN, CLOSED, EXPIRED, and UNKNOWN."""
    checker = FreshnessChecker()

    rolling_opp = Opportunity(
        title="Y Combinator Rolling Admissions",
        category="startup_opportunities",
        registration_deadline="Rolling",
    )
    evaluated_rolling = checker.evaluate_opportunity(
        rolling_opp,
        "Y Combinator Rolling Admissions. Applications are evaluated on a rolling basis throughout the year.",
    )
    assert evaluated_rolling.freshness_status == FreshnessStatus.ROLLING
    assert evaluated_rolling.is_verified_open is True

    upcoming_opp = Opportunity(
        title="Global AI Sprint 2027",
        category="hackathons",
        registration_start_date="2099-06-01",
        registration_deadline="Unknown",
    )
    evaluated_upcoming = checker.evaluate_opportunity(
        upcoming_opp,
        "Global AI Sprint 2027. Registration opens soon on 2099-06-01.",
    )
    assert evaluated_upcoming.freshness_status == FreshnessStatus.UPCOMING
    assert evaluated_upcoming.is_verified_open is False


def test_duplicate_opportunities_prefer_official_organiser_over_aggregator():
    """Deduplicator must prefer official organiser URL and metadata when cross-listed on an aggregator."""
    dedup = OpportunityDeduplicator()

    from_aggregator = Opportunity(
        title="ETHGlobal Bangkok Hackathon",
        official_source_url="https://www.hackathonradar.com/events/ethglobal-bangkok",
        source_name="Hackathon Radar Aggregator",
        source_authority=SourceAuthorityLevel.AGGREGATOR.value,
        prize_pool="Unknown",
    )
    from_official = Opportunity(
        title="ETHGlobal Bangkok Hackathon",
        official_source_url="https://ethglobal.com/events/bangkok",
        source_name="ETHGlobal Web3 Hackathons",
        source_authority=SourceAuthorityLevel.OFFICIAL_ORGANISER.value,
        prize_pool="$750,000",
        cash_prize="$750,000",
    )

    merged = dedup.deduplicate([from_aggregator, from_official])
    assert len(merged) == 1
    assert merged[0].official_source_url == "https://ethglobal.com/events/bangkok"
    assert merged[0].source_authority == SourceAuthorityLevel.OFFICIAL_ORGANISER.value
    assert merged[0].prize_pool == "$750,000"
    assert merged[0].discovery_source_url == "https://www.hackathonradar.com/events/ethglobal-bangkok"


def test_opportunity_taxonomy_mapping():
    """Every OpportunitySubtype must map cleanly to an OpportunityFamily and a Telegram category."""
    for subtype in OpportunitySubtype:
        family = get_family_for_subtype(subtype.value)
        assert isinstance(family, OpportunityFamily)
        tg_cat = map_subtype_to_telegram_category(subtype.value)
        assert tg_cat in SIX_TELEGRAM_CATEGORIES


def test_unknown_taxonomy_values_are_not_fabricated_as_hackathons():
    """Unknown deterministic classifications must remain unknown rather than leak categories."""
    assert map_subtype_to_telegram_category("unrecognized-job-type") is None
    assert map_subtype_to_telegram_category("") is None
    assert map_subtype_to_telegram_category("unrecognized-job-type", default="grants") == "grants"
    assert get_family_for_subtype("unrecognized-job-type") is None
    assert get_family_for_subtype("") is None
    assert get_family_for_category("unrecognized-category") is None
    assert get_family_for_category("") is None
    expected_families = {
        "hackathons": OpportunityFamily.HACKATHON,
        "competitions": OpportunityFamily.COMPETITION,
        "grants": OpportunityFamily.GOVERNMENT_OPPORTUNITY,
        "ideathons": OpportunityFamily.COMPETITION,
        "startup_opportunities": OpportunityFamily.STARTUP_OPPORTUNITY,
        "internships_ppo": OpportunityFamily.CAREER_OPPORTUNITY,
    }
    assert {
        category: get_family_for_category(category)
        for category in SIX_TELEGRAM_CATEGORIES
    } == expected_families
