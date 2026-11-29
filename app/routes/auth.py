"""
Sign up, sign in, sign out, and changing your own password.

How a new account becomes usable:
    1. The person signs up            -> status "pending_approval"
    2. The Admin approves them        -> status "active"   (see routes/admin.py)
Only "active" people can sign in. The app sends no emails: people see whether they
are approved when they try to sign in, and the Admin sees new accounts in their To do.

A forgotten password is reset by the Admin (Admin → Accounts → the person →
Set a new password). Signed-in people can change their own password.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import record
from app.database import get_db
from app.models import BusinessUnit, User, UserStatus
from app.pages import flash, go_to, render
from app.security import (
    check_new_password, current_user, hash_password, password_matches, sign_in, sign_out,
)

router = APIRouter()

Database = Annotated[Session, Depends(get_db)]
Me = Annotated[User, Depends(current_user)]
FormText = Annotated[str, Form()]


def active_business_units(db: Session) -> list[BusinessUnit]:
    query = select(BusinessUnit).where(BusinessUnit.is_active.is_(True)).order_by(BusinessUnit.name)
    return list(db.scalars(query))


def find_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.strip().lower()))


# ---------------------------------------------------------------------------
# Sign up
# ---------------------------------------------------------------------------

@router.get("/sign-up")
def sign_up_page(request: Request, db: Database):
    return render(request, "auth/sign_up.html", {
        "units": active_business_units(db), "form": {}, "errors": {},
    })


@router.post("/sign-up")
def sign_up(
    request: Request,
    db: Database,
    full_name: FormText = "",
    designation: FormText = "",
    email: FormText = "",
    business_unit: FormText = "",        # a unit id, or "other"
    business_unit_other: FormText = "",  # filled in when "other" is picked
    password: FormText = "",
    confirm_password: FormText = "",
):
    full_name = full_name.strip()
    designation = designation.strip()
    email = email.strip().lower()
    business_unit_other = business_unit_other.strip()

    # Check every field and collect the problems.
    errors = {}
    if not full_name:
        errors["full_name"] = "Please enter your full name."
    if not designation:
        errors["designation"] = "Please enter your designation, e.g. Product Analyst."
    if "@" not in email or "." not in email:
        errors["email"] = "Please enter a valid email address."
    elif find_user_by_email(db, email):
        errors["email"] = "An account with this email already exists. Try signing in."

    unit_id = None
    if business_unit == "other":
        if not business_unit_other:
            errors["business_unit"] = "Please type the name of your business unit."
    elif business_unit.isdigit() and db.get(BusinessUnit, int(business_unit)):
        unit_id = int(business_unit)
    else:
        errors["business_unit"] = "Please choose your business unit."

    password_problem = check_new_password(password, confirm_password)
    if password_problem:
        errors["password"] = password_problem

    if errors:
        # Show the form again with the problems. Passwords are never sent back.
        form = {
            "full_name": full_name, "designation": designation, "email": email,
            "business_unit": business_unit, "business_unit_other": business_unit_other,
        }
        return render(request, "auth/sign_up.html", {
            "units": active_business_units(db), "form": form, "errors": errors,
        }, status_code=400)

    user = User(
        full_name=full_name,
        designation=designation,
        email=email,
        business_unit_id=unit_id,
        business_unit_other="" if unit_id else business_unit_other,
        password_hash=hash_password(password),
        status=UserStatus.PENDING_APPROVAL,
    )
    db.add(user)
    db.flush()
    record(db, "Signed up", actor=user)
    db.commit()
    return go_to("/waiting-for-approval")


@router.get("/waiting-for-approval")
def waiting_page(request: Request):
    return render(request, "auth/waiting.html")


# ---------------------------------------------------------------------------
# Sign in and sign out
# ---------------------------------------------------------------------------

@router.get("/sign-in")
def sign_in_page(request: Request):
    return render(request, "auth/sign_in.html", {"email": "", "error": ""})


@router.post("/sign-in")
def sign_in_submit(request: Request, db: Database, email: FormText = "", password: FormText = ""):
    user = find_user_by_email(db, email)

    def show_error(message: str):
        return render(request, "auth/sign_in.html", {"email": email, "error": message}, status_code=400)

    # Same message for "no such email" and "wrong password", so nobody can
    # find out which emails have accounts.
    if user is None or not password_matches(password, user.password_hash):
        return show_error("The email or password is not right.")

    if user.status == UserStatus.PENDING_APPROVAL:
        return go_to("/waiting-for-approval")
    if user.status == UserStatus.REJECTED:
        reason = f" Reason: {user.rejection_reason}" if user.rejection_reason else ""
        return show_error(f"The Admin did not approve this account.{reason}")
    if user.status == UserStatus.DEACTIVATED:
        return show_error("This account has been deactivated. Please contact the Admin.")

    sign_in(request, user)
    record(db, "Signed in", actor=user)
    db.commit()
    return go_to("/")


@router.post("/sign-out")
def sign_out_submit(request: Request):
    sign_out(request)
    flash(request, "You have signed out.")
    return go_to("/sign-in")


@router.get("/forgot-password")
def forgot_password_page(request: Request):
    return render(request, "auth/forgot_password.html")


# ---------------------------------------------------------------------------
# Change your own password (signed in)
# ---------------------------------------------------------------------------

@router.get("/my-password")
def my_password_page(request: Request, me: Me):
    return render(request, "auth/my_password.html", {"errors": {}})


@router.post("/my-password")
def change_my_password(
    request: Request,
    db: Database,
    me: Me,
    current_password: FormText = "",
    password: FormText = "",
    confirm_password: FormText = "",
):
    errors = {}
    if not password_matches(current_password, me.password_hash):
        errors["current_password"] = "Your current password is not right."
    password_problem = check_new_password(password, confirm_password)
    if password_problem:
        errors["password"] = password_problem
    if errors:
        return render(request, "auth/my_password.html", {"errors": errors}, status_code=400)

    me.password_hash = hash_password(password)
    record(db, "Changed their password", actor=me)
    db.commit()
    flash(request, "Your password has been changed.")
    return go_to("/")
