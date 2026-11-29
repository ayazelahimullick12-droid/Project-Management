"""
6-digit codes we email to people: to confirm their email, or to reset a password.

- Only a fingerprint (SHA-256 hash) of the code is saved.
- A code stops working after the minutes set on Admin → Settings,
  after it is used once, or after MAX_WRONG_TRIES wrong guesses.
- Asking for a new code switches off the older one.
"""

import hashlib
import hmac
import secrets
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import app_settings
from app.clock import utc_now
from app.models import EmailCode, User

VERIFY_EMAIL = "verify_email"
RESET_PASSWORD = "reset_password"

MAX_WRONG_TRIES = 5


def fingerprint(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def create_code(db: Session, user: User, purpose: str) -> str:
    """Make a new code for this person and purpose, and return it (to email)."""
    for old_code in unused_codes(db, user, purpose):
        old_code.used = True

    code = f"{secrets.randbelow(1_000_000):06d}"  # e.g. "048213"
    db.add(
        EmailCode(
            user_id=user.id,
            purpose=purpose,
            code_hash=fingerprint(code),
            expires_at=utc_now() + timedelta(minutes=app_settings.get_number(db, "email_code_minutes")),
        )
    )
    return code


def use_code(db: Session, user: User, purpose: str, typed_code: str) -> bool:
    """True when the typed code is right. A right code can't be used again."""
    codes = unused_codes(db, user, purpose)
    if not codes:
        return False
    code = codes[0]

    if code.expires_at < utc_now():
        return False

    code.tries += 1
    if code.tries > MAX_WRONG_TRIES:
        code.used = True
        return False

    if hmac.compare_digest(code.code_hash, fingerprint(typed_code.strip())):
        code.used = True
        return True
    return False


def unused_codes(db: Session, user: User, purpose: str) -> list[EmailCode]:
    """This person's unused codes for this purpose, newest first."""
    query = (
        select(EmailCode)
        .where(EmailCode.user_id == user.id)
        .where(EmailCode.purpose == purpose)
        .where(EmailCode.used.is_(False))
        .order_by(EmailCode.id.desc())
    )
    return list(db.scalars(query))
