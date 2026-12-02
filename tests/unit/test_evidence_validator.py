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


def test_validator_grounds_comma_formatted_currency_and_grants():
    validator = EvidenceValidator()
    source = (
        "Global DeepTech Challenge offers a $50,000 USD prize pool including $25,000 cash prize. "
        "Selected startups receive a ₹5,00,000 prototype grant."
    )
    opp = ExtractedOpportunity(
        title="Global DeepTech Challenge",
        category="grants",
        prize_pool="$50,000 USD",
        cash_prize="$25,000",
        grant_amount="₹5,00,000",
    )
    validated = validator.validate_opportunity(opp, source)
    assert validated.prize_pool == "$50,000 USD"
    assert validated.cash_prize == "$25,000"
    assert validated.grant_amount == "₹5,00,000"

    hallucinated = ExtractedOpportunity(
        title="Global DeepTech Challenge",
        category="grants",
        cash_prize="$999,000",
        grant_amount="₹99,00,000",
    )
    validated_hallucinated = validator.validate_opportunity(hallucinated, source)
    assert validated_hallucinated.cash_prize == "Unknown"
    assert validated_hallucinated.grant_amount == "Unknown"


def test_validator_grounds_start_event_and_rolling_dates():
    validator = EvidenceValidator()
    source = (
        "Applications open 2027-01-15. Event takes place on 2027-03-20. "
        "Cohort admissions are evaluated on a rolling basis."
    )
    opp = ExtractedOpportunity(
        title="Rolling Innovation Sprint",
        category="startup_opportunities",
        registration_start_date="2027-01-15",
        registration_deadline="Rolling",
        event_date="2027-03-20",
    )
    validated = validator.validate_opportunity(opp, source)
    assert validated.registration_start_date == "2027-01-15"
    assert validated.registration_deadline == "Rolling"
    assert validated.event_date == "2027-03-20"

    ungrounded = ExtractedOpportunity(
        title="Plain Program",
        category="grants",
        registration_start_date="2028-04-01",
        registration_deadline="Rolling",
        event_date="2028-05-01",
    )
    validated_ungrounded = validator.validate_opportunity(
        ungrounded, "Plain Program open for applications."
    )
    assert validated_ungrounded.registration_start_date == "Unknown"
    assert validated_ungrounded.registration_deadline == "Unknown"
    assert validated_ungrounded.event_date == "Unknown"


def test_validator_normalizes_opportunity_subtype():
    validator = EvidenceValidator()
    valid_opp = ExtractedOpportunity(
        title="AI Challenge",
        category="competitions",
        opportunity_subtype="AI ML Competition",
    )
    assert validator.validate_opportunity(valid_opp, "AI Challenge").opportunity_subtype == "ai_ml_competition"

    unknown_opp = ExtractedOpportunity(
        title="Mystery Event",
        category="hackathons",
        opportunity_subtype="made_up_subtype",
    )
    assert validator.validate_opportunity(unknown_opp, "Mystery Event").opportunity_subtype == "Unknown"


def test_validator_blocks_sunset_challenge_gov_and_subdomains():
    validator = EvidenceValidator()
    for blocked_url in (
        "https://challenge.gov/challenges/123",
        "https://www.challenge.gov/challenges",
        "https://api.challenge.gov/v1/list",
    ):
        opp = ExtractedOpportunity(
            title="Federal Challenge",
            category="competitions",
            official_source_url=blocked_url,
        )
        validated = validator.validate_opportunity(opp, "Federal Challenge 2026")
        assert validated.official_source_url == ""

    valid_opp = ExtractedOpportunity(
        title="ETHGlobal Bangkok",
        category="hackathons",
        official_source_url="https://ethglobal.com/events/bangkok",
    )
    assert (
        validator.validate_opportunity(valid_opp, "ETHGlobal Bangkok").official_source_url
        == "https://ethglobal.com/events/bangkok"
    )
