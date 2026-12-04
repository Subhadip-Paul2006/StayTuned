"""Date, timestamp, and deadline parsing utilities for Opportunity Scout.

Handles timezone conversions and expiration checks respecting the configured timezone.
"""

from __future__ import annotations

import datetime
import re
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def resolve_timezone(timezone_name: str) -> Optional[datetime.tzinfo]:
    """Resolve an IANA zone or explicit UTC/GMT numeric offset; reject ambiguous abbreviations."""
    name = (timezone_name or "").strip()
    match = re.fullmatch(r"(?:UTC|GMT)\s*([+-])(\d{1,2})(?::?(\d{2}))?", name, re.I)
    if match:
        hours, minutes = int(match.group(2)), int(match.group(3) or 0)
        if hours > 14 or minutes > 59 or (hours == 14 and minutes != 0):
            return None
        delta = datetime.timedelta(hours=hours, minutes=minutes)
        if match.group(1) == "-":
            delta = -delta
        return datetime.timezone(delta)
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return None


def get_current_time(timezone_name: str = "Asia/Kolkata") -> datetime.datetime:
    """Return the current time localized to the specified timezone."""
    try:
        tz = resolve_timezone(timezone_name)
        if tz is None:
            raise ValueError("Unknown or ambiguous timezone")
    except (ZoneInfoNotFoundError, ValueError):
        tz = datetime.timezone.utc
    return datetime.datetime.now(tz)


def parse_date(date_str: Optional[str]) -> Optional[datetime.datetime]:
    """Parse common date formats (ISO, YYYY-MM-DD, DD/MM/YYYY) into a datetime."""
    if not date_str or not isinstance(date_str, str):
        return None

    cleaned = date_str.strip()
    if cleaned.lower() in ("unknown", "tba", "tbd", "n/a", ""):
        return None

    # Try ISO formats
    try:
        return datetime.datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
    except ValueError:
        pass

    # Try standard formats
    for fmt in (
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%Y/%m/%d",
        "%b %d, %Y",
        "%B %d, %Y",
        "%b %d %Y",
        "%B %d %Y",
        "%d %b %Y",
        "%d %B %Y",
    ):
        try:
            return datetime.datetime.strptime(cleaned, fmt)
        except ValueError:
            continue

    return None


def is_date_only(value: Optional[str]) -> bool:
    """Return whether a parsed calendar date has no explicit time component."""
    if not value or not isinstance(value, str):
        return False
    return bool(re.fullmatch(
        r"(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}-\d{1,2}-\d{4}|\d{1,2}/\d{1,2}/\d{4}|"
        r"\d{4}/\d{1,2}/\d{1,2}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}|"
        r"\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})",
        value.strip(),
    ))


def deadline_instant(
    value: Optional[str], timezone_name: str = "Asia/Kolkata", *, end_of_day: bool = True
) -> Optional[datetime.datetime]:
    """Resolve a deadline to an aware instant without guessing invalid or ambiguous local times."""
    parsed = parse_date(value)
    if parsed is None:
        return None
    if parsed.tzinfo is not None:
        return parsed.astimezone(datetime.timezone.utc)
    try:
        tz = resolve_timezone(timezone_name)
    except (ZoneInfoNotFoundError, ValueError):
        return None
    if tz is None:
        return None
    if is_date_only(value) and end_of_day:
        parsed = datetime.datetime.combine(parsed.date(), datetime.time.max)
    first = parsed.replace(tzinfo=tz, fold=0)
    second = parsed.replace(tzinfo=tz, fold=1)
    if first.utcoffset() != second.utcoffset():
        return None
    return first.astimezone(datetime.timezone.utc)


def is_expired(deadline_str: Optional[str], timezone_name: str = "Asia/Kolkata") -> bool:
    """Check if the given deadline string has already passed.

    Returns False if deadline is missing or unparseable (unknown deadlines are not expired).
    """
    deadline = deadline_instant(deadline_str, timezone_name, end_of_day=True)
    if deadline is None:
        return False
    now = get_current_time(timezone_name).astimezone(datetime.timezone.utc)
    return deadline < now
