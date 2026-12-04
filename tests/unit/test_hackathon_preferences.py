from datetime import datetime, timedelta, timezone
import pytest
from app.opportunities.preferences import ResearchPreferences, matches, boundary, ground_preferences
from app.opportunities.schemas import Opportunity, FieldEvidence

NOW = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)


def event(**values):
    facts = dict(application_status='open', participation_mode='Hybrid', hackathon_type='software/hardware',
                 registration_deadline=(NOW + timedelta(days=7)).isoformat())
    facts.update(values)
    return Opportunity(title='Demo Hack', field_evidence={k: FieldEvidence(value=v, status='VERIFIED_VALUE',
        source_url='https://example.com/event', evidence_excerpt='Official event facts') for k, v in facts.items()})


def test_defaults_and_validation():
    p = ResearchPreferences()
    assert (p.mode, p.application_status, p.event_type, p.closes_soon_days) == ('any', 'open', 'any', 7)
    for values in [dict(mode='telepathy'), dict(event_type='other'), dict(closes_soon_days=0)]:
        with pytest.raises(ValueError): ResearchPreferences(**values)


@pytest.mark.parametrize('mode', ['online', 'offline'])
@pytest.mark.parametrize('kind', ['software', 'hardware'])
def test_hybrid_and_mixed(mode, kind):
    assert matches(event(), ResearchPreferences(mode=mode, event_type=kind), now=NOW)


def test_unknown_and_mixed_categories():
    p = ResearchPreferences(mode='online', event_type='software')
    o = event()
    o.field_evidence.pop('hackathon_type')
    assert matches(o, p, now=NOW, early=True)
    assert not matches(o, p, now=NOW)
    o = event(); o.category = 'internships_ppo'
    assert not matches(o, p, now=NOW)
    assert not matches(Opportunity(title='Unknown'), ResearchPreferences(), now=NOW)
    o = event(); o.field_evidence.pop('application_status')
    assert not matches(o, ResearchPreferences(), now=NOW)


@pytest.mark.parametrize('delta,expected', [(0, True), (7*86400, True), (7*86400+1, False), (-1, False)])
def test_deadline_boundary(delta, expected):
    o = event(registration_deadline=(NOW+timedelta(seconds=delta)).isoformat())
    assert matches(o, ResearchPreferences(application_status='closes_soon'), now=NOW) is expected


def test_dates_timezone_start_and_configured_window():
    assert boundary('2026-12-03', 'Asia/Kolkata', True).isoformat() == '2026-12-03T18:29:59.999999+00:00'
    assert boundary('2026-12-03', 'Invalid/Zone', True) is None
    assert boundary('2026-11-01T01:30:00', 'America/New_York') is None
    assert boundary('2026-03-08T02:30:00', 'America/New_York') is None
    assert boundary('2026-11-01T01:30:00-04:00', 'America/New_York').hour == 5
    assert not matches(event(), ResearchPreferences(application_status='closes_soon', closes_soon_days=3), now=NOW)
    assert not matches(event(registration_start_date='2026-12-04'), ResearchPreferences(), now=NOW)
    o = event(); o.field_evidence['registration_deadline'].status = 'CONFLICTING_EVIDENCE'
    assert not matches(o, ResearchPreferences(application_status='closes_soon'), now=NOW)


def test_grounding_never_invents_fields():
    text = 'Demo Hack: Applications open. Hybrid software/hardware hackathon.'
    o = Opportunity(title='Demo Hack', evidence_summary=text, participation_mode='Hybrid', official_source_url='https://example.com/event')
    ground_preferences(o, text)
    assert matches(o, ResearchPreferences(mode='offline', event_type='hardware'), now=NOW)
    assert not matches(o, ResearchPreferences(application_status='closes_soon'), now=NOW)
    o.field_evidence.clear()
    ground_preferences(o, 'Unrelated source')
    assert not o.field_evidence
