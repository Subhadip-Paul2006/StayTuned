"""Event-bound JSON-LD references, rederivable from an accessed document.

The serialized node is a reference payload, not a supposedly verbatim quotation.
Document membership is checked at ingestion; immutable cache copies retain it.
"""
from __future__ import annotations
import hashlib
import json
import re
from app.opportunities.schemas import FieldEvidence

BLOCKS = re.compile(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.I | re.S)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def nodes(value):
    if isinstance(value, list):
        for item in value:
            yield from nodes(item)
    elif isinstance(value, dict):
        kind = value.get('@type', '')
        kinds = kind if isinstance(kind, list) else [kind]
        if any(str(k).lower() in {'event', 'hackathon', 'businessevent', 'educationevent', 'grant', 'socialevent'} for k in kinds):
            yield value
        yield from nodes(value.get('@graph', []))


def claims(node):
    description = str(node.get('description', ''))
    low = description.lower()
    result = {}
    if re.search(r'\b(?:applications?|registrations?|submissions?) (?:are )?open\b(?!\s+(?:on|from|in|starting|soon)\b)', low):
        result['application_status'] = ('open', 'description')
    if re.search(r'\b(?:applications?|registrations?|submissions?) (?:are )?(?:closed|not accepting|not open)\b', low):
        result['application_status'] = ('closed', 'description')
    status = str(node.get('registrationStatus', '')).lower()
    if status in ('open', 'closed'):
        result['application_status'] = (status, 'registrationStatus')
    from app.utils.dates import deadline_instant
    start = str(node.get('registrationStartDate',''))
    if not start:
        scheduled = re.search(r'\b(?:applications?|registrations?|submissions?) (?:are )?(?:open|opens|start|starts)\s+(?:on|from|starting|since)\s*(\d{4}-\d{2}-\d{2}(?:T[0-9:.]+(?:Z|[+-]\d\d:\d\d)?)?)', description,re.I)
        if scheduled and deadline_instant(scheduled[1],'UTC') is not None:
            result['registration_start_date'] = (scheduled[1],'description')
    if start and deadline_instant(start,'UTC') is not None:
        result['registration_start_date'] = (start,'registrationStartDate')
    for value in ('cancelled','postponed'):
        if value in str(node.get('eventStatus','')).lower():
            result.pop('application_status',None)
            result['event_availability'] = (value,'eventStatus')
    attendance = str(node.get('eventAttendanceMode', ''))
    for term, mode in [('OnlineEventAttendanceMode', 'Online'), ('OfflineEventAttendanceMode', 'Offline'), ('MixedEventAttendanceMode', 'Hybrid')]:
        if attendance in (f'https://schema.org/{term}', f'http://schema.org/{term}', term):
            result['participation_mode'] = (mode, 'eventAttendanceMode')
    match = re.search(r'\b((?:software|hardware)(?:\s*(?:/|and|&)\s*(?:software|hardware))?)\s+(?:tracks?|hackathon|projects?)\b', low)
    if match and not re.search(r'\b(?:no|not|without)\b', low):
        result['hackathon_type'] = ('/'.join(sorted(set(re.findall('software|hardware', match[1])))), 'description')
    deadline = re.search(r'(?:registration deadline|applications? closes?(?: on)?|apply by|(?:applications?|registrations?|submissions?) (?:are )?open (?:until|through))\s*:?\s*(\d{4}-\d{2}-\d{2}(?:T[0-9:.]+(?:Z|[+-]\d\d:\d\d)?)?)', description, re.I)
    if deadline:
        from app.utils.dates import deadline_instant
        if deadline_instant(deadline[1], 'UTC') is not None:
            result['registration_deadline'] = (deadline[1], 'description')
    return result


def reference_valid(evidence, title, url, field, source_text=None):
    ref = evidence.structured_reference
    if not ref or evidence.extraction_method != 'structured_jsonld_reference':
        return False
    try:
        node = json.loads(evidence.evidence_excerpt)
        if node.get('name') != title or node.get('url', '').rstrip('/') != url.rstrip('/'):
            return False
        value, path = claims(node).get(field, (None, None))
        if value != evidence.value or path != ref.get('path') or digest(evidence.evidence_excerpt) != ref.get('node_sha256'):
            return False
        if source_text is not None:
            for raw in BLOCKS.findall(source_text):
                if digest(raw.strip()) != ref.get('block_sha256'):
                    continue
                if any(json.dumps(n, sort_keys=True, separators=(',', ':')) == evidence.evidence_excerpt for n in nodes(json.loads(raw))):
                    return True
            return False
        return True
    except (ValueError, TypeError, AttributeError):
        return False


def ground_structured_fields(opp, page):
    if not page.is_success:
        return
    from app.research.extractors.base import merge_field_evidence, utc_now_iso
    for block_index, raw in enumerate(BLOCKS.findall(page.raw_html or '')):
        try:
            document = json.loads(raw)
        except ValueError:
            continue
        for node_index, node in enumerate(nodes(document)):
            if node.get('name') != opp.title or node.get('url', '').rstrip('/') != opp.official_source_url.rstrip('/'):
                continue
            payload = json.dumps(node, sort_keys=True, separators=(',', ':'))
            for field, (value, path) in claims(node).items():
                evidence = FieldEvidence(value=value, source_url=page.url, evidence_excerpt=payload,
                    extraction_method='structured_jsonld_reference', status='VERIFIED_VALUE', retrieved_at=utc_now_iso(),
                    structured_reference={'block_sha256': digest(raw.strip()), 'node_sha256': digest(payload),
                                          'block_index': block_index, 'node_index': node_index, 'path': path,
                                          'source_value': node.get(path)})
                merge_field_evidence(opp.field_evidence, field, evidence)
                if hasattr(opp, field) and opp.field_evidence[field].status == 'VERIFIED_VALUE':
                    setattr(opp, field, value)
