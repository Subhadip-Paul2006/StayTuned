"""Source-specific deterministic extraction adapters (OS-014)."""

from __future__ import annotations

import datetime
import json
import logging
import re
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Tuple

from app.ai.schemas.opportunity_output import ExtractedOpportunity
from app.opportunities.schemas import FieldEvidence
from app.research.browser import FetchedPage
from app.research.extractors.base import (
    AnchorHTMLParser,
    ListItemHTMLParser,
    make_field_evidence,
    normalize_iso_date,
    resolve_safe_url,
    utc_now_iso,
)
from app.research.extractors.detail_page import (
    _format_location_parts,
    _normalize_currency_amount,
    enrich_opportunity_from_page,
)
from app.sources.registry import SourceConfig
from app.utils.dates import get_current_time
from app.utils.text import clean_whitespace

logger = logging.getLogger("opportunity_scout.research.extractors.adapters")

_NEXT_DATA_RE = re.compile(
    r'<script[^>]*id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)

_ADDRESS_SPLIT_RE = re.compile(
    r"\s*[|•—]\s*([^|•—]+,\s*[^|•—]+,\s*(?:India|USA|United States|UK|United Kingdom|Singapore|Canada|Australia|Germany|UAE|Kerala|Karnataka|Maharashtra|Tamil Nadu|Delhi|Telangana)[^|•—]*)$",
    re.IGNORECASE,
)
_ADDRESS_SUFFIX_RE = re.compile(
    r"(?:^|\s*[|\-•]\s*|\s+)([A-Z][^,|]{2,60},\s*[A-Z][^,|]{2,40},\s*(?:India|USA|United States|UK|United Kingdom|Singapore|Canada|Australia|Germany|UAE|Kerala|Karnataka|Maharashtra|Tamil Nadu|Delhi|Telangana)[^|]*)$",
    re.IGNORECASE,
)


def _sanitize_title_and_location(
    raw_title: str,
    existing_location: str = "Unknown",
) -> Tuple[str, str]:
    """Separate embedded address/venue suffixes from event titles without inferring mode."""
    title = clean_whitespace(raw_title or "")
    loc = existing_location or "Unknown"
    if not title:
        return "", loc

    m = _ADDRESS_SPLIT_RE.search(title) or _ADDRESS_SUFFIX_RE.search(title)
    if m:
        candidate_addr = clean_whitespace(m.group(1))
        prefix = clean_whitespace(title[: m.start()].rstrip("|-•— ,"))
        if prefix and len(prefix) >= 3:
            title = prefix
            if loc in ("Unknown", "", None):
                loc = candidate_addr

    if len(title) > 120:
        title = title[:120].rsplit(" ", 1)[0].strip() or title[:120]
    return title, loc


class DevfolioExtractor:
    """Deterministic extractor for Devfolio (__NEXT_DATA__ dehydratedState JSON)."""

    _BUCKETS = (
        ("open_hackathons", "open"),
        ("upcoming_hackathons", "upcoming"),
        ("featured_hackathons", "featured"),
        ("past_hackathons", "past"),
    )

    def can_extract(self, source: SourceConfig, page: FetchedPage) -> bool:
        target = f"{source.id} {page.url} {source.url}".lower()
        return ("devfolio" in target) and bool(page.raw_html and "__NEXT_DATA__" in page.raw_html)

    def extract(self, source: SourceConfig, page: FetchedPage) -> List[ExtractedOpportunity]:
        if not page.raw_html:
            return []

        match = _NEXT_DATA_RE.search(page.raw_html)
        if not match:
            return []

        try:
            payload = json.loads(match.group(1))
        except Exception as exc:
            logger.warning("Devfolio __NEXT_DATA__ JSON parse failed: %s", exc)
            return []

        queries = (
            payload.get("props", {})
            .get("pageProps", {})
            .get("dehydratedState", {})
            .get("queries", [])
        )
        if not isinstance(queries, list):
            return []

        results: List[ExtractedOpportunity] = []
        seen_slugs: set[str] = set()
        retrieved_at = utc_now_iso()

        for query in queries:
            state_data = query.get("state", {}).get("data", {}) if isinstance(query, dict) else {}
            if not isinstance(state_data, dict):
                continue

            for bucket_key, bucket_label in self._BUCKETS:
                items = state_data.get(bucket_key)
                if not isinstance(items, list):
                    continue

                for item in items:
                    if not isinstance(item, dict):
                        continue
                    title = clean_whitespace(str(item.get("name") or ""))
                    slug = clean_whitespace(str(item.get("slug") or ""))
                    if not title or not slug or not re.match(r"^[a-zA-Z0-9-]+$", slug):
                        continue
                    if slug in seen_slugs:
                        continue
                    seen_slugs.add(slug)

                    official_url = resolve_safe_url(f"https://{slug}.devfolio.co/", source.url)
                    if not official_url:
                        continue

                    is_online = item.get("is_online")
                    if is_online is True:
                        mode = "Online"
                        subtype = "online_hackathon"
                    elif is_online is False:
                        mode = "Offline"
                        subtype = "offline_hackathon"
                    else:
                        mode = "Unknown"
                        subtype = source.opportunity_subtype

                    city = clean_whitespace(str(item.get("city") or "")) or "Unknown"
                    state = clean_whitespace(str(item.get("state") or "")) or "Unknown"
                    country = clean_whitespace(str(item.get("country") or "")) or "Unknown"
                    venue = clean_whitespace(str(item.get("venue") or "")) or "Unknown"
                    if mode == "Online":
                        loc_str = "Online"
                    else:
                        loc_str = _format_location_parts(
                            venue="" if venue == "Unknown" else venue,
                            city="" if city == "Unknown" else city,
                            state="" if state == "Unknown" else state,
                            country="" if country == "Unknown" else country,
                        )
                        if loc_str == "Unknown":
                            raw_loc = clean_whitespace(str(item.get("location") or ""))
                            if raw_loc and raw_loc.lower() not in ("unknown", "none", "tba"):
                                loc_str = raw_loc

                    settings = item.get("settings") if isinstance(item.get("settings"), dict) else {}
                    reg_start = normalize_iso_date(settings.get("reg_starts_at"))
                    reg_end = normalize_iso_date(settings.get("reg_ends_at"))
                    event_start = normalize_iso_date(item.get("starts_at"))
                    event_end = normalize_iso_date(item.get("ends_at"))
                    tz_info = clean_whitespace(str(item.get("timezone") or "")) or "Unknown"

                    min_team = item.get("min_team_size") or settings.get("min_team_size")
                    max_team = item.get("max_team_size") or settings.get("max_team_size")
                    team_size = (
                        f"{min_team}-{max_team} members"
                        if min_team is not None and max_team is not None
                        else "Unknown"
                    )

                    is_free = item.get("is_free") if "is_free" in item else settings.get("is_free")
                    fee = "Free" if is_free is True else ("Paid" if is_free is False else "Unknown")

                    themes_raw = item.get("themes") if isinstance(item.get("themes"), list) else []
                    theme_names = [
                        clean_whitespace(str(t.get("theme", {}).get("name") or ""))
                        for t in themes_raw
                        if isinstance(t, dict) and isinstance(t.get("theme"), dict)
                    ]
                    theme_names = [t for t in theme_names if t]

                    evidence_parts = [f"{title} (Devfolio)"]
                    if bucket_label == "past":
                        evidence_parts.append("Past event / event ended.")
                    elif bucket_label == "open" and reg_end != "Unknown":
                        evidence_parts.append(f"Registration open until {reg_end}.")
                    elif bucket_label == "upcoming" and reg_start != "Unknown":
                        evidence_parts.append(f"Registration starts on {reg_start}.")
                    if event_start != "Unknown":
                        evidence_parts.append(f"Event date: {event_start}.")
                    if theme_names:
                        evidence_parts.append(f"Themes: {', '.join(theme_names[:4])}.")

                    field_ev: Dict[str, FieldEvidence] = {}
                    method = "deterministic_next_data"
                    for fname, fval in (
                        ("participation_mode", mode),
                        ("location", loc_str),
                        ("participation_fee", fee),
                        ("team_size_restrictions", team_size),
                        ("registration_start_date", reg_start),
                        ("registration_deadline", reg_end),
                        ("event_date", event_start),
                        ("event_end_date", event_end),
                        ("timezone_info", tz_info),
                    ):
                        if fval != "Unknown":
                            field_ev[fname] = make_field_evidence(
                                fval,
                                official_url,
                                f"{fname}={fval} from Devfolio __NEXT_DATA__",
                                method,
                                retrieved_at=retrieved_at,
                            )

                    results.append(
                        ExtractedOpportunity(
                            title=title,
                            category=source.category,
                            opportunity_subtype=subtype,
                            participation_mode=mode,
                            participation_fee=fee,
                            geography=source.geographic_coverage,
                            team_size_restrictions=team_size,
                            location=loc_str,
                            city=city,
                            state=state,
                            country=country,
                            venue=venue,
                            registration_start_date=reg_start,
                            registration_deadline=reg_end,
                            event_date=event_start,
                            event_end_date=event_end,
                            timezone_info=tz_info,
                            official_source_url=official_url,
                            evidence_snippet=" ".join(evidence_parts),
                            field_evidence=field_ev,
                        )
                    )

        # Single-event Devfolio page fallback (e.g., https://abhyudaya.devfolio.co/overview)
        if not results:
            pp = payload.get("props", {}).get("pageProps", {})
            single_h = pp.get("hackathon") or pp.get("hackathonData") or pp.get("event")
            if not isinstance(single_h, dict):
                for q in queries:
                    sd = q.get("state", {}).get("data") if isinstance(q, dict) else None
                    if isinstance(sd, dict) and sd.get("name"):
                        single_h = sd
                        break
            if isinstance(single_h, dict) and single_h.get("name"):
                title = clean_whitespace(str(single_h.get("name") or ""))
                official_url = page.url or source.url
                opp = ExtractedOpportunity(
                    title=title,
                    category=source.category,
                    opportunity_subtype=source.opportunity_subtype,
                    geography=source.geographic_coverage,
                    official_source_url=official_url,
                    evidence_snippet=f"{title} (Devfolio)",
                )
                enrich_opportunity_from_page(opp, page, source=source)
                results.append(opp)

        return results


class HackIndiaExtractor:
    """Deterministic extractor for HackIndia listing cards."""

    _EVENT_HREF_RE = re.compile(r"^/(20\d{2}/[^/?#]+|hackathons/[^/?#]+)$", re.IGNORECASE)
    _EXCLUDED_PATHS = {"/hackathons", "/hackathons/past"}

    def can_extract(self, source: SourceConfig, page: FetchedPage) -> bool:
        target = f"{source.id} {page.url} {source.url}".lower()
        return ("hackindia" in target) and bool(page.raw_html)

    def extract(self, source: SourceConfig, page: FetchedPage) -> List[ExtractedOpportunity]:
        if not page.raw_html:
            return []

        base_url = page.url or source.url
        parser = AnchorHTMLParser()
        try:
            parser.feed(page.raw_html)
        except Exception:
            return []

        results: List[ExtractedOpportunity] = []
        seen_urls: set[str] = set()

        for href, raw_text in parser.anchors:
            parsed_path = re.sub(r"^https?://[^/]+", "", href.strip(), flags=re.I)
            if parsed_path.lower() in self._EXCLUDED_PATHS:
                continue
            if not self._EVENT_HREF_RE.match(parsed_path):
                continue

            official_url = resolve_safe_url(href, base_url)
            if not official_url or official_url in seen_urls:
                continue
            seen_urls.add(official_url)

            text = clean_whitespace(raw_text)
            if not text or len(text) < 5:
                continue

            # Extract year hint from URL if present (e.g. /2026/...)
            year_match = re.search(r"/(20\d{2})/", parsed_path)
            year_hint = year_match.group(1) if year_match else str(get_current_time().year)

            # Mode detection
            text_lower = text.lower()
            if "virtual" in text_lower or "online" in text_lower:
                mode = "Online"
            elif "hybrid" in text_lower:
                mode = "Hybrid"
            elif "in-person" in text_lower or "offline" in text_lower:
                mode = "Offline"
            else:
                mode = "Unknown"

            # Deadline & event date extraction
            reg_deadline = "Unknown"
            event_date = "Unknown"
            ends_match = re.search(r"\bends\s+([A-Za-z]{3,9}\s+\d{1,2}(?:,\s*\d{4})?)", text, re.I)
            if ends_match:
                candidate = ends_match.group(1)
                if not re.search(r"\d{4}", candidate):
                    candidate = f"{candidate}, {year_hint}"
                reg_deadline = normalize_iso_date(candidate)

            range_match = re.search(
                r"([A-Za-z]{3,9}\s+\d{1,2})\s*[–\-—]\s*([A-Za-z]{3,9}\s+\d{1,2}),\s*(\d{4})",
                text,
            )
            if range_match:
                start_str = f"{range_match.group(1)}, {range_match.group(3)}"
                end_str = f"{range_match.group(2)}, {range_match.group(3)}"
                event_date = normalize_iso_date(start_str)
                if reg_deadline == "Unknown":
                    reg_deadline = normalize_iso_date(end_str)

            # Clean title by stripping leading status badges and trailing mode/date block
            title = text
            title = re.sub(
                r"^(?:Live now\s*·\s*ends\s+[A-Za-z]+\s+\d{1,2}|Registration open|Registration closed|Coming soon|Ended)\s*",
                "",
                title,
                flags=re.I,
            )
            title = re.sub(
                r"\s*(?:Virtual|Online|Hybrid|In-Person|Offline)\s*·\s*.*$",
                "",
                title,
                flags=re.I,
            ).strip()
            if not title:
                title = text[:120]

            evidence = text
            if "live now" in text_lower and "registration open" not in text_lower:
                evidence = f"Registration open. {text}"

            # Fee & prize extraction from card text if explicitly present
            fee = "Free" if re.search(r"\bfree\b", text_lower) else "Unknown"
            prize_pool = "Unknown"
            prize_match = re.search(
                r"(?:prizes?\s*(?:worth|pool)?\s*[:\-–]?\s*)((?:₹|INR|Rs\.?|\$|USD)\s*[\d,]+(?:\.\d+)?(?:\s*[kKmM]|\s*(?:Lakhs?|Cr))?)",
                text,
                re.I,
            )
            if prize_match:
                prize_pool, _ = _normalize_currency_amount(prize_match.group(1))

            results.append(
                ExtractedOpportunity(
                    title=title,
                    category=source.category,
                    opportunity_subtype=source.opportunity_subtype,
                    participation_mode=mode,
                    participation_fee=fee,
                    geography=source.geographic_coverage,
                    location="Online" if mode == "Online" else "Unknown",
                    prize_pool=prize_pool,
                    registration_deadline=reg_deadline,
                    event_date=event_date,
                    official_source_url=official_url,
                    evidence_snippet=evidence,
                )
            )

        return results


class UnstopExtractor:
    """Deterministic extractor for Unstop hackathon/competition listing cards."""

    _CARD_HREF_RE = re.compile(r"/(?:hackathons|competitions)/[^/?#]+-\d+", re.IGNORECASE)

    def can_extract(self, source: SourceConfig, page: FetchedPage) -> bool:
        target = f"{source.id} {page.url} {source.url}".lower()
        return ("unstop" in target) and bool(page.raw_html)

    def extract(self, source: SourceConfig, page: FetchedPage) -> List[ExtractedOpportunity]:
        if not page.raw_html:
            return []

        base_url = page.url or source.url
        parser = AnchorHTMLParser()
        try:
            parser.feed(page.raw_html)
        except Exception:
            return []

        results: List[ExtractedOpportunity] = []
        seen_urls: set[str] = set()
        now = get_current_time()

        for href, raw_text in parser.anchors:
            if not self._CARD_HREF_RE.search(href):
                continue

            official_url = resolve_safe_url(href, base_url)
            if not official_url or official_url in seen_urls:
                continue

            text = clean_whitespace(raw_text)
            if not text or len(text) < 10:
                continue
            seen_urls.add(official_url)

            title_raw = re.split(
                r"\s+(?:\d+\s*-\s*\d+\s*Members?|\d+\s+Fee\b|Posted\s+[A-Za-z]{3}\s+\d{1,2})",
                text,
                maxsplit=1,
                flags=re.I,
            )[0].strip()
            if not title_raw:
                title_raw = text[:120]
            loc_init = "Online" if "online" in text.lower() else "Unknown"
            title, extracted_loc = _sanitize_title_and_location(title_raw, loc_init)

            # Team size
            team_match = re.search(r"(\d+\s*-\s*\d+\s*Members?)", text, re.I)
            team_size = clean_whitespace(team_match.group(1)) if team_match else "Unknown"

            # Fee
            if re.search(r"\b\d+\s+Fee\b", text, re.I):
                fee = "Paid"
            elif re.search(r"\bFree\b", text, re.I):
                fee = "Free"
            else:
                fee = "Unknown"

            # Mode
            text_lower = text.lower()
            if "online" in text_lower:
                mode = "Online"
            elif "hybrid" in text_lower:
                mode = "Hybrid"
            elif "offline" in text_lower or "campus" in text_lower or "institute" in text_lower:
                mode = "Offline"
            else:
                mode = "Unknown"

            # Prize
            prize_match = re.search(
                r"Prizes?\s+worth\s+([\d,]+(?:\s*(?:Lakhs?|Cr|USD|\$|₹|INR))?|(?:₹|INR|\$|USD)\s*[\d,]+(?:\s*(?:Lakhs?|Cr))?)",
                text,
                re.I,
            )
            prize_pool = clean_whitespace(prize_match.group(1)) if prize_match else "Unknown"

            # PPO
            ppo = "Yes" if ("pre-placement" in text_lower or "ppo" in text_lower) else "Unknown"

            # Deadline from "N days left" / "Registration closed"
            reg_deadline = "Unknown"
            evidence_prefix = ""
            days_match = re.search(r"\b(\d+)\s+days?\s+left\b", text, re.I)
            if days_match:
                days_left = int(days_match.group(1))
                if days_left > 0:
                    reg_deadline = (now + datetime.timedelta(days=days_left)).strftime("%Y-%m-%d")
                    evidence_prefix = "Registration open. "
                else:
                    evidence_prefix = "Registration closed. "
            elif "registration closed" in text_lower or "expired" in text_lower:
                evidence_prefix = "Registration closed. "

            results.append(
                ExtractedOpportunity(
                    title=title,
                    category=source.category,
                    opportunity_subtype=source.opportunity_subtype,
                    participation_mode=mode,
                    participation_fee=fee,
                    ppo_or_internship=ppo,
                    geography=source.geographic_coverage,
                    team_size_restrictions=team_size,
                    location=extracted_loc if extracted_loc != "Unknown" else ("Online" if mode == "Online" else "Unknown"),
                    prize_pool=prize_pool,
                    registration_deadline=reg_deadline,
                    official_source_url=official_url,
                    evidence_snippet=f"{evidence_prefix}{text}",
                )
            )

        return results


class _Hack2SkillCardParser(HTMLParser):
    """Captures Hack2Skill event links together with their enclosing card container text."""

    _CONTAINER_TAGS = {"div", "li", "article", "section"}

    def __init__(self) -> None:
        super().__init__()
        self.cards: List[Tuple[str, str, str]] = []  # (href, anchor_text, container_text)
        self._stack: List[Tuple[str, List[str]]] = []
        self._in_a = False
        self._a_href = ""
        self._a_chunks: List[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_lower = tag.lower()
        if tag_lower in ("script", "style", "noscript", "svg"):
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return
        if tag_lower in self._CONTAINER_TAGS:
            self._stack.append((tag_lower, []))
        elif tag_lower == "a":
            self._in_a = True
            self._a_href = ""
            self._a_chunks = []
            for k, v in attrs:
                if k.lower() == "href" and v:
                    self._a_href = v.strip()

    def handle_endtag(self, tag: str) -> None:
        tag_lower = tag.lower()
        if tag_lower in ("script", "style", "noscript", "svg") and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if tag_lower == "a" and self._in_a:
            a_text = clean_whitespace(" ".join(self._a_chunks))
            if "/event/" in self._a_href:
                # Walk up to the enclosing card container (<= 450 chars) that includes title + metadata
                container_text = a_text
                for _, chunks in reversed(self._stack):
                    candidate = clean_whitespace(" ".join(chunks))
                    if len(candidate) > 450:
                        break
                    if len(candidate) > len(container_text):
                        container_text = candidate
                self.cards.append((self._a_href, a_text, container_text))
            self._in_a = False
            self._a_href = ""
            self._a_chunks = []
        elif tag_lower in self._CONTAINER_TAGS and self._stack:
            # Pop matching container and propagate its text to parent
            for idx in range(len(self._stack) - 1, -1, -1):
                if self._stack[idx][0] == tag_lower:
                    _, popped_chunks = self._stack.pop(idx)
                    if self._stack:
                        self._stack[-1][1].extend(popped_chunks)
                    break

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_a:
            self._a_chunks.append(data)
        if self._stack:
            self._stack[-1][1].append(data)


class Hack2SkillExtractor:
    """Deterministic extractor for Hack2Skill event cards."""

    def can_extract(self, source: SourceConfig, page: FetchedPage) -> bool:
        target = f"{source.id} {page.url} {source.url}".lower()
        return ("hack2skill" in target) and bool(page.raw_html)

    def extract(self, source: SourceConfig, page: FetchedPage) -> List[ExtractedOpportunity]:
        if not page.raw_html:
            return []

        base_url = page.url or source.url
        parser = _Hack2SkillCardParser()
        try:
            parser.feed(page.raw_html)
        except Exception:
            return []

        results: List[ExtractedOpportunity] = []
        seen_urls: set[str] = set()

        for href, anchor_text, container_text in parser.cards:
            official_url = resolve_safe_url(href, base_url)
            if not official_url or official_url in seen_urls:
                continue

            card = clean_whitespace(f"{container_text} {anchor_text}")
            if not card:
                continue
            seen_urls.add(official_url)

            card_lower = card.lower()

            # Title: text before FREE / PAID / VIRTUAL / HYBRID / IN_PERSON / Registration
            title = re.split(
                r"(?:^|\s+)(?:FREE|PAID)\s*\||\s+(?:VIRTUAL|HYBRID|IN_PERSON)\b|\s+Registration\s+(?:Ends|closed)",
                container_text,
                maxsplit=1,
                flags=re.I,
            )[0].strip()
            if not title or title.lower() in ("register now", "registration closed", "free", "paid"):
                # Fallback to slug if card text had no title
                slug = official_url.rstrip("/").split("/")[-1].split("?")[0]
                title = slug.replace("-", " ").replace("_", " ").strip().title()
            if not title:
                continue

            fee = "Free" if "free" in card_lower else ("Paid" if "paid" in card_lower else "Unknown")
            if "virtual" in card_lower or "online" in card_lower:
                mode = "Online"
            elif "hybrid" in card_lower:
                mode = "Hybrid"
            elif "in_person" in card_lower or "in-person" in card_lower or "offline" in card_lower:
                mode = "Offline"
            else:
                mode = "Unknown"

            reg_deadline = "Unknown"
            date_match = re.search(
                r"Registration\s+Ends\s+on\s+(?:[A-Za-z]{3,9}\s+)?([A-Za-z]{3,9}\s+\d{1,2}\s+\d{4})",
                card,
                re.I,
            )
            if date_match:
                reg_deadline = normalize_iso_date(date_match.group(1))

            prize_pool = "Unknown"
            prize_match = re.search(
                r"(?:prizes?\s*(?:worth|pool)?\s*[:\-–]?\s*)((?:₹|INR|Rs\.?|\$|USD)\s*[\d,]+(?:\.\d+)?(?:\s*[kKmM]|\s*(?:Lakhs?|Cr))?)",
                card,
                re.I,
            )
            if prize_match:
                prize_pool, _ = _normalize_currency_amount(prize_match.group(1))

            results.append(
                ExtractedOpportunity(
                    title=title,
                    category=source.category,
                    opportunity_subtype=source.opportunity_subtype,
                    participation_mode=mode,
                    participation_fee=fee,
                    geography=source.geographic_coverage,
                    location="Online" if mode == "Online" else "Unknown",
                    prize_pool=prize_pool,
                    registration_deadline=reg_deadline,
                    official_source_url=official_url,
                    evidence_snippet=card,
                )
            )

        return results


class UKRIInnovateUKExtractor:
    """Deterministic extractor for UKRI Innovate UK Innovation Funding Service."""

    _COMP_HREF_RE = re.compile(r"/competition/\d+/overview/", re.IGNORECASE)

    def can_extract(self, source: SourceConfig, page: FetchedPage) -> bool:
        target = f"{source.id} {page.url} {source.url}".lower()
        return (
            "ukri_innovate_uk" in target
            or "apply-for-innovation-funding.service.gov.uk" in target
        ) and bool(page.raw_html)

    def extract(self, source: SourceConfig, page: FetchedPage) -> List[ExtractedOpportunity]:
        if not page.raw_html:
            return []

        base_url = page.url or source.url
        parser = ListItemHTMLParser()
        try:
            parser.feed(page.raw_html)
        except Exception:
            return []

        results: List[ExtractedOpportunity] = []
        seen_urls: set[str] = set()

        for li_text, li_links in parser.items:
            comp_link = next(
                ((href, txt) for href, txt in li_links if self._COMP_HREF_RE.search(href)),
                None,
            )
            if not comp_link:
                continue

            href, link_text = comp_link
            official_url = resolve_safe_url(href, base_url)
            if not official_url or official_url in seen_urls:
                continue
            seen_urls.add(official_url)

            title = clean_whitespace(link_text)
            if not title:
                continue

            # Grant amount
            grant_match = re.search(
                r"(?:up to\s+)?(£[\d.,]+\s*(?:million|billion|k)?)",
                li_text,
                re.I,
            )
            grant_amount = clean_whitespace(grant_match.group(1)) if grant_match else "Unknown"

            # Opened / Closes dates
            opened_match = re.search(r"Opened:\s*(\d{1,2}\s+[A-Za-z]+\s+\d{4})", li_text, re.I)
            closes_match = re.search(r"Closes:\s*(\d{1,2}\s+[A-Za-z]+\s+\d{4})", li_text, re.I)
            reg_start = normalize_iso_date(opened_match.group(1)) if opened_match else "Unknown"
            reg_deadline = normalize_iso_date(closes_match.group(1)) if closes_match else "Unknown"

            # Eligibility snippet
            elig_match = re.search(
                r"Eligibility\s+(.*?)(?:Open now|Opening soon|Closed|Opened:|Closes:|$)",
                li_text,
                re.I,
            )
            eligibility = (
                clean_whitespace(elig_match.group(1))[:200]
                if elig_match and clean_whitespace(elig_match.group(1))
                else "Unknown"
            )

            evidence = li_text
            if "open now" in li_text.lower() and "open call" not in li_text.lower():
                evidence = f"Open call. {li_text}"

            results.append(
                ExtractedOpportunity(
                    title=title,
                    category=source.category or "grants",
                    opportunity_subtype="funding_competition" if "competition" in (source.opportunity_subtype or "").lower() else (source.opportunity_subtype or "grant"),
                    participation_mode="Not applicable",
                    eligibility=eligibility,
                    geography=source.geographic_coverage or "UK",
                    location="Not applicable",
                    grant_amount=grant_amount,
                    prize_pool="Unknown",
                    registration_start_date=reg_start,
                    registration_deadline=reg_deadline,
                    official_source_url=official_url,
                    evidence_snippet=evidence[:500],
                )
            )

        return results


class SemanticListingExtractor:
    """Deterministic extractor for official government, startup, and ideathon portals."""

    _SUPPORTED_IDS = frozenset(
        {
            "innovate_india_mygov",
            "birac_cfp",
            "dst_nidhi",
            "aim_gov",
            "idex_challenges",
            "startup_india",
            "techstars",
            "ycombinator",
            "eic_europe",
            "usagov_challenges",
            "nasa_challenges",
            "australia_business_grants",
            "impact_canada",
            "japan_nedo_dtsu",
            "korea_kstartup",
            "hackculture",
        }
    )

    _OPP_KEYWORDS = (
        "challenge",
        "grant",
        "call for",
        "proposal",
        "accelerator",
        "apply",
        "ideathon",
        "innovation",
        "hackathon",
        "cohort",
        "fund",
        "pitch",
        "fellowship",
        "competition",
        "scheme",
        "nidhi",
        "birac",
        "idex",
        "incubator",
    )

    _NAV_NOISE = (
        "login",
        "sign in",
        "sign up",
        "register account",
        "privacy policy",
        "terms of service",
        "cookie",
        "contact us",
        "about us",
        "read more",
        "learn more",
        "view all",
        "skip to content",
    )

    _DATE_RE = re.compile(
        r"(?:last\s+date|deadline|closes?\s+on|apply\s+by|ends?\s+on|closing\s+date)\s*[:\-–]?\s*"
        r"(\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}|\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{4})",
        re.IGNORECASE,
    )

    def can_extract(self, source: SourceConfig, page: FetchedPage) -> bool:
        return source.id.lower() in self._SUPPORTED_IDS and bool(page.raw_html)

    def extract(self, source: SourceConfig, page: FetchedPage) -> List[ExtractedOpportunity]:
        if not page.raw_html:
            return []

        base_url = page.url or source.url
        parser = AnchorHTMLParser()
        try:
            parser.feed(page.raw_html)
        except Exception:
            return []

        results: List[ExtractedOpportunity] = []
        seen_urls: set[str] = set()

        for href, raw_text in parser.anchors:
            official_url = resolve_safe_url(href, base_url)
            if not official_url or official_url in seen_urls:
                continue

            text = clean_whitespace(raw_text)
            if not text or len(text) < 12:
                continue

            combined_lower = f"{text} {official_url}".lower()
            if any(noise == text.lower() or text.lower().startswith(noise) for noise in self._NAV_NOISE):
                continue
            if not any(kw in combined_lower for kw in self._OPP_KEYWORDS):
                continue

            seen_urls.add(official_url)
            title, loc = _sanitize_title_and_location(text)
            if not title or len(title) < 6:
                continue
            from app.freshness.checker import is_generic_cta_title
            if is_generic_cta_title(title):
                continue

            date_match = self._DATE_RE.search(text)
            reg_deadline = normalize_iso_date(date_match.group(1)) if date_match else "Unknown"

            # Never infer OPEN merely because a link exists; preserve explicit evidence only
            evidence = text[:500]
            if reg_deadline != "Unknown" and "open" not in combined_lower and "deadline" not in combined_lower:
                evidence = f"Deadline {reg_deadline}. {evidence}"

            results.append(
                ExtractedOpportunity(
                    title=title,
                    category=source.category,
                    opportunity_subtype=source.opportunity_subtype,
                    geography=source.geographic_coverage or "Global",
                    location=loc,
                    registration_deadline=reg_deadline,
                    official_source_url=official_url,
                    evidence_snippet=evidence[:500],
                )
            )
            if len(results) >= 15:
                break

        return results
