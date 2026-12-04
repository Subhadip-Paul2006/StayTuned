"""Validated request preferences and conservative, evidence-based matching."""
from datetime import datetime, timedelta, timezone
import re
from typing import Literal, Optional

from pydantic import Field
from app.opportunities.schemas import _CompatBaseModel, Opportunity
from app.freshness.evidence import CLOSED_EVIDENCE_PHRASES, UPCOMING_EVIDENCE_PHRASES
from app.utils.dates import deadline_instant
from app.opportunities.schemas import FieldEvidence


class ResearchPreferences(_CompatBaseModel):
    category: Literal['hackathons'] = 'hackathons'
    mode: Literal['any', 'online', 'offline'] = 'any'
    application_status: Literal['open', 'closes_soon'] = 'open'
    event_type: Literal['any', 'software', 'hardware'] = 'any'
    closes_soon_days: int = Field(default=7, ge=1, le=365)


def boundary(value: str, zone: str, end: bool = False) -> Optional[datetime]:
    # For start boundaries a date-only value begins at midnight; deadline
    # boundaries are inclusive through the end of that source-local day.
    return deadline_instant(value, zone, end_of_day=end)


def verified_value(opp: Opportunity, name: str) -> Optional[str]:
    fact = opp.field_evidence.get(name)
    if fact and fact.structured_reference:
        from app.research.extractors.structured_evidence import reference_valid
        if not reference_valid(fact, opp.title, opp.official_source_url, name):
            return None
    if (fact and fact.status == 'VERIFIED_VALUE' and fact.source_url
            and fact.evidence_excerpt and fact.value):
        return fact.value
    return None


def ground_preferences(opp: Opportunity, source_text: str) -> None:
    """Use only a verbatim event-specific excerpt, never an entire listing page."""
    excerpt = opp.evidence_summary.strip()
    if not excerpt or excerpt not in source_text or opp.title.lower() not in excerpt.lower():
        return
    def save(name, value):
        if name not in opp.field_evidence:
            opp.field_evidence[name] = FieldEvidence(
                value=value, source_url=opp.official_source_url, evidence_excerpt=excerpt,
                status='VERIFIED_VALUE', extraction_method='literal_event_excerpt', confidence=1.0)
    lower = excerpt.lower()
    if re.search(r'\b(?:applications?|registrations?|submissions?) (?:are )?open\b', lower):
        save('application_status', 'open')
    mode = opp.participation_mode.lower()
    if mode in ('online', 'offline', 'hybrid') and re.search(r'\b' + mode + r'\b', lower):
        save('participation_mode', opp.participation_mode)
    type_phrase = re.search(r'\b((?:software|hardware)(?:\s*(?:/|and|&)\s*(?:software|hardware))?)\s+(?:tracks?|hackathon|projects?)\b', lower)
    types = re.findall(r'\b(?:software|hardware)\b', type_phrase.group(1)) if type_phrase else []
    if types and not re.search(r'\b(?:no|not|without)\b', lower):
        save('hackathon_type', '/'.join(sorted(set(types))))
    deadline = opp.registration_deadline
    if deadline != 'Unknown' and re.search(
            r'(?:registration deadline|applications? close|apply by)\s*:?\s*' + re.escape(deadline),
            excerpt, re.I):
        save('registration_deadline', deadline)


def matches(opp: Opportunity, prefs: ResearchPreferences, *, now=None,
            timezone_name='Asia/Kolkata', early=False) -> bool:
    """Early pass retains unknowns for enrichment; final pass requires proof."""
    if opp.category != prefs.category:
        return False
    availability = (opp.field_evidence or {}).get('event_availability')
    if availability is not None and availability.structured_reference and verified_value(opp,'event_availability') in ('cancelled','postponed'):
        return False
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError('now must be timezone aware')
    now = now.astimezone(timezone.utc)
    evidence = opp.evidence_summary.lower()
    if any(p in evidence for p in CLOSED_EVIDENCE_PHRASES + UPCOMING_EVIDENCE_PHRASES):
        return False
    zone = opp.timezone_info if opp.timezone_info not in ('', 'Unknown') else timezone_name
    start_value = verified_value(opp, 'registration_start_date')
    start = boundary(start_value or opp.registration_start_date, zone)
    if start and start > now:
        return False
    deadline_value = verified_value(opp, 'registration_deadline')
    deadline = boundary(deadline_value, zone, end=True) if deadline_value else None
    raw_deadline = boundary(opp.registration_deadline, zone, end=True)
    if raw_deadline and raw_deadline < now:
        return False
    if deadline and deadline < now:
        return False
    # A future deadline alone does not establish that applications have opened.
    status = verified_value(opp, 'application_status')
    is_open = status is not None and status.lower() in ('open', 'rolling')
    if status and not is_open:
        return False
    if not is_open and not early:
        return False
    if prefs.application_status == 'closes_soon':
        if deadline is None:
            if not early:
                return False
        elif deadline > now + timedelta(days=prefs.closes_soon_days):
            return False
    if prefs.mode != 'any':
        mode = verified_value(opp, 'participation_mode')
        if mode is None:
            if not early:
                return False
        elif mode.lower() not in ({'online', 'virtual', 'hybrid'} if prefs.mode == 'online'
                                  else {'offline', 'in-person', 'in person', 'hybrid'}):
            return False
    if prefs.event_type != 'any':
        types = verified_value(opp, 'hackathon_type')
        if types is None:
            if not early:
                return False
        else:
            normalized = types.lower().strip()
            if normalized != 'mixed':
                if not re.fullmatch(r'(?:software|hardware)(?:\s*(?:/|,|and|&|\+)\s*(?:software|hardware))*', normalized):
                    return False
                if prefs.event_type not in re.findall(r'\b(?:software|hardware)\b', normalized):
                    return False
    return True
