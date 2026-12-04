"""Generic JSON-LD / Schema.org structured-data extractor (OS-014)."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List

from app.ai.schemas.opportunity_output import ExtractedOpportunity
from app.research.browser import FetchedPage
from app.research.extractors.base import normalize_iso_date, resolve_safe_url
from app.sources.registry import SourceConfig
from app.utils.text import clean_whitespace

logger = logging.getLogger("opportunity_scout.research.extractors.structured_data")

_LD_JSON_RE = re.compile(
    r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)

_EVENT_TYPES = {
    "event",
    "hackathon",
    "businessevent",
    "educationevent",
    "socialevent",
    "grant",
}


class SchemaOrgEventExtractor:
    """Extracts Schema.org Event/Hackathon/Grant objects from <script type='application/ld+json'>."""

    def can_extract(self, source: SourceConfig, page: FetchedPage) -> bool:
        return bool(page.raw_html and "application/ld+json" in page.raw_html.lower())

    def extract(self, source: SourceConfig, page: FetchedPage) -> List[ExtractedOpportunity]:
        if not page.raw_html:
            return []

        base_url = page.url or source.url
        results: List[ExtractedOpportunity] = []
        seen_keys: set[str] = set()

        for raw_block in _LD_JSON_RE.findall(page.raw_html):
            block = raw_block.strip()
            if not block:
                continue
            try:
                payload = json.loads(block)
            except Exception:
                continue

            for node in self._iter_event_nodes(payload):
                title = clean_whitespace(str(node.get("name") or ""))
                if not title:
                    continue

                raw_url = str(node.get("url") or "")
                official_url = resolve_safe_url(raw_url, base_url) or (
                    base_url if resolve_safe_url(base_url, base_url) else ""
                )
                if not official_url:
                    continue

                dedup_key = f"{title.lower()}|{official_url.lower()}"
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)

                # Participation mode & location
                mode = "Unknown"
                location_str = "Unknown"
                att_mode = str(node.get("eventAttendanceMode") or "").lower()
                if "online" in att_mode:
                    mode = "Online"
                elif "mixed" in att_mode:
                    mode = "Hybrid"
                elif "offline" in att_mode:
                    mode = "Offline"

                loc = node.get("location")
                if isinstance(loc, dict):
                    loc_type = str(loc.get("@type") or "").lower()
                    if "virtuallocation" in loc_type:
                        if mode == "Unknown":
                            mode = "Online"
                        location_str = "Online"
                    else:
                        if mode == "Unknown":
                            mode = "Offline"
                        loc_name = clean_whitespace(str(loc.get("name") or ""))
                        addr = loc.get("address")
                        if isinstance(addr, dict):
                            city = clean_whitespace(
                                str(addr.get("addressLocality") or addr.get("addressCountry") or "")
                            )
                            location_str = loc_name or city or "Unknown"
                        elif isinstance(addr, str) and addr.strip():
                            location_str = loc_name or clean_whitespace(addr)
                        elif loc_name:
                            location_str = loc_name

                # Dates & offers
                start_date = normalize_iso_date(node.get("startDate"))
                end_date = normalize_iso_date(node.get("endDate"))
                reg_deadline = "Unknown"
                fee = "Unknown"

                offers = node.get("offers")
                if isinstance(offers, list) and offers:
                    offers = offers[0]
                if isinstance(offers, dict):
                    # Offer.validThrough bounds the offer, not necessarily the
                    # event's registration/application window.
                    price = offers.get("price")
                    if price is not None:
                        try:
                            fee = "Free" if float(str(price)) == 0.0 else "Paid"
                        except ValueError:
                            if str(price).strip().lower() in ("0", "free"):
                                fee = "Free"

                event_status = str(node.get("eventStatus") or "").lower()
                desc = clean_whitespace(str(node.get("description") or ""))
                status_note = ""
                if "cancelled" in event_status or "postponed" in event_status:
                    status_note = "Event cancelled / registration closed."

                evidence_parts = [p for p in (title, desc[:220], status_note) if p]
                if start_date != "Unknown":
                    evidence_parts.append(f"Starts: {start_date}")
                if reg_deadline != "Unknown":
                    evidence_parts.append(f"Deadline: {reg_deadline}")

                results.append(
                    ExtractedOpportunity(
                        title=title,
                        category=("hackathons" if str(node.get("@type", "")).lower() == "hackathon"
                                  else "grants" if str(node.get("@type", "")).lower() == "grant"
                                  else source.category),
                        opportunity_subtype=source.opportunity_subtype,
                        participation_mode=mode,
                        participation_fee=fee,
                        location=location_str,
                        geography=source.geographic_coverage,
                        registration_deadline=reg_deadline,
                        event_date=start_date,
                        official_source_url=official_url,
                        evidence_snippet=clean_whitespace(" | ".join(evidence_parts)),
                    )
                )

                from app.research.extractors.structured_evidence import ground_structured_fields
                ground_structured_fields(results[-1], page)

        return results

    def _iter_event_nodes(self, payload: Any) -> List[Dict[str, Any]]:
        nodes: List[Dict[str, Any]] = []
        if isinstance(payload, list):
            for item in payload:
                nodes.extend(self._iter_event_nodes(item))
        elif isinstance(payload, dict):
            node_type = payload.get("@type")
            types: List[str] = []
            if isinstance(node_type, str):
                types = [node_type.lower()]
            elif isinstance(node_type, list):
                types = [str(t).lower() for t in node_type]
            if any(t in _EVENT_TYPES for t in types):
                nodes.append(payload)
            if "@graph" in payload and isinstance(payload["@graph"], list):
                nodes.extend(self._iter_event_nodes(payload["@graph"]))
        return nodes
