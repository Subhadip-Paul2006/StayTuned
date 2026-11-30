"""Unit tests for AI opportunity schemas (OS-003)."""

from app.ai.schemas.opportunity_output import ExtractedOpportunity, ExtractionResult


def test_extracted_opportunity_defaults():
    opp = ExtractedOpportunity(title="Demo Hackathon 2026")
    assert opp.title == "Demo Hackathon 2026"
    assert opp.category == "hackathons"
    assert opp.participation_mode == "Unknown"
    assert opp.participation_fee == "Unknown"
    assert opp.ppo_or_internship == "Unknown"
    assert opp.prize_pool == "Unknown"
    assert opp.registration_deadline == "Unknown"
    assert opp.official_source_url == ""


def test_extraction_result_parsing():
    data = {
        "opportunities": [
            {
                "title": "Global Pitch Fest",
                "category": "startup_pitching",
                "prize_pool": "$25,000",
                "registration_deadline": "2026-10-01",
            }
        ],
        "reasoning_summary": "Identified 1 pitch competition with prizes.",
    }
    result = ExtractionResult.model_validate(data)
    assert len(result.opportunities) == 1
    assert result.opportunities[0].title == "Global Pitch Fest"
    assert result.opportunities[0].prize_pool == "$25,000"
    assert result.opportunities[0].participation_mode == "Unknown"
