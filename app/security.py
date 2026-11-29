"""
Passwords and "who is signed in".

How signing in works:
    After a correct password we save the person's id in a signed cookie
    (request.session["user_id"]). Every page then calls current_user(), which
    reads that id and loads the person. The cookie is signed with SECRET_KEY,
    so nobody can change the id inside it.
"""

import bcrypt
from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, UserStatus

PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 64  # bcrypt only reads the first 72 bytes


class NotSignedIn(Exception):
    """Raised when a page needs a signed-in person. app/main.py sends them to Sign in."""


class NotAllowed(Exception):
    """Raised when the person may not do this. app/main.py shows an error page."""


# ---------------------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------------------

def hash_password(password: str) -> str:
    """Turn a password into a hash that is safe to save. It can't be turned back."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def password_matches(password: str, saved_hash: str) -> bool:
    """True when the typed password belongs to the saved hash."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), saved_hash.encode("utf-8"))
    except ValueError:  # e.g. a password longer than bcrypt allows
        return False


def check_new_password(password: str, confirm_password: str) -> str | None:
    """Return an error message for a new password, or None when it is fine."""
    if len(password) < PASSWORD_MIN_LENGTH:
        return f"Use at least {PASSWORD_MIN_LENGTH} characters."
    if len(password) > PASSWORD_MAX_LENGTH:
        return f"Use at most {PASSWORD_MAX_LENGTH} characters."
    if password != confirm_password:
        return "The two passwords are not the same."
    return None


# ---------------------------------------------------------------------------
# Signing in and out
# ---------------------------------------------------------------------------

def sign_in(request: Request, user: User) -> None:
    request.session.clear()  # start fresh, so nothing from before is carried over
    request.session["user_id"] = user.id


def sign_out(request: Request) -> None:
    request.session.clear()


# ---------------------------------------------------------------------------
# Page guards: put these in a page's parameters
# ---------------------------------------------------------------------------

def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """The signed-in person. Pages that need one ask:  me: User = Depends(current_user)"""
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id else None

    # A deactivated person is signed out at once, even mid-visit.
    if user is None or user.status != UserStatus.ACTIVE:
        request.session.pop("user_id", None)
        raise NotSignedIn()

    # Lets the top bar show their name and how many things wait for them.
    from app.todo import tasks_for  # imported here to avoid a circular import

    request.state.user = user
    request.state.tasks = tasks_for(db, user)
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    """Like current_user, but only for the Admin."""
    if not user.is_admin:
        raise NotAllowed("Only the Admin can open this page.")
    return user
