"""Unit tests for FreshnessChecker (OS-005)."""

from app.freshness.checker import FreshnessChecker
from app.opportunities.enums import FreshnessStatus
from app.opportunities.schemas import Opportunity


def test_expired_deadline():
    checker = FreshnessChecker()
    opp = Opportunity(
        title="Old Hackathon",
        registration_deadline="2020-01-01",
    )
    result = checker.evaluate_opportunity(opp, "Some text")
    assert result.freshness_status == FreshnessStatus.EXPIRED


def test_explicit_closed_text():
    checker = FreshnessChecker()
    opp = Opportunity(
        title="Concluded Event",
        registration_deadline="Unknown",
    )
    result = checker.evaluate_opportunity(opp, "Unfortunately, registration closed on Monday.")
    assert result.freshness_status == FreshnessStatus.EXPIRED


def test_future_deadline_is_verified_open():
    checker = FreshnessChecker()
    opp = Opportunity(
        title="Upcoming Hackathon",
        registration_deadline="2099-12-31",
    )
    result = checker.evaluate_opportunity(opp, "Welcome to the hackathon.")
    assert result.freshness_status == FreshnessStatus.VERIFIED_OPEN


def test_explicit_open_cta_is_verified_open():
    checker = FreshnessChecker()
    opp = Opportunity(
        title="Live Challenge",
        registration_deadline="Unknown",
    )
    result = checker.evaluate_opportunity(opp, "Apply now to secure your spot!")
    assert result.freshness_status == FreshnessStatus.VERIFIED_OPEN


def test_missing_evidence_is_unknown_status():
    checker = FreshnessChecker()
    opp = Opportunity(
        title="Vague Event",
        registration_deadline="Unknown",
    )
    result = checker.evaluate_opportunity(opp, "A conference celebrating builders and founders.")
    assert result.freshness_status == FreshnessStatus.UNKNOWN_STATUS
    assert result.is_verified_open is False
