"""Base protocols, HTML helpers, and URL/date utilities for deterministic extraction (OS-014)."""

from __future__ import annotations

import datetime
import re
import urllib.parse
from html.parser import HTMLParser
from typing import Dict, List, Optional, Protocol, Tuple, runtime_checkable

from app.ai.schemas.opportunity_output import ExtractedOpportunity
from app.ai.validators.evidence_validator import _is_sunset_domain
from app.opportunities.enums import FieldVerificationStatus
from app.opportunities.schemas import FieldEvidence
from app.research.browser import FetchedPage
from app.sources.registry import SourceConfig
from app.utils.dates import parse_date
from app.utils.text import clean_whitespace
from app.utils.urls import is_safe_url_reference as is_safe_url


@runtime_checkable
class DeterministicExtractor(Protocol):
    """Protocol for deterministic, evidence-backed opportunity extractors."""

    def can_extract(self, source: SourceConfig, page: FetchedPage) -> bool:
        """Return True if this extractor applies to the given source/page."""
        ...

    def extract(self, source: SourceConfig, page: FetchedPage) -> List[ExtractedOpportunity]:
        """Extract grounded opportunity candidates from the fetched page."""
        ...


def resolve_safe_url(raw_url: str, base_url: str) -> str:
    """Resolve a potentially relative URL against base_url and enforce SSRF/sunset safety."""
    if not raw_url or not isinstance(raw_url, str):
        return ""
    cleaned = raw_url.strip()
    if not cleaned or cleaned.startswith(("#", "javascript:", "mailto:", "tel:")):
        return ""
    joined = urllib.parse.urljoin(base_url, cleaned) if base_url else cleaned
    if not is_safe_url(joined) or _is_sunset_domain(joined):
        return ""
    return joined


def normalize_iso_date(raw_date: Optional[str]) -> str:
    """Normalize a date string into YYYY-MM-DD or 'Unknown'."""
    if not raw_date or not isinstance(raw_date, str):
        return "Unknown"
    cleaned = clean_whitespace(raw_date)
    if not cleaned or cleaned.lower() in ("unknown", "tba", "tbd", "n/a", "none"):
        return "Unknown"
    # Strip trailing ordinal suffixes like 1st, 2nd, 3rd, 4th
    cleaned_no_ord = re.sub(r"\b(\d{1,2})(st|nd|rd|th)\b", r"\1", cleaned, flags=re.I)
    dt = parse_date(cleaned_no_ord)
    if dt is not None:
        return dt.strftime("%Y-%m-%d")
    return "Unknown"


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def make_field_evidence(
    value: Optional[str],
    source_url: str,
    excerpt: str,
    method: str,
    status: str = FieldVerificationStatus.VERIFIED_VALUE.value,
    retrieved_at: Optional[str] = None,
    confidence: float = 0.95,
) -> FieldEvidence:
    """Create a FieldEvidence record with bounded excerpt."""
    return FieldEvidence(
        value=value,
        source_url=source_url or "",
        evidence_excerpt=clean_whitespace(excerpt or "")[:280],
        retrieved_at=retrieved_at or utc_now_iso(),
        extraction_method=method,
        status=status,
        confidence=confidence,
    )


def _normalize_for_conflict(val: str) -> str:
    return re.sub(r"[\s,]+", " ", (val or "").strip().lower())


def merge_field_evidence(
    evidence_map: Dict[str, FieldEvidence],
    field_name: str,
    incoming: FieldEvidence,
) -> None:
    """Merge incoming FieldEvidence into evidence_map, detecting conflicts without silent overwrites."""
    existing = evidence_map.get(field_name)
    if existing is None:
        evidence_map[field_name] = incoming
        return

    v_status = FieldVerificationStatus.VERIFIED_VALUE.value
    c_status = FieldVerificationStatus.CONFLICTING_EVIDENCE.value

    if existing.status == c_status:
        return

    if existing.status == v_status:
        if incoming.status != v_status:
            return
        if existing.value and incoming.value and _normalize_for_conflict(existing.value) != _normalize_for_conflict(incoming.value):
            evidence_map[field_name] = FieldEvidence(
                value=f"{existing.value} (vs {incoming.value})",
                source_url=existing.source_url or incoming.source_url,
                evidence_excerpt=(
                    f"Conflict: [{existing.source_url}]='{existing.value}' vs "
                    f"[{incoming.source_url}]='{incoming.value}'"
                )[:280],
                retrieved_at=incoming.retrieved_at or existing.retrieved_at,
                extraction_method=f"{existing.extraction_method}+{incoming.extraction_method}",
                status=c_status,
                confidence=0.5,
            )
        return

    if incoming.status == v_status:
        evidence_map[field_name] = incoming
    elif existing.status == FieldVerificationStatus.NOT_FOUND.value and incoming.status in (
        FieldVerificationStatus.NOT_DISCLOSED.value,
        FieldVerificationStatus.SOURCE_BLOCKED.value,
    ):
        evidence_map[field_name] = incoming


class AnchorHTMLParser(HTMLParser):
    """Extracts (href, text) pairs for all <a> tags in an HTML document."""

    def __init__(self) -> None:
        super().__init__()
        self.anchors: List[Tuple[str, str]] = []
        self._in_a = False
        self._current_href = ""
        self._chunks: List[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_lower = tag.lower()
        if tag_lower in ("script", "style", "noscript", "svg"):
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return
        if tag_lower == "a":
            self._in_a = True
            self._current_href = ""
            self._chunks = []
            for k, v in attrs:
                if k.lower() == "href" and v:
                    self._current_href = v.strip()

    def handle_endtag(self, tag: str) -> None:
        tag_lower = tag.lower()
        if tag_lower in ("script", "style", "noscript", "svg") and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if tag_lower == "a" and self._in_a:
            text = clean_whitespace(" ".join(self._chunks))
            if self._current_href:
                self.anchors.append((self._current_href, text))
            self._in_a = False
            self._current_href = ""
            self._chunks = []

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_a:
            self._chunks.append(data)


class ListItemHTMLParser(HTMLParser):
    """Extracts <li> blocks with their text and contained (href, text) links."""

    def __init__(self) -> None:
        super().__init__()
        self.items: List[Tuple[str, List[Tuple[str, str]]]] = []
        self._li_depth = 0
        self._skip_depth = 0
        self._li_chunks: List[str] = []
        self._li_links: List[Tuple[str, str]] = []
        self._in_a = False
        self._a_href = ""
        self._a_chunks: List[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_lower = tag.lower()
        if tag_lower in ("script", "style", "noscript", "svg"):
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return
        if tag_lower == "li":
            if self._li_depth == 0:
                self._li_chunks = []
                self._li_links = []
            self._li_depth += 1
        elif tag_lower == "a" and self._li_depth > 0:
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
            if self._a_href:
                self._li_links.append((self._a_href, a_text))
            self._in_a = False
            self._a_href = ""
            self._a_chunks = []
        elif tag_lower == "li" and self._li_depth > 0:
            self._li_depth -= 1
            if self._li_depth == 0:
                full_text = clean_whitespace(" ".join(self._li_chunks))
                if full_text:
                    self.items.append((full_text, list(self._li_links)))
                self._li_chunks = []
                self._li_links = []

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._li_depth > 0:
            self._li_chunks.append(data)
            if self._in_a:
                self._a_chunks.append(data)
