"""
The settings the Admin changes on the Admin → Settings page.

SETTINGS below lists every one: its name, label, help text, group, default, and
whether it is secret. To add a setting, add a line to SETTINGS; the Settings page
shows it automatically. Read a setting anywhere with get(db, "its_key").

Only a few things stay in Render's environment settings (app/settings.py), because
the app needs them before it can reach the database: SECRET_KEY, DATABASE_URL,
SITE_URL and the first Admin account.
"""

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app import settings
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


EMAIL = "Email"
AI = "AI (Google Gemini)"
SIGN_IN = "Sign-in codes"

SETTINGS = [
    # ----- Email -----
    SettingInfo(
        "email_method", "How emails are sent", EMAIL,
        help="Render's free plan blocks SMTP, so use Brevo there.",
        # Until the Admin chooses, EMAIL_METHOD from the environment is used
        # ("console" on your computer, "off" on Render).
        default=settings.DEFAULT_EMAIL_METHOD,
        kind="choice",
        choices={
            "off": "Not set up yet",
            "brevo": "Brevo (email API over https)",
            "smtp": "SMTP mail server",
            "console": "Print in the server log (testing only)",
        },
    ),
    SettingInfo("email_from_address", "Sender address", EMAIL,
                help="The address emails come from. In Brevo it must be a verified sender."),
    SettingInfo("email_from_name", "Sender name", EMAIL, default=settings.APP_NAME),
    SettingInfo("brevo_api_key", "Brevo API key", EMAIL, secret=True,
                help="Brevo → SMTP & API → API Keys."),
    SettingInfo("smtp_host", "SMTP server", EMAIL, help="For example smtp.office365.com"),
    SettingInfo("smtp_port", "SMTP port", EMAIL, default="587", kind="number"),
    SettingInfo("smtp_security", "SMTP security", EMAIL, default="starttls", kind="choice",
                choices={"starttls": "STARTTLS (usually port 587)", "ssl": "SSL/TLS (usually port 465)"}),
    SettingInfo("smtp_username", "SMTP username", EMAIL),
    SettingInfo("smtp_password", "SMTP password", EMAIL, secret=True),

    # ----- AI: one Gemini key per area, so one area can't use up another's free quota -----
    SettingInfo("gemini_model", "Gemini model", AI, default="gemini-2.5-flash",
                help="The model name from Google AI Studio."),
    SettingInfo("gemini_key_intake", "Key for Questions & facts and the Fact Sheet", AI, secret=True),
    SettingInfo("gemini_key_proposal", "Key for the Proposal & Charter", AI, secret=True),
    SettingInfo("gemini_key_brd", "Key for the BRD", AI, secret=True),
    SettingInfo("gemini_key_srs", "Key for the SRS", AI, secret=True),
    SettingInfo("gemini_key_other", "Key for everything else", AI, secret=True,
                help="Summaries, slides, Listen, Ask the AI, testing points, sign-off text, decisions."),

    # ----- Sign-in codes -----
    SettingInfo("email_code_minutes", "How long an emailed code works (minutes)", SIGN_IN,
                default="15", kind="number"),
]

BY_KEY = {info.key: info for info in SETTINGS}
GROUPS = [EMAIL, AI, SIGN_IN]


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


def email_problem(db: Session) -> str | None:
    """Why email can't be sent yet, or None when it is set up."""
    method = get(db, "email_method")
    if method == "off":
        return "Email is not set up yet."
    if method == "console":
        return None
    if not get(db, "email_from_address"):
        return "The sender address is missing."
    if method == "brevo" and not get(db, "brevo_api_key"):
        return "The Brevo API key is missing."
    if method == "smtp" and not get(db, "smtp_host"):
        return "The SMTP server is missing."
    return None
