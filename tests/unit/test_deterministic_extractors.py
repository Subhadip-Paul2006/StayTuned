"""Fixture-based unit tests for deterministic source extractors (OS-014)."""

from __future__ import annotations

import json

from app.ai.validators.evidence_validator import EvidenceValidator
from app.freshness.checker import FreshnessChecker
from app.opportunities.enums import FreshnessStatus
from app.opportunities.schemas import Opportunity
from app.research.browser import FetchedPage
from app.research.extractors import (
    DeterministicExtractorRegistry,
    DevfolioExtractor,
    Hack2SkillExtractor,
    HackIndiaExtractor,
    SchemaOrgEventExtractor,
    UKRIInnovateUKExtractor,
    UnstopExtractor,
)
from app.sources.registry import SourceConfig


def _make_source(
    source_id: str,
    url: str,
    category: str = "hackathons",
    geography: str = "India",
    authority_level: str = "official_platform",
) -> SourceConfig:
    return SourceConfig(
        id=source_id,
        name=source_id.title(),
        category=category,
        url=url,
        geographic_coverage=geography,
        authority_level=authority_level,
    )


def test_devfolio_extractor_success_missing_fields_and_closed_events():
    payload = {
        "props": {
            "pageProps": {
                "dehydratedState": {
                    "queries": [
                        {
                            "queryKey": "fetchAllHackathonTypes",
                            "state": {
                                "data": {
                                    "open_hackathons": [
                                        {
                                            "slug": "ai-builders-2026",
                                            "name": "AI Builders 2026",
                                            "starts_at": "2026-12-20T09:00:00+00:00",
                                            "is_online": True,
                                            "timezone": "Asia/Calcutta",
                                            "themes": [{"theme": {"name": "AI"}}],
                                            "settings": {
                                                "reg_starts_at": "2026-11-01T00:00:00+00:00",
                                                "reg_ends_at": "2099-12-15T18:29:00+00:00",
                                            },
                                        },
                                        # Duplicate slug should be skipped
                                        {
                                            "slug": "ai-builders-2026",
                                            "name": "AI Builders 2026 Duplicate",
                                            "is_online": True,
                                        },
                                    ],
                                    "past_hackathons": [
                                        {
                                            "slug": "winter-hack-2024",
                                            "name": "Winter Hack 2024",
                                            "starts_at": "2024-01-10T09:00:00+00:00",
                                            "is_online": False,
                                            "settings": {"reg_ends_at": "2024-01-05T00:00:00+00:00"},
                                        }
                                    ],
                                    "upcoming_hackathons": [
                                        {
                                            "slug": "future-hack-2099",
                                            "name": "Future Hack 2099",
                                            "is_online": None,
                                            "settings": {},
                                        }
                                    ],
                                }
                            },
                        }
                    ]
                }
            }
        }
    }
    html = f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(payload)}</script></html>'
    src = _make_source("devfolio", "https://devfolio.co/hackathons", geography="Global")
    page = FetchedPage(url=src.url, text="Devfolio Hackathons 2026", raw_html=html)

    items = DevfolioExtractor().extract(src, page)
    assert len(items) == 3

    open_item = items[0]
    assert open_item.title == "AI Builders 2026"
    assert open_item.official_source_url == "https://ai-builders-2026.devfolio.co/"
    assert open_item.participation_mode == "Online"
    assert open_item.registration_deadline == "2099-12-15"
    assert open_item.timezone_info == "Asia/Calcutta"

    upcoming_item = items[1]
    assert upcoming_item.participation_mode == "Unknown"
    assert upcoming_item.registration_deadline == "Unknown"
    assert upcoming_item.timezone_info == "Unknown"
    checker = FreshnessChecker()
    opp_missing = Opportunity(
        title=upcoming_item.title,
        registration_deadline=upcoming_item.registration_deadline,
        evidence_summary=upcoming_item.evidence_snippet,
    )
    assert checker.evaluate_opportunity(opp_missing).freshness_status == FreshnessStatus.UNKNOWN_STATUS

    past_item = items[2]
    assert past_item.participation_mode == "Offline"
    opp_past = Opportunity(
        title=past_item.title,
        registration_deadline=past_item.registration_deadline,
        evidence_summary=past_item.evidence_snippet,
    )
    assert checker.evaluate_opportunity(opp_past).freshness_status == FreshnessStatus.EXPIRED


def test_hackindia_extractor_relative_urls_and_dates():
    html = """
    <html><body>
      <a href="/2026/agentverse-26">Live now · ends Dec 5 AgentVerse 26 Virtual · Oct 30 – Dec 5, 2026</a>
      <a href="/2026/agentverse-26">Duplicate link</a>
      <a href="/hackathons">All hackathons</a>
      <a href="javascript:alert(1)">Unsafe</a>
    </body></html>
    """
    src = _make_source("hackindia", "https://hackindia.org/")
    page = FetchedPage(url=src.url, text="HackIndia AgentVerse 26", raw_html=html)

    items = HackIndiaExtractor().extract(src, page)
    assert len(items) == 1
    item = items[0]
    assert item.title == "AgentVerse 26"
    assert item.official_source_url == "https://hackindia.org/2026/agentverse-26"
    assert item.participation_mode == "Online"
    assert item.registration_deadline == "2026-12-05"
    assert item.event_date == "2026-10-30"
    assert "registration open" in item.evidence_snippet.lower()


def test_unstop_extractor_cards_ppo_fee_and_closed():
    html = """
    <html><body>
      <a href="/hackathons/clone-hackathon-1838869">
        Clone Hackathon haX 1 - 3 Members Online Prizes worth 1,80,000 Pre-Placement Interviews Posted Dec 1, 2026 12 days left
      </a>
      <a href="/hackathons/paid-closed-1831394">
        Paid Closed Hack IIT 299 Fee 2 - 4 Members Offline Registration closed
      </a>
    </body></html>
    """
    src = _make_source("unstop", "https://unstop.com/hackathons")
    page = FetchedPage(url=src.url, text="Unstop Hackathons", raw_html=html)

    items = UnstopExtractor().extract(src, page)
    assert len(items) == 2

    open_item = items[0]
    assert open_item.official_source_url == "https://unstop.com/hackathons/clone-hackathon-1838869"
    assert open_item.participation_mode == "Online"
    assert open_item.team_size_restrictions == "1 - 3 Members"
    assert open_item.prize_pool == "1,80,000"
    assert open_item.ppo_or_internship == "Yes"
    assert open_item.participation_fee == "Unknown"
    assert open_item.registration_deadline != "Unknown"

    closed_item = items[1]
    assert closed_item.participation_fee == "Paid"
    assert closed_item.participation_mode == "Offline"
    assert closed_item.registration_deadline == "Unknown"
    assert "registration closed" in closed_item.evidence_snippet.lower()


def test_hack2skill_extractor_open_and_closed_cards():
    html = """
    <html><body>
      <div class="event-card">
        <div>Build with Google Gemini</div>
        <div>FREE | VIRTUAL</div>
        <div>Registration Ends on Thu Dec 03 2099</div>
        <a href="/event/buildwithgemini">Register Now</a>
      </div>
      <div class="event-card">
        <div>Build 2024</div>
        <div>FREE | HYBRID</div>
        <div>Registration Ends on Mon Nov 30 2024</div>
        <a href="https://hack2skill.com/event/build2024">Registration closed</a>
      </div>
    </body></html>
    """
    src = _make_source("hack2skill", "https://hack2skill.com/")
    page = FetchedPage(url=src.url, text="Hack2Skill events", raw_html=html)

    items = Hack2SkillExtractor().extract(src, page)
    assert len(items) == 2

    assert items[0].title == "Build with Google Gemini"
    assert items[0].official_source_url == "https://hack2skill.com/event/buildwithgemini"
    assert items[0].participation_mode == "Online"
    assert items[0].participation_fee == "Free"
    assert items[0].registration_deadline == "2099-12-03"

    assert items[1].title == "Build 2024"
    assert items[1].participation_mode == "Hybrid"
    assert items[1].registration_deadline == "2024-11-30"
    assert "registration closed" in items[1].evidence_snippet.lower()


def test_ukri_innovate_uk_extractor_grants_and_freshness():
    html = """
    <html><body><ul>
      <li>
        <h2><a href="/competition/2627/overview/45b67f8e">Engineering Biology Fund</a></h2>
        <p>Apply for a share of up to £6 million.</p>
        <p>Eligibility UK registered businesses</p>
        <p>Open now Opened: 1 December 2026 Closes: 3 February 2099</p>
      </li>
      <li>
        <a href="/competition/search">Latest funding opportunities</a>
      </li>
    </ul></body></html>
    """
    src = _make_source(
        "ukri_innovate_uk",
        "https://apply-for-innovation-funding.service.gov.uk/competition/search",
        category="grants",
        geography="UK",
        authority_level="official_government",
    )
    page = FetchedPage(url=src.url, text="UKRI funding", raw_html=html)

    items = UKRIInnovateUKExtractor().extract(src, page)
    assert len(items) == 1
    item = items[0]
    assert item.title == "Engineering Biology Fund"
    assert item.category == "grants"
    assert item.grant_amount == "£6 million"
    assert item.registration_start_date == "2026-12-01"
    assert item.registration_deadline == "2099-02-03"
    assert item.official_source_url == (
        "https://apply-for-innovation-funding.service.gov.uk/competition/2627/overview/45b67f8e"
    )


def test_schema_org_json_ld_ssrf_and_sunset_filtering():
    html = """
    <html><head>
      <script type="application/ld+json">
      {
        "@context": "https://schema.org",
        "@graph": [
          {
            "@type": "Event",
            "name": "Valid Schema Hackathon",
            "url": "/events/valid-hack",
            "startDate": "2099-05-01",
            "eventAttendanceMode": "https://schema.org/OnlineEventAttendanceMode",
            "offers": {"price": "0", "validThrough": "2099-04-20"}
          },
          {
            "@type": "Event",
            "name": "SSRF Internal Event",
            "url": "http://127.0.0.1/admin"
          },
          {
            "@type": "Event",
            "name": "Sunset Event",
            "url": "https://challenge.gov/old-challenge"
          }
        ]
      }
      </script>
    </head></html>
    """
    src = _make_source("custom_site", "https://example.org/events", geography="Global")
    page = FetchedPage(url=src.url, text="Valid Schema Hackathon 2099", raw_html=html)

    items = SchemaOrgEventExtractor().extract(src, page)
    urls = [i.official_source_url for i in items]
    assert "https://example.org/events/valid-hack" in urls
    assert not any("127.0.0.1" in u for u in urls)
    assert not any("challenge.gov" in u for u in urls)

    # EvidenceValidator also strips sunset/unsafe URLs
    validated = EvidenceValidator().validate_all(items, source_text=page.raw_html)
    assert validated[0].official_source_url == "https://example.org/events/valid-hack"
    assert validated[0].registration_deadline == "Unknown"


def test_malformed_html_and_no_fabricated_opportunities():
    src = _make_source("devfolio", "https://devfolio.co/hackathons", geography="Global")
    malformed = FetchedPage(
        url=src.url,
        text="Random blog post about coding and hackathons with no actual listings.",
        raw_html='<html><script id="__NEXT_DATA__">{invalid json!!!</script><div><<<broken',
    )
    registry = DeterministicExtractorRegistry()
    assert registry.extract(src, malformed) == []

    plain_page = FetchedPage(
        url="https://example.com/about",
        text="Welcome to our general startup scheme overview and policy framework.",
        raw_html="<html><body><p>Welcome to our general startup scheme overview.</p></body></html>",
    )
    generic_src = _make_source("generic", "https://example.com/about", category="grants")
    assert registry.extract(generic_src, plain_page) == []
