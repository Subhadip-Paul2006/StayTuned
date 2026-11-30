"""Unit tests for OpportunityDeduplicator (OS-005)."""

from app.opportunities.deduplication import OpportunityDeduplicator
from app.opportunities.schemas import Opportunity


def test_deduplication_by_url():
    dedup = OpportunityDeduplicator()
    opp1 = Opportunity(
        title="AI Hackathon",
        official_source_url="https://devpost.com/hackathons/ai-hack",
        prize_pool="$10000",
    )
    opp2 = Opportunity(
        title="AI Hackathon 2026",
        official_source_url="https://devpost.com/hackathons/ai-hack?utm_source=twitter",
        prize_pool="Unknown",
        location="San Francisco",
    )

    results = dedup.deduplicate([opp1, opp2])
    assert len(results) == 1
    # Check merged fields
    assert results[0].prize_pool == "$10000"
    assert results[0].location == "San Francisco"


def test_deduplication_by_title():
    dedup = OpportunityDeduplicator()
    opp1 = Opportunity(title="National Startup Pitch", prize_pool="Unknown")
    opp2 = Opportunity(title="national startup pitch", prize_pool="$50000")

    results = dedup.deduplicate([opp1, opp2])
    assert len(results) == 1
    assert results[0].prize_pool == "$50000"
