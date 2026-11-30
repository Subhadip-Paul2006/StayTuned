"""Unit tests for AI EvidenceValidator (OS-003)."""

from app.ai.schemas.opportunity_output import ExtractedOpportunity
from app.ai.validators.evidence_validator import EvidenceValidator


def test_validator_grounding():
    validator = EvidenceValidator()
    source = (
        "Join the CyberBuild Hackathon 2026! Win from a $50000 prize pool. "
        "Registration closes on 2026-12-01. Mode is Online."
    )

    opp = ExtractedOpportunity(
        title="CyberBuild Hackathon 2026",
        category="hackathons",
        prize_pool="$50000",
        registration_deadline="2026-12-01",
        participation_mode="Online",
    )

    validated = validator.validate_opportunity(opp, source)
    assert validated.prize_pool == "$50000"
    assert validated.registration_deadline == "2026-12-01"
    assert validated.participation_mode == "Online"


def test_validator_strips_hallucinated_facts():
    validator = EvidenceValidator()
    # Source text mentions nothing about prize money or dates
    source = "Join the Python Codefest! Learn and build together."

    opp = ExtractedOpportunity(
        title="Python Codefest",
        category="hackathons",
        prize_pool="$1,000,000",  # Hallucinated
        registration_deadline="2026-05-15",  # Hallucinated
        participation_fee="",
    )

    validated = validator.validate_opportunity(opp, source)
    assert validated.prize_pool == "Unknown"
    assert validated.registration_deadline == "Unknown"
    assert validated.participation_fee == "Unknown"


def test_category_normalization():
    validator = EvidenceValidator()
    opp = ExtractedOpportunity(title="Demo Event", category="unsupported_category_name")
    validated = validator.validate_opportunity(opp, "Demo Event text")
    assert validated.category == "hackathons"
