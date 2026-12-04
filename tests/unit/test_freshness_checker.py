"""Unit tests for FreshnessChecker (OS-005)."""

from app.freshness.checker import FreshnessChecker
from app.opportunities.enums import FreshnessStatus
from app.opportunities.schemas import Opportunity


def test_expired_deadline():
    checker = FreshnessChecker()
    opp = Opportunity(
        title="Old Hackathon",
        registration_deadline="2020-01-01",
        evidence_summary="Old Hackathon registration deadline: 2020-01-01.",
    )
    result = checker.evaluate_opportunity(opp, "Old Hackathon registration deadline: 2020-01-01.")
    assert result.freshness_status == FreshnessStatus.EXPIRED


def test_explicit_closed_text():
    checker = FreshnessChecker()
    opp = Opportunity(
        title="Concluded Event",
        registration_deadline="Unknown",
    )
    evidence = "Concluded Event. Unfortunately, registration closed on Monday."
    result = checker.evaluate_opportunity(opp, evidence)
    assert result.freshness_status == FreshnessStatus.EXPIRED


def test_future_deadline_without_open_evidence_is_unknown():
    checker = FreshnessChecker()
    opp = Opportunity(
        title="Upcoming Hackathon",
        registration_deadline="2099-12-31",
    )
    result = checker.evaluate_opportunity(opp, "Upcoming Hackathon. Welcome to the hackathon.")
    assert result.freshness_status == FreshnessStatus.UNKNOWN_STATUS


def test_future_deadline_with_explicit_open_evidence_is_verified_open():
    checker = FreshnessChecker()
    opp = Opportunity(title="Project Horizon Hackathon", registration_deadline="2099-12-31")
    result = checker.evaluate_opportunity(opp, "Project Horizon Hackathon. Applications open now. Apply now.")
    assert result.freshness_status == FreshnessStatus.VERIFIED_OPEN


def test_future_apply_by_instruction_is_an_explicit_open_call():
    checker = FreshnessChecker()
    opp = Opportunity(title="Program Horizon Accelerator", registration_deadline="2099-11-30")
    result = checker.evaluate_opportunity(opp, "Program Horizon Accelerator. Apply by 2099-11-30 to join the next cohort.")
    assert result.freshness_status == FreshnessStatus.VERIFIED_OPEN


def test_explicit_open_cta_is_verified_open():
    checker = FreshnessChecker()
    opp = Opportunity(
        title="Live Challenge",
        registration_deadline="Unknown",
    )
    result = checker.evaluate_opportunity(opp, "Live Challenge. Apply now to secure your spot!")
    assert result.freshness_status == FreshnessStatus.VERIFIED_OPEN


def test_missing_evidence_is_unknown_status():
    checker = FreshnessChecker()
    opp = Opportunity(
        title="Vague Event",
        registration_deadline="Unknown",
    )
    result = checker.evaluate_opportunity(opp, "Vague Event. A conference celebrating builders and founders.")
    assert result.freshness_status == FreshnessStatus.UNKNOWN_STATUS
    assert result.is_verified_open is False


def test_unrelated_listing_open_cta_does_not_verify_this_event():
    checker = FreshnessChecker()
    opp = Opportunity(title="Alpha Event", registration_deadline="2099-12-31")
    evidence = "Alpha Event. Entry page.\n\nBeta Event. Applications open now."

    result = checker.evaluate_opportunity(opp, evidence)

    assert result.freshness_status == FreshnessStatus.UNKNOWN_STATUS
    assert result.registration_deadline == "Unknown"


def test_date_only_deadline_uses_event_timezone(monkeypatch):
    import datetime
    from app.utils import dates

    fixed = datetime.datetime(2026, 12, 3, 18, 0, tzinfo=datetime.timezone.utc)
    monkeypatch.setattr(dates, "get_current_time", lambda zone: fixed.astimezone(dates.resolve_timezone(zone)))
    checker = FreshnessChecker(timezone_name="Asia/Kolkata")
    opp = Opportunity(
        title="Tokyo Event", registration_deadline="2026-12-03", timezone_info="Asia/Tokyo",
        evidence_summary="Tokyo Event. Registration deadline: 2026-12-03. Applications open now.",
    )

    result = checker.evaluate_opportunity(opp)

    assert result.freshness_status == FreshnessStatus.EXPIRED


def test_ambiguous_source_local_datetime_remains_unknown():
    checker = FreshnessChecker()
    opp = Opportunity(
        title="Timed Event", registration_deadline="2026-11-01T01:30:00",
        timezone_info="America/New_York",
        evidence_summary="Timed Event. Registration deadline: 2026-11-01T01:30:00. Applications open now.",
    )

    result = checker.evaluate_opportunity(opp)

    assert result.freshness_status == FreshnessStatus.UNKNOWN_STATUS
    assert result.registration_deadline == "Unknown"


def test_unverified_deadline_citation_does_not_drive_freshness():
    from app.opportunities.schemas import FieldEvidence

    checker = FreshnessChecker()
    opp = Opportunity(
        title="Conflicted Event", registration_deadline="2020-01-01",
        evidence_summary="Conflicted Event. Applications open now.",
        field_evidence={"registration_deadline": FieldEvidence(
            value="2020-01-01", source_url="https://example.com/event",
            evidence_excerpt="Conflicted Event. Registration deadline 2020-01-01.",
            status="CONFLICTING_EVIDENCE",
        )},
    )

    result = checker.evaluate_opportunity(opp)

    assert result.registration_deadline == "Unknown"
    assert result.freshness_status == FreshnessStatus.VERIFIED_OPEN
