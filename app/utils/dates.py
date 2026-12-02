"""Date, timestamp, and deadline parsing utilities for Opportunity Scout.

Handles timezone conversions and expiration checks respecting the configured timezone.
"""

from __future__ import annotations

import datetime
from typing import Optional
from zoneinfo import ZoneInfo


def get_current_time(timezone_name: str = "Asia/Kolkata") -> datetime.datetime:
    """Return the current time localized to the specified timezone."""
    try:
        tz = ZoneInfo(timezone_name)
    except Exception:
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


def is_expired(deadline_str: Optional[str], timezone_name: str = "Asia/Kolkata") -> bool:
    """Check if the given deadline string has already passed.

    Returns False if deadline is missing or unparseable (unknown deadlines are not expired).
    """
    dt = parse_date(deadline_str)
    if dt is None:
        return False

    now = get_current_time(timezone_name)
    # Ensure dt is timezone aware
    if dt.tzinfo is None:
        try:
            dt = dt.replace(tzinfo=ZoneInfo(timezone_name))
        except Exception:
            dt = dt.replace(tzinfo=datetime.timezone.utc)

    return dt < now
