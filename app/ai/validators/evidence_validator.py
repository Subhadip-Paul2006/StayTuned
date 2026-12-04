"""Evidence-based validation ensuring AI outputs remain grounded in real source text (OS-003, OS-012)."""

from __future__ import annotations
from app.runtime.metrics import timed

import logging
import re
from typing import List, Set
from urllib.parse import urlparse

from app.ai.schemas.opportunity_output import ExtractedOpportunity
from app.opportunities.enums import OpportunitySubtype, SIX_TELEGRAM_CATEGORIES
from app.sources.registry import SUNSET_OR_EXCLUDED_DOMAINS
from app.utils.dates import parse_date
from app.utils.urls import is_safe_url_reference as is_safe_url

logger = logging.getLogger("opportunity_scout.ai.validators.evidence")

VALID_CATEGORIES: Set[str] = set(SIX_TELEGRAM_CATEGORIES) | {
    "startup_pitching",
    "innovation_challenges",
}

VALID_SUBTYPES: Set[str] = {s.value for s in OpportunitySubtype}

_EMPTY_LIKE_VALUES: Set[str] = {"", "none", "null", "n/a", "na", "unknown"}

_FINANCIAL_FIELDS = ("prize_pool", "cash_prize", "grant_amount")
_DATE_FIELDS = ("registration_deadline", "registration_start_date", "event_date", "event_end_date")
_STRING_FIELDS_TO_COERCE = (
    "participation_mode",
    "participation_fee",
    "ppo_or_internship",
    "eligibility",
    "location",
    "geography",
    "team_size_restrictions",
    "prize_pool",
    "cash_prize",
    "grant_amount",
    "investment_or_equity",
    "cloud_credits_or_perks",
    "non_cash_benefits",
    "registration_start_date",
    "registration_deadline",
    "event_date",
    "event_end_date",
    "timezone_info",
)


def _is_sunset_domain(url: str) -> bool:
    """Return True if URL targets a sunset or excluded domain (including subdomains)."""
    if not url:
        return False
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return False
    hostname = (parsed.hostname or "").lower().rstrip(".")
    if not hostname:
        return False
    for domain in SUNSET_OR_EXCLUDED_DOMAINS:
        clean_domain = domain.lower().rstrip(".")
        if hostname == clean_domain or hostname.endswith(f".{clean_domain}"):
            return True
    return False


def _event_evidence_scope(item: ExtractedOpportunity, source_text: str) -> str:
    """Prefer a verbatim title-bearing excerpt; otherwise bound claims near the title."""
    title = (item.title or "").strip()
    if not title or title.lower() not in source_text.lower():
        return ""
    # A broad character window around a title can cross JSON-LD event nodes.
    # Prefer the matching structured record's own description, even when it
    # contains no open/status claim; neighboring records cannot supply that fact.
    import json
    from app.research.extractors.structured_evidence import BLOCKS, nodes
    descriptions = []
    for raw in BLOCKS.findall(source_text):
        try:
            for node in nodes(json.loads(raw)):
                if (node.get('name') == title and
                    str(node.get('url', '')).rstrip('/') == item.official_source_url.rstrip('/')):
                    description = node.get('description', '')
                    descriptions.append(f"{title}. {description if isinstance(description,str) else ''}")
        except (ValueError, TypeError):
            continue
    if descriptions:
        # A source-derived summary, not a verbatim field citation. Structured
        # field receipts still require independent source-block validation below.
        return '\n\n'.join(descriptions)
    snippet = (item.evidence_snippet or "").strip()
    if (
        snippet
        and title.lower() in snippet.lower()
        and any(
            str(getattr(evidence, "extraction_method", "")).startswith("deterministic_")
            and (getattr(evidence, "status", "") or "").upper() == "VERIFIED_VALUE"
            and is_safe_url(getattr(evidence, "source_url", ""))
            and (
                (getattr(evidence, "value", "") or "").lower() in source_text.lower()
                or _date_value_matches(getattr(evidence, "value", "") or "", source_text)
            )
            for evidence in (item.field_evidence or {}).values()
        )
    ):
        # Deterministic adapters may render structured source values into a
        # concise title-bound summary (for example, JSON data embedded in HTML).
        return snippet
    if (
        snippet
        and title.lower() in snippet.lower()
        and snippet.lower() in source_text.lower()
    ):
        return snippet
    start = source_text.lower().find(title.lower())
    lowered = source_text.lower()
    list_start = lowered.rfind("<li", 0, start)
    list_end = lowered.find("</li>", start)
    if list_start >= 0 and list_end >= 0:
        return source_text[list_start:list_end + len("</li>")]
    card_matches = list(re.finditer(r"<div\b[^>]*class\s*=\s*['\"][^'\"]*\bcard\b[^'\"]*['\"][^>]*>", source_text[:start], re.I))
    if card_matches:
        card_start = card_matches[-1].start()
        depth = 0
        for tag in re.finditer(r"</?div\b[^>]*>", source_text[card_start:], re.I):
            depth += -1 if tag.group(0).startswith("</") else 1
            if depth == 0:
                return source_text[card_start:card_start + tag.end()]
    left = max(0, start - 120)
    right = min(len(source_text), start + len(title) + 500)
    segment = source_text[left:right]
    # Respect visible record/paragraph boundaries when parsers retained them.
    separators = [pos for pos in (segment.rfind("\n\n"), segment.rfind("\r\n\r\n")) if pos >= 0]
    if separators:
        segment = segment[max(separators) + 2:]
    next_boundary = min((pos for pos in (segment.find("\n\n"), segment.find("\r\n\r\n")) if pos >= 0), default=-1)
    return segment[:next_boundary] if next_boundary >= 0 else segment


def _date_has_semantic_cue(field: str, value: str, text: str) -> bool:
    """Require date facts to appear alongside a cue for their semantic role."""
    if field == "registration_deadline":
        cues = r"registration\s+(?:deadline|closes?|ends?|due)|applications?\s+(?:close|closes|end|ends|deadline)|\bdeadline\b|\bcloses?:|apply\s+by|last\s+date\s+to\s+(?:apply|register)|submit\s+by"
    elif field == "registration_start_date":
        cues = r"applications?\s+(?:open|opens|start|starts)|registration\s+(?:opens?|begins?|starts?)|\bopened:"
    else:
        cues = r"event\s+(?:date|starts?|begins?|takes\s+place|ends?|concludes?)|held\s+on|starts?:|ends?:"
    date_pos = text.lower().find(value.lower())
    if date_pos < 0:
        # Deterministic extractors normalize source dates to ISO; compare parsed
        # calendar dates so the normalized value remains grounded in its
        # verbatim source representation (for example, "3 February 2099").
        expected = parse_date(value)
        if expected is None:
            return False
        for match in re.finditer(
            r"\b(?:\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}|\d{1,2}[/-]\d{1,2}[/-]\d{4}|\d{4}[/-]\d{1,2}[/-]\d{1,2})\b",
            text,
        ):
            parsed = parse_date(match.group(0))
            if parsed and parsed.date() == expected.date():
                date_pos = match.start()
                break
    if date_pos < 0:
        return False
    for match in re.finditer(cues, text, re.IGNORECASE):
        if abs(match.start() - date_pos) <= 140:
            return True
    return False


def _date_value_matches(value: str, text: str) -> bool:
    """Return whether a normalized date is present in a supported source format."""
    if value.lower() in text.lower():
        return True
    expected = parse_date(value)
    if expected is None:
        return False
    for match in re.finditer(
        r"\b(?:\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}|\d{1,2}[/-]\d{1,2}[/-]\d{4}|\d{4}[/-]\d{1,2}[/-]\d{1,2})\b",
        text,
    ):
        parsed = parse_date(match.group(0))
        if parsed and parsed.date() == expected.date():
            return True
    return False


def _financial_has_semantic_cue(field: str, value: str, text: str) -> bool:
    cue_map = {
        "prize_pool": r"prize|award|reward|winnings",
        "cash_prize": r"cash\s+(?:prize|award)|cash\s+component",
        "grant_amount": r"grant|funding|seed\s+(?:capital|funding)|prototype\s+funding",
    }
    amount_pos = text.lower().find(value.lower())
    if amount_pos < 0:
        return False
    return any(
        abs(match.start() - amount_pos) <= 140
        for match in re.finditer(cue_map[field], text, re.IGNORECASE)
    )


class EvidenceValidator:
    """Validates extracted opportunities against source evidence and strips hallucinated claims."""

    @timed("validation")
    def validate_opportunity(
        self, item: ExtractedOpportunity, source_text: str, accessed_source_url: str | None = None
    ) -> ExtractedOpportunity:
        """Ground extracted fields in source text, falling back to 'Unknown' when unverified."""
        source_raw = source_text or ""
        source_lower = source_raw.lower()
        event_scope = _event_evidence_scope(item, source_raw)

        # 1. Category validation
        cat_clean = (item.category or "").lower().replace("-", "_").strip()
        if cat_clean not in VALID_CATEGORIES:
            logger.info("Normalizing unsupported category '%s' to 'Unknown'", item.category)
            item.category = "Unknown"
        else:
            item.category = cat_clean

        # 2. Subtype normalization
        subtype_clean = (
            (item.opportunity_subtype or "")
            .lower()
            .replace("-", "_")
            .replace(" ", "_")
            .strip()
        )
        if subtype_clean in VALID_SUBTYPES:
            item.opportunity_subtype = subtype_clean
        else:
            if subtype_clean not in _EMPTY_LIKE_VALUES:
                logger.info(
                    "Normalizing unrecognized opportunity_subtype '%s' to 'Unknown'",
                    item.opportunity_subtype,
                )
            item.opportunity_subtype = "Unknown"

        # 3. Check title groundedness
        title_clean = (item.title or "").strip()
        if not title_clean or title_clean.lower() not in source_lower:
            logger.warning("Opportunity title '%s' is not grounded in source text.", item.title)
            item.title = "Unknown"
            item.evidence_snippet = ""
        elif event_scope:
            # Carry only the title-bound source span into freshness checks and
            # presentation; a page-level prefix can belong to another event.
            item.evidence_snippet = event_scope
        event_lower = event_scope.lower()
        event_no_commas = event_lower.replace(",", "")

        # 4. Missing / empty / null / n/a strings coerced to Unknown
        for attr in _STRING_FIELDS_TO_COERCE:
            raw_val = getattr(item, attr, "")
            val = raw_val.strip() if isinstance(raw_val, str) else ""
            if val.lower() in _EMPTY_LIKE_VALUES:
                setattr(item, attr, "Unknown")
            else:
                setattr(item, attr, val)

        # 5. Ground financial fields (prize_pool, cash_prize, grant_amount)
        for field in _FINANCIAL_FIELDS:
            val = getattr(item, field, "Unknown")
            if val.lower() in _EMPTY_LIKE_VALUES:
                setattr(item, field, "Unknown")
                continue

            val_no_commas = val.lower().replace(",", "")
            numeric_tokens = re.findall(r"\d+(?:\.\d+)?", val_no_commas)
            if numeric_tokens:
                if val_no_commas not in event_no_commas or not _financial_has_semantic_cue(field, val, event_scope):
                    setattr(item, field, "Unknown")
            elif val.lower() not in event_lower or not _financial_has_semantic_cue(field, val, event_scope):
                setattr(item, field, "Unknown")

        # 6. Ground date fields (registration_deadline, registration_start_date, event_date)
        for field in _DATE_FIELDS:
            val = getattr(item, field, "Unknown")
            if val.lower() in _EMPTY_LIKE_VALUES:
                setattr(item, field, "Unknown")
                continue

            if val.lower() == "rolling":
                if "rolling" in event_lower:
                    setattr(item, field, "Rolling")
                else:
                    setattr(item, field, "Unknown")
                continue

            if field == "registration_deadline" and getattr(item, "event_end_date", "Unknown") == val:
                setattr(item, field, "Unknown")
                continue
            if not _date_value_matches(val, event_scope) or not _date_has_semantic_cue(field, val, event_scope):
                setattr(item, field, "Unknown")

        # Ground additional factual attributes in the title-bearing event excerpt.
        # Defaults such as Global are also stripped unless source text states them.
        for field in (
            "participation_mode", "participation_fee", "ppo_or_internship", "eligibility",
            "location", "geography", "team_size_restrictions", "investment_or_equity",
            "cloud_credits_or_perks", "non_cash_benefits", "timezone_info", "city", "state",
            "country", "venue", "organizer", "prize_currency",
        ):
            value = getattr(item, field, "Unknown")
            if isinstance(value, str) and value.strip().lower() not in _EMPTY_LIKE_VALUES:
                if value.strip().lower() not in event_lower:
                    setattr(item, field, "Unknown")

        # A conflict or incomplete field-level citation always overrides a
        # lexical match against the broader page text.
        for field, evidence in (item.field_evidence or {}).items():
            if not hasattr(item, field):
                continue
            status = (evidence.status or "").upper()
            if status in {"CONFLICTING_EVIDENCE", "SOURCE_BLOCKED"}:
                setattr(item, field, "Unknown")
            elif status == "VERIFIED_VALUE":
                excerpt = evidence.evidence_excerpt or ""
                cited_value = evidence.value or ""
                actual_value = getattr(item, field, "")
                normalized_citation = " ".join(cited_value.strip().lower().split())
                normalized_actual = " ".join(str(actual_value).strip().lower().split())
                if (
                    not evidence.source_url
                    or not is_safe_url(evidence.source_url)
                    or not excerpt
                    or excerpt.lower() not in source_lower
                    or title_clean.lower() not in excerpt.lower()
                    or not cited_value
                    or cited_value.lower() not in excerpt.lower()
                    or normalized_citation != normalized_actual
                ):
                    setattr(item, field, "Unknown")

        # 7. Validate official source URL and block sunset/excluded domains
        if item.official_source_url:
            if not is_safe_url(item.official_source_url) or _is_sunset_domain(item.official_source_url):
                logger.warning(
                    "Stripping unsafe, invalid, or sunset official source URL: %s",
                    item.official_source_url,
                )
                item.official_source_url = ""

        from app.research.extractors.structured_evidence import reference_valid
        for field, citation in list((item.field_evidence or {}).items()):
            if citation.structured_reference:
                if citation.status in ('CONFLICTING_EVIDENCE','SOURCE_BLOCKED'):
                    if hasattr(item,field):
                        setattr(item,field,'Unknown')
                    continue
                if accessed_source_url and citation.source_url == accessed_source_url and reference_valid(citation, item.title, item.official_source_url, field, source_raw):
                    if hasattr(item, field):
                        setattr(item, field, citation.value)
                else:
                    item.field_evidence.pop(field, None)
                    if hasattr(item, field):
                        setattr(item, field, "Unknown")
            elif field in ("application_status", "hackathon_type"):
                # Provider proposals cannot grant mandatory preference facts.
                item.field_evidence.pop(field, None)
        return item

    def validate_all(
        self, opportunities: List[ExtractedOpportunity], source_text: str, accessed_source_url: str | None = None
    ) -> List[ExtractedOpportunity]:
        """Validate and ground a list of extracted opportunities."""
        return [self.validate_opportunity(opp, source_text, accessed_source_url) for opp in opportunities]
