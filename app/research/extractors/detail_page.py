"""Deterministic metadata extractor for individual official event pages (OS-017)."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from app.ai.schemas.opportunity_output import ExtractedOpportunity
from app.opportunities.enums import FieldVerificationStatus
from app.opportunities.schemas import FieldEvidence
from app.research.browser import FetchedPage
from app.research.extractors.base import (
    make_field_evidence,
    merge_field_evidence,
    normalize_iso_date,
    utc_now_iso,
)
from app.research.extractors.structured_data import SchemaOrgEventExtractor
from app.sources.registry import SourceConfig
from app.utils.text import clean_whitespace

_NEXT_DATA_RE = re.compile(
    r'<script[^>]*id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)

# Fee patterns (Phase 2 aliases)
_FREE_FEE_PATTERNS = (
    re.compile(r"registration\s+costs?\??\s*nada\b", re.I),
    re.compile(r"how\s+much\s+is\s+the\s+registration\s+fee\??\s*(?:free|nada|none|no\s+fee|0|₹\s*0|\$\s*0)\b", re.I),
    re.compile(r"\b(?:free\s+entry|free\s+registration|no\s+registration\s+fee|registration\s+is\s+free|zero\s+registration\s+fee)\b", re.I),
    re.compile(r"\b(?:entry|registration)\s+fee\s*[:\-–]\s*(?:free|nada|none|0|₹\s*0|\$\s*0)\b", re.I),
    re.compile(r"\bfee\s*[:\-–]\s*(?:free|nada|0)\b", re.I),
)

_PAID_FEE_PATTERN = re.compile(
    r"\b(?:registration|entry)\s+fee\s*[:\-–]?\s*(?:₹|INR|Rs\.?|\$|USD|€|EUR|£|GBP)\s*([1-9][\d,]*(?:\.\d+)?)\b",
    re.I,
)

# Prize patterns (Phase 2 aliases)
_PRIZE_PATTERNS = (
    # "₹40,000 Available in Prizes" or "INR 40,000 Available in Prizes"
    re.compile(
        r"((?:₹|INR|Rs\.?|\$|USD|€|EUR|£|GBP)\s*[\d,]+(?:\.\d+)?(?:\s*[kKmM]|\s*(?:Lakhs?|Crores?|Cr))?)\s+(?:available\s+in\s+prizes?|in\s+prizes?)\b",
        re.I,
    ),
    # "Available in Prizes: ₹40,000" / "Prize Pool: INR 40,000" / "Total Prize Pool ₹50,000"
    re.compile(
        r"(?:available\s+in\s+prizes?|total\s+prize\s+pool|prize\s+pool|prizes?\s+worth|total\s+prizes?|cash\s+prize)\s*[:\-–]?\s*((?:₹|INR|Rs\.?|\$|USD|€|EUR|£|GBP)\s*[\d,]+(?:\.\d+)?(?:\s*[kKmM]|\s*(?:Lakhs?|Crores?|Cr))?)",
        re.I,
    ),
    # "Prize Pool: 40,000 INR" / "Prizes worth 50000 USD"
    re.compile(
        r"(?:available\s+in\s+prizes?|total\s+prize\s+pool|prize\s+pool|prizes?\s+worth|total\s+prizes?)\s*[:\-–]?\s*([\d,]+(?:\.\d+)?\s*(?:INR|USD|EUR|GBP|Lakhs?|Crores?|Cr))\b",
        re.I,
    ),
)

# Location patterns (Phase 2 aliases) - never match organizer/hosted-by lines
_LOCATION_LABEL_PATTERNS = (
    re.compile(
        r"\b(?:happening|venue|where|location)\s*[:\-–]\s*([^\n|•;?!]{3,120}?)(?=\.\s|\.$|\n|\||•|;|\?|\!|$)",
        re.I,
    ),
    re.compile(
        r"\bhappening\s+(?!on\b|now\b|soon\b|online\b)([A-Z][^\n|•.;?!]{2,80}?,\s*[A-Z][^\n|•.;?!]{2,50})(?=\.\s|\.$|\n|\||•|;|\?|\!|$)",
        re.I,
    ),
    re.compile(
        r"\b(?:happening\s+(?:at|in))\s+([A-Z][^\n,|•.;?!]{2,60}(?:,\s*[A-Z][^\n,|•.;?!]{2,40}){0,3})(?=\.\s|\.$|\n|\||•|;|\?|\!|$)",
        re.I,
    ),
)

_TEAM_SIZE_PATTERNS = (
    re.compile(r"\bteam\s*size\s*[:\-–]?\s*(\d+\s*(?:-|to|–)\s*\d+(?:\s*members?)?)", re.I),
    re.compile(r"\b(\d+\s*(?:-|to|–)\s*\d+\s*members?)\b", re.I),
    re.compile(r"\b(up\s+to\s+\d+\s+members?)\b", re.I),
    re.compile(r"\b(individual\s+or\s+team\s+of\s+(?:up\s+to\s+)?\d+)\b", re.I),
)

_ELIGIBILITY_PATTERNS = (
    re.compile(r"\b(?:eligibility|who\s+can\s+participate\??)\s*[:\-–]?\s*([^\n]{5,180})", re.I),
)

_PPO_PATTERNS = (
    re.compile(r"\b(pre-?placement\s+offer|ppo\s+opportunit\w*|internship\s+opportunit\w*|hiring\s+challenge)\b", re.I),
)

_DEADLINE_PATTERNS = (
    re.compile(
        r"\b(?:registration\s+deadline|applications?\s+close|register\s+by|deadline)\s*[:\-–]?\s*([A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}|\d{4}-\d{2}-\d{2})",
        re.I,
    ),
)


def _normalize_currency_amount(raw: str) -> Tuple[str, str]:
    """Normalize currency symbol/code while preserving amount (e.g. '₹40,000' -> ('INR 40,000', 'INR'))."""
    cleaned = clean_whitespace(raw)
    if not cleaned:
        return "Unknown", "Unknown"
    if cleaned.startswith("₹") or re.match(r"^(?:INR|Rs\.?)\b", cleaned, re.I):
        amt = re.sub(r"^(?:₹|INR|Rs\.?)\s*", "", cleaned, flags=re.I).strip()
        return f"INR {amt}", "INR"
    if cleaned.startswith("$") or re.match(r"^USD\b", cleaned, re.I):
        amt = re.sub(r"^(?:\$|USD)\s*", "", cleaned, flags=re.I).strip()
        return f"USD {amt}" if "USD" in cleaned.upper() else f"${amt}", "USD"
    if cleaned.startswith("€") or re.match(r"^EUR\b", cleaned, re.I):
        amt = re.sub(r"^(?:€|EUR)\s*", "", cleaned, flags=re.I).strip()
        return f"EUR {amt}", "EUR"
    if cleaned.startswith("£") or re.match(r"^GBP\b", cleaned, re.I):
        amt = re.sub(r"^(?:£|GBP)\s*", "", cleaned, flags=re.I).strip()
        return f"GBP {amt}", "GBP"
    curr_match = re.search(r"\b(INR|USD|EUR|GBP)\b", cleaned, re.I)
    return cleaned, (curr_match.group(1).upper() if curr_match else "Unknown")


def _format_location_parts(
    venue: str = "",
    city: str = "",
    state: str = "",
    country: str = "",
) -> str:
    """Combine non-empty location parts without duplicating tokens."""
    parts: List[str] = []
    seen_lower: List[str] = []
    for raw_part in (venue, city, state, country):
        part = clean_whitespace(raw_part)
        if not part or part.lower() in ("unknown", "n/a", "none", "tba", "tbd"):
            continue
        p_low = part.lower()
        if any(p_low == s or p_low in s for s in seen_lower):
            continue
        parts.append(part)
        seen_lower.append(p_low)
    return ", ".join(parts) if parts else "Unknown"


def _find_devfolio_hackathon_dicts(payload: Any) -> List[Dict[str, Any]]:
    """Locate hackathon object(s) in Devfolio single-event __NEXT_DATA__."""
    found: List[Dict[str, Any]] = []
    pp = payload.get("props", {}).get("pageProps", {}) if isinstance(payload, dict) else {}
    if not isinstance(pp, dict):
        return found

    for key in ("hackathon", "hackathonData", "event"):
        obj = pp.get(key)
        if isinstance(obj, dict) and (obj.get("name") or obj.get("slug")):
            found.append(obj)

    queries = pp.get("dehydratedState", {}).get("queries", [])
    if isinstance(queries, list):
        for q in queries:
            if not isinstance(q, dict):
                continue
            sd = q.get("state", {}).get("data")
            if isinstance(sd, dict):
                if sd.get("name") and (sd.get("slug") or "is_online" in sd or "starts_at" in sd):
                    found.append(sd)
                elif isinstance(sd.get("hackathon"), dict):
                    found.append(sd["hackathon"])
    return found


def _extract_devfolio_next_data_fields(
    raw_html: str, source_url: str, retrieved_at: str
) -> Tuple[Dict[str, str], Dict[str, FieldEvidence]]:
    """Extract structured metadata and FieldEvidence from Devfolio event page __NEXT_DATA__."""
    fields: Dict[str, str] = {}
    evidence: Dict[str, FieldEvidence] = {}

    match = _NEXT_DATA_RE.search(raw_html or "")
    if not match:
        return fields, evidence

    try:
        payload = json.loads(match.group(1))
    except Exception:
        return fields, evidence

    hackathons = _find_devfolio_hackathon_dicts(payload)
    if not hackathons:
        return fields, evidence

    h = hackathons[0]
    method = "deterministic_next_data"

    # Mode
    is_online = h.get("is_online")
    if is_online is True:
        fields["participation_mode"] = "Online"
        evidence["participation_mode"] = make_field_evidence(
            "Online", source_url, "is_online=true in __NEXT_DATA__", method, retrieved_at=retrieved_at
        )
        fields["location"] = "Online"
        evidence["location"] = make_field_evidence(
            "Online", source_url, "is_online=true in __NEXT_DATA__", method, retrieved_at=retrieved_at
        )
    elif is_online is False:
        fields["participation_mode"] = "Offline"
        evidence["participation_mode"] = make_field_evidence(
            "Offline", source_url, "is_online=false in __NEXT_DATA__", method, retrieved_at=retrieved_at
        )

    # Location (only explicit structured fields, never organizer name)
    city = clean_whitespace(str(h.get("city") or ""))
    state = clean_whitespace(str(h.get("state") or ""))
    country = clean_whitespace(str(h.get("country") or ""))
    venue = clean_whitespace(str(h.get("venue") or ""))
    raw_loc = clean_whitespace(str(h.get("location") or ""))

    if city:
        fields["city"] = city
    if state:
        fields["state"] = state
    if country:
        fields["country"] = country
    if venue:
        fields["venue"] = venue

    formatted_loc = _format_location_parts(venue=venue, city=city, state=state, country=country)
    if formatted_loc == "Unknown" and raw_loc and raw_loc.lower() not in ("unknown", "none", "tba"):
        formatted_loc = raw_loc
    if formatted_loc != "Unknown" and fields.get("participation_mode") != "Online":
        fields["location"] = formatted_loc
        evidence["location"] = make_field_evidence(
            formatted_loc,
            source_url,
            f"Structured location in __NEXT_DATA__: {formatted_loc}",
            method,
            retrieved_at=retrieved_at,
        )

    # Dates
    settings = h.get("settings") if isinstance(h.get("settings"), dict) else {}
    reg_start = normalize_iso_date(settings.get("reg_starts_at"))
    reg_end = normalize_iso_date(settings.get("reg_ends_at"))
    event_start = normalize_iso_date(h.get("starts_at"))
    event_end = normalize_iso_date(h.get("ends_at"))
    tz = clean_whitespace(str(h.get("timezone") or ""))

    for fname, val in (
        ("registration_start_date", reg_start),
        ("registration_deadline", reg_end),
        ("event_date", event_start),
        ("event_end_date", event_end),
    ):
        if val != "Unknown":
            fields[fname] = val
            evidence[fname] = make_field_evidence(
                val, source_url, f"{fname}={val} in __NEXT_DATA__", method, retrieved_at=retrieved_at
            )
    if tz:
        fields["timezone_info"] = tz
        evidence["timezone_info"] = make_field_evidence(
            tz, source_url, f"timezone={tz}", method, retrieved_at=retrieved_at
        )

    # Team size
    min_team = h.get("min_team_size") or settings.get("min_team_size")
    max_team = h.get("max_team_size") or settings.get("max_team_size")
    if min_team is not None and max_team is not None:
        ts_val = f"{min_team}-{max_team} members"
        fields["team_size_restrictions"] = ts_val
        evidence["team_size_restrictions"] = make_field_evidence(
            ts_val, source_url, f"Team size {ts_val}", method, retrieved_at=retrieved_at
        )

    # Fee
    is_free = h.get("is_free") if "is_free" in h else settings.get("is_free")
    if is_free is True:
        fields["participation_fee"] = "Free"
        evidence["participation_fee"] = make_field_evidence(
            "Free", source_url, "is_free=true in __NEXT_DATA__", method, retrieved_at=retrieved_at
        )
    elif is_free is False:
        fields["participation_fee"] = "Paid"
        evidence["participation_fee"] = make_field_evidence(
            "Paid", source_url, "is_free=false in __NEXT_DATA__", method, retrieved_at=retrieved_at
        )

    # Prizes from structured prizes list or total_prize
    prizes = h.get("prizes")
    if isinstance(prizes, list) and prizes:
        total = 0.0
        currency = ""
        for p in prizes:
            if not isinstance(p, dict):
                continue
            amt = p.get("amount") or p.get("value")
            if isinstance(amt, (int, float)) and amt > 0:
                total += float(amt)
                if not currency and p.get("currency"):
                    currency = str(p.get("currency")).upper()
        if total > 0:
            amt_str = f"{int(total):,}" if total.is_integer() else f"{total:,.2f}"
            curr_prefix = currency or "INR"
            prize_str = f"{curr_prefix} {amt_str}"
            fields["prize_pool"] = prize_str
            fields["prize_currency"] = curr_prefix
            evidence["prize_pool"] = make_field_evidence(
                prize_str, source_url, f"Structured prizes total: {prize_str}", method, retrieved_at=retrieved_at
            )

    # FAQs inside __NEXT_DATA__
    faqs = h.get("faqs")
    if isinstance(faqs, list) and faqs:
        faq_text = " ".join(
            f"{clean_whitespace(str(f.get('question') or ''))} {clean_whitespace(str(f.get('answer') or ''))}"
            for f in faqs
            if isinstance(f, dict)
        )
        faq_fields, faq_ev = _extract_text_metadata(faq_text, source_url, retrieved_at, method="deterministic_faq")
        for k, v in faq_fields.items():
            if k not in fields:
                fields[k] = v
        for k, ev in faq_ev.items():
            merge_field_evidence(evidence, k, ev)

    return fields, evidence


def _extract_text_metadata(
    text: str, source_url: str, retrieved_at: str, method: str = "deterministic_html"
) -> Tuple[Dict[str, str], Dict[str, FieldEvidence]]:
    """Extract fee, prize, location, mode, team size, eligibility, dates from plain text."""
    fields: Dict[str, str] = {}
    evidence: Dict[str, FieldEvidence] = {}
    if not text:
        return fields, evidence

    # 1. Fee
    for pat in _FREE_FEE_PATTERNS:
        m = pat.search(text)
        if m:
            fields["participation_fee"] = "Free"
            evidence["participation_fee"] = make_field_evidence(
                "Free", source_url, m.group(0), method, retrieved_at=retrieved_at
            )
            break
    if "participation_fee" not in fields:
        m_paid = _PAID_FEE_PATTERN.search(text)
        if m_paid:
            fields["participation_fee"] = "Paid"
            evidence["participation_fee"] = make_field_evidence(
                "Paid", source_url, m_paid.group(0), method, retrieved_at=retrieved_at
            )

    # 2. Prize pool
    for pat in _PRIZE_PATTERNS:
        m = pat.search(text)
        if m:
            raw_prize = clean_whitespace(m.group(1))
            norm_prize, curr = _normalize_currency_amount(raw_prize)
            if norm_prize != "Unknown":
                fields["prize_pool"] = norm_prize
                if curr != "Unknown":
                    fields["prize_currency"] = curr
                evidence["prize_pool"] = make_field_evidence(
                    norm_prize, source_url, m.group(0), method, retrieved_at=retrieved_at
                )
                break

    # 3. Mode
    text_lower = text.lower()
    if re.search(r"\b(?:hybrid\s+mode|hybrid\s+hackathon|mode\s*[:\-–]?\s*hybrid)\b", text_lower):
        fields["participation_mode"] = "Hybrid"
        evidence["participation_mode"] = make_field_evidence(
            "Hybrid", source_url, "Mode: Hybrid", method, retrieved_at=retrieved_at
        )
    elif re.search(r"\b(?:online\s+mode|online\s+hackathon|virtual\s+hackathon|mode\s*[:\-–]?\s*online|happening\s*[:\-–]?\s*online)\b", text_lower):
        fields["participation_mode"] = "Online"
        evidence["participation_mode"] = make_field_evidence(
            "Online", source_url, "Mode: Online", method, retrieved_at=retrieved_at
        )
        fields["location"] = "Online"
        evidence["location"] = make_field_evidence(
            "Online", source_url, "Online event", method, retrieved_at=retrieved_at
        )
    elif re.search(r"\b(?:offline\s+mode|in-?person\s+hackathon|offline\s+hackathon|mode\s*[:\-–]?\s*offline|mode\s*[:\-–]?\s*in-?person)\b", text_lower):
        fields["participation_mode"] = "Offline"
        evidence["participation_mode"] = make_field_evidence(
            "Offline", source_url, "Mode: Offline", method, retrieved_at=retrieved_at
        )

    # 4. Physical location (explicit labels only; never infer from organizer name)
    if fields.get("location") != "Online":
        for pat in _LOCATION_LABEL_PATTERNS:
            m = pat.search(text)
            if m:
                loc_candidate = clean_whitespace(m.group(1)).rstrip(".,;:")
                # Reject non-location noise
                if (
                    loc_candidate
                    and len(loc_candidate) >= 3
                    and not re.match(r"^(?:soon|tba|tbd|online|virtual)$", loc_candidate, re.I)
                    and "organized by" not in loc_candidate.lower()
                ):
                    fields["location"] = loc_candidate
                    evidence["location"] = make_field_evidence(
                        loc_candidate, source_url, m.group(0), method, retrieved_at=retrieved_at
                    )
                    break
                elif loc_candidate.lower() in ("online", "virtual"):
                    fields["location"] = "Online"
                    fields.setdefault("participation_mode", "Online")
                    evidence["location"] = make_field_evidence(
                        "Online", source_url, m.group(0), method, retrieved_at=retrieved_at
                    )
                    break

    # 5. Team size
    for pat in _TEAM_SIZE_PATTERNS:
        m = pat.search(text)
        if m:
            ts_val = clean_whitespace(m.group(1))
            fields["team_size_restrictions"] = ts_val
            evidence["team_size_restrictions"] = make_field_evidence(
                ts_val, source_url, m.group(0), method, retrieved_at=retrieved_at
            )
            break

    # 6. Eligibility
    for pat in _ELIGIBILITY_PATTERNS:
        m = pat.search(text)
        if m:
            elig_val = clean_whitespace(m.group(1))[:160]
            fields["eligibility"] = elig_val
            evidence["eligibility"] = make_field_evidence(
                elig_val, source_url, m.group(0), method, retrieved_at=retrieved_at
            )
            break

    # 7. Deadlines
    for pat in _DEADLINE_PATTERNS:
        m = pat.search(text)
        if m:
            iso = normalize_iso_date(m.group(1))
            if iso != "Unknown":
                fields["registration_deadline"] = iso
                evidence["registration_deadline"] = make_field_evidence(
                    iso, source_url, m.group(0), method, retrieved_at=retrieved_at
                )
                break

    # 8. PPO / Internship (only when explicitly mentioned)
    for pat in _PPO_PATTERNS:
        m = pat.search(text)
        if m:
            fields["ppo_or_internship"] = "Yes"
            evidence["ppo_or_internship"] = make_field_evidence(
                "Yes", source_url, m.group(0), method, retrieved_at=retrieved_at
            )
            break

    return fields, evidence


def enrich_opportunity_from_page(
    opp: ExtractedOpportunity,
    page: FetchedPage,
    source: Optional[SourceConfig] = None,
    mark_missing_as_not_disclosed: bool = True,
) -> ExtractedOpportunity:
    """Enrich an ExtractedOpportunity deterministically from a fetched official event page."""
    if not page.is_success or not page.has_content:
        return opp

    source_url = page.url or opp.official_source_url
    retrieved_at = utc_now_iso()

    merged_fields: Dict[str, str] = {}
    merged_evidence: Dict[str, FieldEvidence] = dict(opp.field_evidence or {})

    # 1. Devfolio __NEXT_DATA__ if present
    if page.raw_html and "__NEXT_DATA__" in page.raw_html:
        nd_fields, nd_ev = _extract_devfolio_next_data_fields(page.raw_html, source_url, retrieved_at)
        merged_fields.update(nd_fields)
        for k, ev in nd_ev.items():
            merge_field_evidence(merged_evidence, k, ev)

    # 2. Schema.org JSON-LD if present
    if page.raw_html and "application/ld+json" in page.raw_html.lower():
        dummy_src = source or SourceConfig(
            id="detail",
            name="Official Page",
            category=opp.category,
            url=source_url,
        )
        ld_items = SchemaOrgEventExtractor().extract(dummy_src, page)
        if ld_items:
            ld = ld_items[0]
            for fname in ("participation_mode", "participation_fee", "location", "registration_deadline", "event_date"):
                val = getattr(ld, fname, "Unknown")
                if val not in ("Unknown", "", None):
                    if fname not in merged_fields:
                        merged_fields[fname] = val
                    merge_field_evidence(
                        merged_evidence,
                        fname,
                        make_field_evidence(
                            val, source_url, ld.evidence_snippet, "deterministic_json_ld", retrieved_at=retrieved_at
                        ),
                    )

    # 3. HTML / Plain text aliases (only fill fields not already extracted from structured data on this same page)
    text_source = page.text or ""
    txt_fields, txt_ev = _extract_text_metadata(text_source, source_url, retrieved_at, method="deterministic_html")
    for k, v in txt_fields.items():
        if k not in merged_fields:
            merged_fields[k] = v
            if k in txt_ev:
                merge_field_evidence(merged_evidence, k, txt_ev[k])

    # Apply merged fields back to opp, respecting conflict detection
    for fname, val in merged_fields.items():
        if not hasattr(opp, fname) or val in ("Unknown", "", None):
            continue
        cur_val = getattr(opp, fname, "Unknown")
        ev = merged_evidence.get(fname)
        if ev and ev.status == FieldVerificationStatus.CONFLICTING_EVIDENCE.value:
            setattr(opp, fname, ev.value or cur_val)
        elif cur_val in ("Unknown", "", None):
            setattr(opp, fname, val)

    # Mark checked-but-absent fields as NOT_DISCLOSED when official page was successfully inspected
    if mark_missing_as_not_disclosed:
        for fname in ("location", "participation_mode", "participation_fee", "prize_pool", "registration_deadline", "ppo_or_internship"):
            cur_val = getattr(opp, fname, "Unknown")
            if cur_val in ("Unknown", "", None) and fname not in merged_evidence:
                merged_evidence[fname] = make_field_evidence(
                    None,
                    source_url,
                    "Official source page checked; field not disclosed.",
                    "deterministic_html",
                    status=FieldVerificationStatus.NOT_DISCLOSED.value,
                    retrieved_at=retrieved_at,
                    confidence=1.0,
                )

    opp.field_evidence = merged_evidence
    return opp
