import pytest

from app.ai.schemas.opportunity_output import ExtractedOpportunity
from app.ai.providers.groq import GroqEnrichedOpportunity, GroqEnrichedField
from app.opportunities.schemas import Opportunity
from app.research.enrichment import MetadataEnricher
from app.research.extractors.base import make_field_evidence

CATEGORIES = ("hackathons", "competitions", "ideathons", "grants", "startup_opportunities", "internships_ppo")
URL = "https://fixtures.example/event"
TEXT = "Fixture Event: location Online. Registration deadline: 2099-12-30. Prize pool: $1000 USD."


@pytest.mark.parametrize("category", CATEGORIES)
@pytest.mark.parametrize("provider", ("groq", "gemini"))
def test_both_providers_share_grounding_across_categories(category, provider):
    enricher = MetadataEnricher()
    target = ExtractedOpportunity(title="Fixture Event", category=category, official_source_url=URL)
    if provider == "gemini":
        proposal = ExtractedOpportunity(title="Fixture Event", category=category, official_source_url=URL,
                                       location="Online", prize_pool="$999999", evidence_snippet=TEXT)
    else:
        proposal = GroqEnrichedOpportunity(title="Fixture Event", official_source_url=URL,
            location=GroqEnrichedField(value="Online", source_url=URL, evidence_excerpt=TEXT),
            prize_pool=GroqEnrichedField(value="$999999", source_url=URL, evidence_excerpt=TEXT))
    assert enricher._apply_provider_claims(target, proposal, provider, {URL: TEXT}) == 1
    assert target.location == "Online" and target.prize_pool == "Unknown"
    assert target.field_evidence["location"].extraction_method == f"{provider}_structured_enrichment"
    assert target.category == category


def test_claimed_access_list_is_not_an_access_receipt():
    enricher = MetadataEnricher()
    target = Opportunity(title="Fixture Event", official_source_url=URL)
    proposal = GroqEnrichedOpportunity(title=target.title, official_source_url=URL,
            location=GroqEnrichedField(value="Online", source_url=URL, evidence_excerpt=TEXT))
    enricher._apply_groq_results([proposal], TEXT, [URL], False, {target.title.lower(): target}, {URL: target})
    assert target.location == "Unknown" and not target.field_evidence


def test_verified_conflict_cannot_overwrite_trusted_value():
    enricher = MetadataEnricher()
    target = Opportunity(title="Fixture Event", official_source_url=URL, location="London",
                         field_evidence={"location": make_field_evidence("London", URL, "Fixture Event location London.", "deterministic")})
    proposal = GroqEnrichedOpportunity(title=target.title, official_source_url=URL,
            location=GroqEnrichedField(value="Online", source_url=URL, evidence_excerpt=TEXT))
    enricher._apply_provider_claims(target, proposal, "groq", {URL: TEXT})
    assert target.location == "London"
    assert target.field_evidence["location"].status == "CONFLICTING_EVIDENCE"
