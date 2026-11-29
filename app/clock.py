"""
Dates and times.

Rule: every time is SAVED in UTC (without a time zone attached) and SHOWN
in Bangladesh time (settings.TIME_ZONE).
"""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app import settings


def utc_now() -> datetime:
    """The current time in UTC, ready to save in the database."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def local_time_text(saved_time: datetime | None) -> str:
    """Turn a saved UTC time into text like '29 Nov 2026, 03:45 PM' (Dhaka time)."""
    if saved_time is None:
        return ""
    in_utc = saved_time.replace(tzinfo=timezone.utc)
    local = in_utc.astimezone(ZoneInfo(settings.TIME_ZONE))
    return local.strftime("%d %b %Y, %I:%M %p")
