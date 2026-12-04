"""Unit tests for AI EvidenceValidator (OS-003)."""

import pytest

from app.ai.schemas.opportunity_output import ExtractedOpportunity
from app.ai.validators.evidence_validator import EvidenceValidator
from app.opportunities.schemas import FieldEvidence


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
    assert validated.category == "Unknown"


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
        "Rolling Innovation Sprint: Applications open 2027-01-15. Event takes place on 2027-03-20. "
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


def test_same_year_does_not_ground_a_registration_deadline_or_title():
    validator = EvidenceValidator()
    item = ExtractedOpportunity(title="Invented Summit", category="grants", registration_deadline="2099-12-31")
    result = validator.validate_opportunity(item, "Annual programme report 2099. Applications open.")
    assert result.title == "Unknown"
    assert result.registration_deadline == "Unknown"


@pytest.mark.parametrize(
    "category",
    ["hackathons", "competitions", "grants", "ideathons", "startup_opportunities", "internships_ppo"],
)
def test_same_year_wrong_registration_date_stays_unknown_across_categories(category):
    from app.freshness.checker import FreshnessChecker
    from app.opportunities.enums import FreshnessStatus
    from app.opportunities.schemas import Opportunity

    title = f"Wrong Date Guard {category}"
    evidence = f"{title}. Applications close: 2099-11-30."
    item = ExtractedOpportunity(
        title=title,
        category=category,
        registration_deadline="2099-12-31",
        evidence_snippet=evidence,
    )

    validated = EvidenceValidator().validate_opportunity(item, evidence)
    assert validated.title == title
    assert validated.registration_deadline == "Unknown"

    opportunity = Opportunity(
        title=validated.title,
        category=validated.category,
        registration_deadline=validated.registration_deadline,
        evidence_summary=validated.evidence_snippet,
    )
    FreshnessChecker().evaluate_opportunity(opportunity, opportunity.evidence_summary)
    assert opportunity.freshness_status == FreshnessStatus.UNKNOWN_STATUS


def test_unrelated_financial_number_does_not_ground_full_amount():
    validator = EvidenceValidator()
    item = ExtractedOpportunity(title="Summit 2026", prize_pool="$1,200")
    result = validator.validate_opportunity(item, "Summit 2026 has 12 participants and 200 applications.")
    assert result.prize_pool == "Unknown"


def test_event_evidence_snippet_prevents_cross_event_fact_leakage():
    validator = EvidenceValidator()
    source = (
        "Alpha Summit 2026. Applications are being prepared.\n\n"
        "Beta Challenge 2026 offers a $99,000 prize pool. Registration deadline: 2099-12-31."
    )
    item = ExtractedOpportunity(
        title="Alpha Summit 2026",
        category="competitions",
        prize_pool="$99,000",
        registration_deadline="2099-12-31",
        evidence_snippet="Alpha Summit 2026. Applications are being prepared.",
    )

    validated = validator.validate_opportunity(item, source)

    assert validated.title == "Alpha Summit 2026"
    assert validated.prize_pool == "Unknown"
    assert validated.registration_deadline == "Unknown"


def test_validator_carries_only_title_bound_excerpt_forward():
    source = "Other Event. Applications open now.\n\nWanted Event 2027. Registration closes: 2027-12-01."
    item = ExtractedOpportunity(title="Wanted Event 2027", category="competitions")

    result = EvidenceValidator().validate_opportunity(item, source)

    assert result.evidence_snippet == "Wanted Event 2027. Registration closes: 2027-12-01."
    assert "Other Event" not in result.evidence_snippet


def test_field_citation_value_must_match_claim_value():
    excerpt = "Verified Demo 2027. Prize pool: $500."
    item = ExtractedOpportunity(
        title="Verified Demo 2027", category="competitions", prize_pool="$100",
        evidence_snippet=excerpt,
        field_evidence={"prize_pool": FieldEvidence(
            value="$500", source_url="https://example.com/demo", evidence_excerpt=excerpt,
            status="VERIFIED_VALUE",
        )},
    )

    result = EvidenceValidator().validate_opportunity(item, excerpt)

    assert result.prize_pool == "Unknown"


def test_entry_fee_amount_cannot_be_misreported_as_prize_pool():
    excerpt = "Prototype Sprint 2026. Entry fee: $5,000."
    item = ExtractedOpportunity(
        title="Prototype Sprint 2026",
        category="competitions",
        prize_pool="$5,000",
        evidence_snippet=excerpt,
    )

    result = EvidenceValidator().validate_opportunity(item, excerpt)

    assert result.prize_pool == "Unknown"


def test_positive_event_specific_evidence_retains_verified_facts():
    validator = EvidenceValidator()
    excerpt = (
        "BuildGreen Hackathon 2026. Prize pool: $5,000. "
        "Registration deadline: 2026-06-20. Event starts: 2026-07-01."
    )
    item = ExtractedOpportunity(
        title="BuildGreen Hackathon 2026",
        category="hackathons",
        prize_pool="$5,000",
        registration_deadline="2026-06-20",
        event_date="2026-07-01",
        evidence_snippet=excerpt,
    )

    validated = validator.validate_opportunity(item, excerpt)

    assert validated.prize_pool == "$5,000"
    assert validated.registration_deadline == "2026-06-20"
    assert validated.event_date == "2026-07-01"


@pytest.mark.parametrize(
    "category",
    ["hackathons", "competitions", "grants", "ideathons", "startup_opportunities", "internships_ppo"],
)
def test_event_scoped_claim_retention_across_all_categories(category):
    title = f"Evidence Demo for {category}"
    excerpt = f"{title}. Eligible applicants: University students."
    item = ExtractedOpportunity(
        title=title,
        category=category,
        eligibility="University students",
        evidence_snippet=excerpt,
    )

    result = EvidenceValidator().validate_opportunity(item, excerpt)

    assert result.title == title
    assert result.eligibility == "University students"


def test_conflicting_or_uncited_field_evidence_cannot_confirm_claim():
    source = "Green Future Grant 2026 supports university students."
    item = ExtractedOpportunity(
        title="Green Future Grant 2026",
        category="grants",
        eligibility="University students",
        evidence_snippet=source,
        field_evidence={
            "eligibility": FieldEvidence(
                value="University students",
                source_url="https://example.org/grant",
                evidence_excerpt=source,
                status="CONFLICTING_EVIDENCE",
            )
        },
    )

    result = EvidenceValidator().validate_opportunity(item, source)

    assert result.eligibility == "Unknown"
