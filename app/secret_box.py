"""
Locking and unlocking secrets (API keys, the SMTP password) before they are saved
in the database.

The lock is made from SECRET_KEY. So:
  - someone who only sees the database can't read the keys;
  - if SECRET_KEY is ever changed, saved secrets can't be unlocked any more,
    and the Admin has to type them in again on the Settings page.
"""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app import settings


def _box() -> Fernet:
    key = hashlib.sha256(("settings-lock:" + settings.SECRET_KEY).encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def lock(text: str) -> str:
    """Turn a secret into scrambled text that is safe to save."""
    return _box().encrypt(text.encode("utf-8")).decode("ascii")


def unlock(locked_text: str) -> str | None:
    """Turn saved scrambled text back into the secret. None if it can't be unlocked."""
    try:
        return _box().decrypt(locked_text.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None
