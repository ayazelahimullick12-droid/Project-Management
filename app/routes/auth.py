"""
Sign up, confirm email, sign in, sign out, and forgotten passwords.

How a new account becomes usable:
    1. The person signs up              -> status "email_unverified"
    2. They type the code we emailed    -> status "pending_approval"
    3. The Admin approves them          -> status "active"   (see routes/admin.py)
Only "active" people can sign in.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import app_settings, settings
from app.audit import record
from app.database import get_db
from app.email_codes import RESET_PASSWORD, VERIFY_EMAIL, create_code, use_code
from app.email_sender import send_email
from app.models import BusinessUnit, User, UserStatus
from app.pages import flash, go_to, render
from app.security import check_new_password, hash_password, password_matches, sign_in, sign_out

router = APIRouter()

Database = Annotated[Session, Depends(get_db)]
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
        "email_problem": app_settings.email_problem(db),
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
    # Nobody can sign up until the Admin has set up email: the code could not be sent.
    if app_settings.email_problem(db):
        return go_to("/sign-up")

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
    )
    db.add(user)
    db.flush()
    record(db, "Signed up", actor=user)
    db.commit()

    send_email_check_code(db, user)
    request.session["verify_user_id"] = user.id
    return go_to("/verify-email")


# ---------------------------------------------------------------------------
# Confirm email
# ---------------------------------------------------------------------------

def send_email_check_code(db: Session, user: User) -> bool:
    code = create_code(db, user, VERIFY_EMAIL)
    db.commit()
    return send_email(
        user.email,
        "Your code for BRAC Project Management",
        f"Hello {user.full_name},\n\n"
        f"Your code is: {code}\n\n"
        f"Type it on the 'Confirm your email' page. "
        f"It works for {app_settings.get_number(db, 'email_code_minutes')} minutes.\n\n"
        f"If you did not sign up, you can ignore this email.",
    )


def user_being_verified(request: Request, db: Session) -> User | None:
    """The person who just signed up (or tried to sign in) and must confirm their email."""
    user_id = request.session.get("verify_user_id")
    user = db.get(User, user_id) if user_id else None
    if user and user.status == UserStatus.EMAIL_UNVERIFIED:
        return user
    return None


@router.get("/verify-email")
def verify_email_page(request: Request, db: Database):
    user = user_being_verified(request, db)
    if user is None:
        return go_to("/sign-in")
    return render(request, "auth/verify_email.html", {"email": user.email, "error": ""})


@router.post("/verify-email")
def verify_email(request: Request, db: Database, code: FormText = ""):
    user = user_being_verified(request, db)
    if user is None:
        return go_to("/sign-in")

    if not use_code(db, user, VERIFY_EMAIL, code):
        db.commit()  # saves the wrong-guess count
        return render(request, "auth/verify_email.html", {
            "email": user.email,
            "error": "That code is not right, or it has expired. Check the email, or send a new code.",
        }, status_code=400)

    user.status = UserStatus.PENDING_APPROVAL
    record(db, "Confirmed their email", actor=user)
    db.commit()

    tell_admins_about_new_account(db, user)
    request.session.pop("verify_user_id", None)
    return go_to("/waiting-for-approval")


@router.post("/verify-email/send-again")
def send_code_again(request: Request, db: Database):
    user = user_being_verified(request, db)
    if user is None:
        return go_to("/sign-in")
    if send_email_check_code(db, user):
        flash(request, f"We sent a new code to {user.email}.")
    else:
        flash(request, "We couldn't send the email. Please try again in a few minutes.", "error")
    return go_to("/verify-email")


def tell_admins_about_new_account(db: Session, user: User) -> None:
    admins = db.scalars(
        select(User).where(User.is_admin.is_(True)).where(User.status == UserStatus.ACTIVE)
    )
    for admin in admins:
        send_email(
            admin.email,
            f"New account waiting for approval: {user.full_name}",
            f"{user.full_name} ({user.designation}, {user.unit_name}) signed up "
            f"with {user.email}.\n\n"
            f"Approve or reject the account here:\n"
            f"{settings.SITE_URL}/admin/accounts/{user.id}",
        )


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

    if user.status == UserStatus.EMAIL_UNVERIFIED:
        request.session["verify_user_id"] = user.id
        send_email_check_code(db, user)
        flash(request, "Please confirm your email first. We sent you a new code.")
        return go_to("/verify-email")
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


# ---------------------------------------------------------------------------
# Forgotten password
# ---------------------------------------------------------------------------

@router.get("/forgot-password")
def forgot_password_page(request: Request):
    return render(request, "auth/forgot_password.html")


@router.post("/forgot-password")
def forgot_password(request: Request, db: Database, email: FormText = ""):
    user = find_user_by_email(db, email)
    if user and user.status == UserStatus.ACTIVE:
        send_reset_code(db, user)

    # We say the same thing whether or not the account exists.
    request.session["reset_email"] = email.strip().lower()
    flash(request, "If there is an active account with that email, we sent it a code.")
    return go_to("/reset-password")


def send_reset_code(db: Session, user: User) -> bool:
    """Also used by the Admin's "Send a password reset code" button."""
    code = create_code(db, user, RESET_PASSWORD)
    db.commit()
    return send_email(
        user.email,
        "Reset your BRAC Project Management password",
        f"Hello {user.full_name},\n\n"
        f"Your password reset code is: {code}\n\n"
        f"Open {settings.SITE_URL}/reset-password and type it there. "
        f"It works for {app_settings.get_number(db, 'email_code_minutes')} minutes.\n\n"
        f"If you did not ask for this, you can ignore this email.",
    )


@router.get("/reset-password")
def reset_password_page(request: Request):
    return render(request, "auth/reset_password.html", {
        "email": request.session.get("reset_email", ""), "errors": {},
    })


@router.post("/reset-password")
def reset_password(
    request: Request,
    db: Database,
    email: FormText = "",
    code: FormText = "",
    password: FormText = "",
    confirm_password: FormText = "",
):
    errors = {}
    password_problem = check_new_password(password, confirm_password)
    if password_problem:
        errors["password"] = password_problem

    user = find_user_by_email(db, email)
    code_is_right = (
        not errors
        and user is not None
        and user.status == UserStatus.ACTIVE
        and use_code(db, user, RESET_PASSWORD, code)
    )
    db.commit()  # saves the wrong-guess count
    if not errors and not code_is_right:
        errors["code"] = "That code is not right, or it has expired."

    if errors:
        return render(request, "auth/reset_password.html", {
            "email": email, "errors": errors,
        }, status_code=400)

    user.password_hash = hash_password(password)
    record(db, "Reset their password", actor=user)
    db.commit()

    request.session.pop("reset_email", None)
    flash(request, "Your password has been changed. Please sign in.")
    return go_to("/sign-in")
