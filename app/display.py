"""
Small helpers for showing things in templates, copied from the prototype so the
app looks the same: avatar colours, initials, "4 days ago", "Good morning".

They are registered for templates in app/pages.py.
"""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app import settings
from app.clock import utc_now

# The prototype's colours for avatars and project squares (src/components/ui.tsx).
AVATAR_COLOURS = ["#D10074", "#008945", "#52534A", "#B45309", "#0369A1", "#6D28D9", "#BE185D", "#047857"]


def colour_for(key) -> str:
    """A steady colour for a person or project, picked from its id."""
    total = 0
    for character in str(key):
        total = (total * 31 + ord(character)) & 0xFFFFFFFF
    if total >= 0x80000000:  # behave like JavaScript's 32-bit numbers, as the prototype does
        total -= 0x100000000
    return AVATAR_COLOURS[abs(total) % len(AVATAR_COLOURS)]


def initials(name: str) -> str:
    """'Rokeya Begum' -> 'RB'."""
    return "".join(word[0].upper() for word in name.split()[:2])


def duration_text(seconds: float) -> str:
    """How long, in words: '5 minutes', '3 hours', '4 days'."""
    minutes = seconds / 60
    if minutes < 1:
        return "just now"
    if minutes < 60:
        n = round(minutes)
        return f"{n} minute{'' if n == 1 else 's'}"
    hours = minutes / 60
    if hours < 24:
        n = round(hours)
        return f"{n} hour{'' if n == 1 else 's'}"
    n = round(hours / 24)
    return f"{n} day{'' if n == 1 else 's'}"


def time_ago(saved_time: datetime | None) -> str:
    """'4 days ago' (or 'just now')."""
    if saved_time is None:
        return ""
    text = duration_text((utc_now() - saved_time).total_seconds())
    return text if text == "just now" else f"{text} ago"


def days_waiting(saved_time: datetime | None) -> float:
    if saved_time is None:
        return 0
    return (utc_now() - saved_time).total_seconds() / 86400


def local_now() -> datetime:
    return datetime.now(timezone.utc).astimezone(ZoneInfo(settings.TIME_ZONE))


def greeting() -> str:
    hour = local_now().hour
    if hour < 12:
        return "Good morning"
    if hour < 17:
        return "Good afternoon"
    return "Good evening"


def today_text() -> str:
    """E.g. 'Sunday 29 November'."""
    now = local_now()
    return f"{now:%A} {now.day} {now:%B}"


def short_date(saved_time: datetime | None) -> str:
    """E.g. '6 Oct 2026'."""
    if saved_time is None:
        return ""
    local = saved_time.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(settings.TIME_ZONE))
    return f"{local.day} {local:%b %Y}"
