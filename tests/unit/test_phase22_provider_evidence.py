"""Grounded Gemini enrichment regressions without live providers."""

from app.ai.schemas.opportunity_output import ExtractedOpportunity
from app.config.settings import Settings
from app.opportunities.enums import FieldVerificationStatus
from app.opportunities.schemas import FieldEvidence
from app.research.enrichment import MetadataEnricher


SOURCE_URL = "https://example.com/events"
EVENT_URL = "https://example.com/events/alpha"
EXCERPT = "Alpha Hackathon: participation mode Online; participation fee Free."


def _item(**changes):
    values = dict(title="Alpha Hackathon", category="hackathons", official_source_url=EVENT_URL,
                  evidence_snippet=EXCERPT, participation_mode="Online", participation_fee="Free")
    values.update(changes)
    return ExtractedOpportunity(**values)


def test_page_grounded_gemini_field_is_applied_with_provenance():
    target = _item(participation_mode="Unknown", participation_fee="Unknown")
    enricher = MetadataEnricher(settings=Settings())
    assert enricher.apply_grounded_page_results([target], [_item()], EXCERPT, SOURCE_URL) == 2
    assert target.participation_mode == "Online"
    assert target.field_evidence["participation_mode"].source_url == SOURCE_URL
    assert target.field_evidence["participation_mode"].status == FieldVerificationStatus.VERIFIED_VALUE.value


def test_fabricated_citation_and_wrong_event_cannot_override():
    target = _item(participation_mode="Unknown", participation_fee="Unknown")
    fake = FieldEvidence(value="Online", source_url="https://unaccessed.example/alpha",
                         evidence_excerpt=EXCERPT, status=FieldVerificationStatus.VERIFIED_VALUE.value)
    proposed = _item(field_evidence={"participation_mode": fake})
    enricher = MetadataEnricher(settings=Settings())
    assert enricher.apply_grounded_page_results([target], [proposed], EXCERPT, SOURCE_URL) == 1
    assert target.participation_mode == "Unknown"
    other = _item(title="Different Hackathon")
    assert enricher.apply_grounded_page_results([target], [other], EXCERPT, SOURCE_URL) == 0


def test_unsupported_excerpt_and_trusted_value_are_preserved():
    target = _item(participation_mode="Offline", participation_fee="Unknown")
    enricher = MetadataEnricher(settings=Settings())
    assert enricher.apply_grounded_page_results([target], [_item()], "unrelated page", SOURCE_URL) == 0
    assert target.participation_mode == "Offline"
    assert enricher.apply_grounded_page_results([target], [_item()], EXCERPT, SOURCE_URL) == 1
    assert target.participation_mode == "Offline"
