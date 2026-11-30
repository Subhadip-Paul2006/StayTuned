"""Unit tests for FilterEngine (OS-005)."""

from app.filters.engine import FilterEngine
from app.opportunities.enums import FreshnessStatus
from app.opportunities.schemas import FilterCriteria, Opportunity


def test_filter_verified_only():
    engine = FilterEngine()
    opp1 = Opportunity(title="Verified Event", freshness_status=FreshnessStatus.VERIFIED_OPEN)
    opp2 = Opportunity(title="Expired Event", freshness_status=FreshnessStatus.EXPIRED)
    opp3 = Opportunity(title="Unknown Event", freshness_status=FreshnessStatus.UNKNOWN_STATUS)

    criteria = FilterCriteria(verified_only=True)
    results = engine.apply([opp1, opp2, opp3], criteria)
    assert len(results) == 1
    assert results[0].title == "Verified Event"


def test_filter_by_category_and_mode():
    engine = FilterEngine()
    opp1 = Opportunity(
        title="Online Hackathon",
        category="hackathons",
        participation_mode="Online",
        freshness_status=FreshnessStatus.VERIFIED_OPEN,
    )
    opp2 = Opportunity(
        title="Offline Pitch",
        category="startup_pitching",
        participation_mode="Offline",
        freshness_status=FreshnessStatus.VERIFIED_OPEN,
    )

    criteria = FilterCriteria(category="hackathons", participation_mode="Online", verified_only=True)
    results = engine.apply([opp1, opp2], criteria)
    assert len(results) == 1
    assert results[0].title == "Online Hackathon"


def test_filter_free_only():
    engine = FilterEngine()
    opp_free = Opportunity(
        title="Free Event",
        participation_fee="Free",
        freshness_status=FreshnessStatus.VERIFIED_OPEN,
    )
    opp_paid = Opportunity(
        title="Paid Event",
        participation_fee="Paid ($100)",
        freshness_status=FreshnessStatus.VERIFIED_OPEN,
    )

    criteria = FilterCriteria(free_only=True, verified_only=True)
    results = engine.apply([opp_free, opp_paid], criteria)
    assert len(results) == 1
    assert results[0].title == "Free Event"
