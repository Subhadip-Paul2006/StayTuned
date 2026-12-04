"""Unit tests for OpportunityDeduplicator (OS-005)."""

from app.opportunities.deduplication import OpportunityDeduplicator
from app.opportunities.schemas import FieldEvidence, Opportunity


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


def test_deduplication_reindexes_url_after_authority_upgrade():
    """Verify seen_by_url indexes the upgraded official URL so a 3rd variant merges cleanly."""
    dedup = OpportunityDeduplicator()
    agg = Opportunity(
        title="AI Hack 2027",
        official_source_url="https://agg.example.com/ai-hack",
        source_authority="aggregator",
    )
    official = Opportunity(
        title="AI Hack 2027",
        official_source_url="https://official.example.com/ai-hack",
        source_authority="official_organiser",
    )
    third_variant = Opportunity(
        title="AI Hack 2027 Official Portal",
        official_source_url="https://official.example.com/ai-hack?utm_source=banner",
        source_authority="official_organiser",
        location="Bengaluru",
    )

    results = dedup.deduplicate([agg, official, third_variant])
    assert len(results) == 1
    assert results[0].official_source_url == "https://official.example.com/ai-hack"
    assert results[0].discovery_source_url == "https://agg.example.com/ai-hack"
    assert results[0].location == "Bengaluru"


def test_deduplication_preserves_conflicting_field_provenance_and_clears_claim():
    title = "Grounded Hackathon 2027"
    aggregator = Opportunity(
        title=title, official_source_url="https://aggregator.example/event",
        source_authority="aggregator", registration_deadline="2027-05-01",
        field_evidence={"registration_deadline": FieldEvidence(
            value="2027-05-01", source_url="https://aggregator.example/event",
            evidence_excerpt=f"{title}. Registration deadline: 2027-05-01.", status="VERIFIED_VALUE",
        )},
    )
    official = Opportunity(
        title=title, official_source_url="https://organizer.example/event",
        source_authority="official_organiser", registration_deadline="2027-06-01",
        evidence_summary=f"{title}. Registration deadline: 2027-06-01.",
        field_evidence={"registration_deadline": FieldEvidence(
            value="2027-06-01", source_url="https://organizer.example/event",
            evidence_excerpt=f"{title}. Registration deadline: 2027-06-01.", status="VERIFIED_VALUE",
        )},
    )

    [merged] = OpportunityDeduplicator().deduplicate([aggregator, official])

    assert merged.registration_deadline == "Unknown"
    assert merged.field_evidence["registration_deadline"].status == "CONFLICTING_EVIDENCE"
    assert "aggregator.example" in merged.field_evidence["registration_deadline"].evidence_excerpt
    assert "organizer.example" in merged.field_evidence["registration_deadline"].evidence_excerpt

    third = Opportunity(
        title=title, official_source_url="https://other.example/event",
        source_authority="official_platform", registration_deadline="2027-07-01",
        field_evidence={"registration_deadline": FieldEvidence(
            value="2027-07-01", source_url="https://other.example/event",
            evidence_excerpt=f"{title}. Registration deadline: 2027-07-01.", status="VERIFIED_VALUE",
        )},
    )
    [merged_again] = OpportunityDeduplicator().deduplicate([merged, third])
    assert merged_again.registration_deadline == "Unknown"
    assert merged_again.field_evidence["registration_deadline"].status == "CONFLICTING_EVIDENCE"
