"""
The settings the Admin changes on the Admin → Settings page (for now: Gemini).

SETTINGS below lists every one: its name, label, help text, group, default, and
whether it is secret. To add a setting, add a line to SETTINGS; the Settings page
shows it automatically. Read a setting anywhere with get(db, "its_key").

Only a few things stay in Render's environment settings (app/settings.py), because
the app needs them before it can reach the database: SECRET_KEY, DATABASE_URL,
SITE_URL and the first Admin account.
"""

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.models import Setting, User
from app.secret_box import lock, unlock


@dataclass
class SettingInfo:
    key: str
    label: str
    group: str
    help: str = ""
    default: str = ""
    secret: bool = False                  # saved locked, never shown again in full
    kind: str = "text"                    # text, number or choice
    choices: dict[str, str] = field(default_factory=dict)  # value -> label (kind="choice")


AI = "AI (Google Gemini)"

SETTINGS = [
    # One Gemini key per area, so one area can't use up another's free quota.
    SettingInfo("gemini_model", "Gemini model", AI, default="gemini-2.5-flash",
                help="The model name from Google AI Studio."),
    SettingInfo("gemini_key_intake", "Key for Questions & facts and the Fact Sheet", AI, secret=True),
    SettingInfo("gemini_key_proposal", "Key for the Proposal & Charter", AI, secret=True),
    SettingInfo("gemini_key_brd", "Key for the BRD", AI, secret=True),
    SettingInfo("gemini_key_srs", "Key for the SRS", AI, secret=True),
    SettingInfo("gemini_key_other", "Key for everything else", AI, secret=True,
                help="Summaries, slides, Listen, Ask the AI, testing points, sign-off text, decisions."),
]

BY_KEY = {info.key: info for info in SETTINGS}
GROUPS = [AI]


def get(db: Session, key: str) -> str:
    """The current value of a setting (unlocked if secret), or its default."""
    info = BY_KEY[key]
    row = db.get(Setting, key)
    if row is None or row.value == "":
        return info.default
    if info.secret:
        return unlock(row.value) or ""  # "" if it was locked with an older SECRET_KEY
    return row.value


def get_number(db: Session, key: str) -> int:
    value = get(db, key)
    return int(value) if value.isdigit() else int(BY_KEY[key].default)


def save(db: Session, key: str, value: str, by: User) -> None:
    """Save one setting (the caller commits). An empty value goes back to the default."""
    info = BY_KEY[key]
    value = value.strip()
    stored = lock(value) if (info.secret and value) else value
    row = db.get(Setting, key)
    if row is None:
        db.add(Setting(key=key, value=stored, updated_by_id=by.id))
    else:
        row.value = stored
        row.updated_by_id = by.id


def is_saved(db: Session, key: str) -> bool:
    row = db.get(Setting, key)
    return row is not None and row.value != ""


def secret_hint(db: Session, key: str) -> str:
    """For the Settings page: '••••••a1b2' when a secret is saved, '' when not."""
    value = get(db, key) if is_saved(db, key) else ""
    return f"••••••{value[-4:]}" if value else ""
