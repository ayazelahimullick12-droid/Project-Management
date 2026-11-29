"""
The Admin's pages:
    /admin/accounts          - accounts waiting for approval, and every account
    /admin/accounts/{id}     - one account: correct details, approve, reject,
                               deactivate, reactivate, send a password reset code
    /admin/business-units    - the list of BRAC business units
    /admin/settings          - email, the Gemini keys, how long codes work
    /admin/audit-log         - every action in the app

Every page here uses admin_user, so only the Admin can open them.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import app_settings, settings
from app.audit import record
from app.clock import utc_now
from app.database import get_db
from app.email_sender import send_email
from app.models import AuditEntry, BusinessUnit, User, UserStatus
from app.pages import flash, go_to, render
from app.routes.auth import send_reset_code
from app.security import NotAllowed, admin_user

router = APIRouter(prefix="/admin")

Database = Annotated[Session, Depends(get_db)]
Admin = Annotated[User, Depends(admin_user)]
FormText = Annotated[str, Form()]


def find_account(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise NotAllowed("That account does not exist.")
    return user


def all_business_units(db: Session) -> list[BusinessUnit]:
    return list(db.scalars(select(BusinessUnit).order_by(BusinessUnit.name)))


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------

@router.get("/accounts")
def accounts_page(request: Request, db: Database, admin: Admin, show: str = "waiting"):
    query = select(User).order_by(User.created_at.desc())
    if show == "waiting":
        query = query.where(User.status == UserStatus.PENDING_APPROVAL)
    return render(request, "admin/accounts.html", {
        "accounts": list(db.scalars(query)),
        "show": show,
        "waiting_count": count_waiting_accounts(db),
    })


def count_waiting_accounts(db: Session) -> int:
    """How many accounts wait for approval. Also shown on the home page."""
    query = select(func.count()).select_from(User).where(User.status == UserStatus.PENDING_APPROVAL)
    return db.scalar(query) or 0


@router.get("/accounts/{user_id}")
def account_page(request: Request, db: Database, admin: Admin, user_id: int):
    account = find_account(db, user_id)
    history = db.scalars(
        select(AuditEntry).where(AuditEntry.actor_id == account.id).order_by(AuditEntry.at.desc()).limit(20)
    )
    return render(request, "admin/account.html", {
        "account": account,
        "units": all_business_units(db),
        "history": list(history),
        "errors": {},
    })


@router.post("/accounts/{user_id}/details")
def save_account_details(
    request: Request,
    db: Database,
    admin: Admin,
    user_id: int,
    full_name: FormText = "",
    designation: FormText = "",
    business_unit: FormText = "",
):
    account = find_account(db, user_id)
    full_name, designation = full_name.strip(), designation.strip()

    errors = {}
    if not full_name:
        errors["full_name"] = "The name can't be empty."
    if not designation:
        errors["designation"] = "The designation can't be empty."
    unit = db.get(BusinessUnit, int(business_unit)) if business_unit.isdigit() else None
    if business_unit and business_unit != "other" and unit is None:
        errors["business_unit"] = "Please choose a business unit."

    if errors:
        return render(request, "admin/account.html", {
            "account": account, "units": all_business_units(db), "history": [], "errors": errors,
        }, status_code=400)

    account.full_name = full_name
    account.designation = designation
    if unit:
        account.business_unit_id = unit.id
        account.business_unit_other = ""

    record(db, f"Changed the details of {account.full_name}", actor=admin)
    db.commit()
    flash(request, "Details saved.")
    return go_to(f"/admin/accounts/{account.id}")


@router.post("/accounts/{user_id}/approve")
def approve_account(request: Request, db: Database, admin: Admin, user_id: int, add_unit_to_list: FormText = ""):
    account = find_account(db, user_id)
    if account.status != UserStatus.PENDING_APPROVAL:
        flash(request, "This account is not waiting for approval.", "error")
        return go_to(f"/admin/accounts/{account.id}")

    # The person typed a unit that is not on the list. The Admin may add it.
    if account.business_unit_other and add_unit_to_list == "yes":
        unit = add_or_find_business_unit(db, account.business_unit_other)
        account.business_unit_id = unit.id
        account.business_unit_other = ""

    account.status = UserStatus.ACTIVE
    account.approved_at = utc_now()
    account.approved_by_id = admin.id
    record(db, f"Approved the account of {account.full_name}", actor=admin)
    db.commit()

    send_email(
        account.email,
        "Your BRAC Project Management account is approved",
        f"Hello {account.full_name},\n\n"
        f"The Admin approved your account. You can sign in now:\n"
        f"{settings.SITE_URL}/sign-in",
    )
    flash(request, f"{account.full_name} can now sign in. We emailed them.")
    return go_to("/admin/accounts")


@router.post("/accounts/{user_id}/reject")
def reject_account(request: Request, db: Database, admin: Admin, user_id: int, reason: FormText = ""):
    account = find_account(db, user_id)
    reason = reason.strip()
    if not reason:
        flash(request, "Please write the reason for rejecting the account.", "error")
        return go_to(f"/admin/accounts/{account.id}")
    if account.status != UserStatus.PENDING_APPROVAL:
        flash(request, "This account is not waiting for approval.", "error")
        return go_to(f"/admin/accounts/{account.id}")

    account.status = UserStatus.REJECTED
    account.rejection_reason = reason
    record(db, f"Rejected the account of {account.full_name}", actor=admin, details=reason)
    db.commit()

    send_email(
        account.email,
        "Your BRAC Project Management account was not approved",
        f"Hello {account.full_name},\n\n"
        f"The Admin did not approve your account.\n\nReason: {reason}",
    )
    flash(request, f"The account of {account.full_name} was rejected. We emailed them.")
    return go_to("/admin/accounts")


@router.post("/accounts/{user_id}/deactivate")
def deactivate_account(request: Request, db: Database, admin: Admin, user_id: int):
    account = find_account(db, user_id)
    if account.id == admin.id:
        flash(request, "You can't deactivate your own account.", "error")
        return go_to(f"/admin/accounts/{account.id}")

    account.status = UserStatus.DEACTIVATED
    record(db, f"Deactivated the account of {account.full_name}", actor=admin)
    db.commit()
    flash(request, f"{account.full_name} can no longer sign in.")
    return go_to(f"/admin/accounts/{account.id}")


@router.post("/accounts/{user_id}/reactivate")
def reactivate_account(request: Request, db: Database, admin: Admin, user_id: int):
    account = find_account(db, user_id)
    if account.status not in (UserStatus.DEACTIVATED, UserStatus.REJECTED):
        flash(request, "Only deactivated or rejected accounts can be reactivated.", "error")
        return go_to(f"/admin/accounts/{account.id}")

    account.status = UserStatus.ACTIVE
    account.rejection_reason = ""
    account.approved_at = account.approved_at or utc_now()
    account.approved_by_id = account.approved_by_id or admin.id
    record(db, f"Reactivated the account of {account.full_name}", actor=admin)
    db.commit()
    flash(request, f"{account.full_name} can sign in again.")
    return go_to(f"/admin/accounts/{account.id}")


@router.post("/accounts/{user_id}/send-reset-code")
def send_password_reset(request: Request, db: Database, admin: Admin, user_id: int):
    account = find_account(db, user_id)
    if account.status != UserStatus.ACTIVE:
        flash(request, "Only active accounts can reset their password.", "error")
    elif send_reset_code(db, account):
        record(db, f"Sent a password reset code to {account.full_name}", actor=admin)
        db.commit()
        flash(request, f"We emailed a password reset code to {account.email}.")
    else:
        flash(request, "We couldn't send the email. Please try again later.", "error")
    return go_to(f"/admin/accounts/{account.id}")


# ---------------------------------------------------------------------------
# Business units
# ---------------------------------------------------------------------------

def add_or_find_business_unit(db: Session, name: str) -> BusinessUnit:
    """Return the unit with this name (any capitalisation), creating it if needed."""
    existing = db.scalar(select(BusinessUnit).where(func.lower(BusinessUnit.name) == name.lower()))
    if existing:
        existing.is_active = True
        return existing
    unit = BusinessUnit(name=name)
    db.add(unit)
    db.flush()
    return unit


@router.get("/business-units")
def business_units_page(request: Request, db: Database, admin: Admin):
    # How many people are in each unit, so the Admin knows what a change affects.
    people_per_unit = dict(
        db.execute(select(User.business_unit_id, func.count()).group_by(User.business_unit_id)).all()
    )
    return render(request, "admin/business_units.html", {
        "units": all_business_units(db),
        "people_per_unit": people_per_unit,
    })


@router.post("/business-units/add")
def add_business_unit(request: Request, db: Database, admin: Admin, name: FormText = ""):
    name = name.strip()
    if not name:
        flash(request, "Please type the unit's name.", "error")
        return go_to("/admin/business-units")
    unit = add_or_find_business_unit(db, name)
    record(db, f"Added the business unit {unit.name}", actor=admin)
    db.commit()
    flash(request, f"{unit.name} is on the list.")
    return go_to("/admin/business-units")


@router.post("/business-units/{unit_id}/rename")
def rename_business_unit(request: Request, db: Database, admin: Admin, unit_id: int, name: FormText = ""):
    unit = db.get(BusinessUnit, unit_id)
    name = name.strip()
    if unit is None or not name:
        flash(request, "Please type the new name.", "error")
        return go_to("/admin/business-units")
    taken = db.scalar(select(BusinessUnit).where(func.lower(BusinessUnit.name) == name.lower()))
    if taken and taken.id != unit.id:
        flash(request, f"There is already a unit called {taken.name}.", "error")
        return go_to("/admin/business-units")

    old_name = unit.name
    unit.name = name
    record(db, f"Renamed the business unit {old_name} to {name}", actor=admin)
    db.commit()
    flash(request, "Unit renamed.")
    return go_to("/admin/business-units")


@router.post("/business-units/{unit_id}/switch")
def switch_business_unit(request: Request, db: Database, admin: Admin, unit_id: int):
    """Switch a unit off (people can't pick it any more) or back on."""
    unit = db.get(BusinessUnit, unit_id)
    if unit is None:
        return go_to("/admin/business-units")
    unit.is_active = not unit.is_active
    word = "on" if unit.is_active else "off"
    record(db, f"Switched the business unit {unit.name} {word}", actor=admin)
    db.commit()
    flash(request, f"{unit.name} is switched {word}.")
    return go_to("/admin/business-units")


# ---------------------------------------------------------------------------
# Audit log
# ---------------------------------------------------------------------------

AUDIT_PAGE_SIZE = 100


@router.get("/audit-log")
def audit_log_page(request: Request, db: Database, admin: Admin, page: int = 1):
    page = max(page, 1)
    entries = db.scalars(
        select(AuditEntry)
        .order_by(AuditEntry.at.desc(), AuditEntry.id.desc())
        .offset((page - 1) * AUDIT_PAGE_SIZE)
        .limit(AUDIT_PAGE_SIZE + 1)  # one extra tells us if there is a next page
    )
    entries = list(entries)
    return render(request, "admin/audit_log.html", {
        "entries": entries[:AUDIT_PAGE_SIZE],
        "page": page,
        "has_next_page": len(entries) > AUDIT_PAGE_SIZE,
    })


# ---------------------------------------------------------------------------
# Settings (email, Gemini keys, code lifetime)
# ---------------------------------------------------------------------------

@router.get("/settings")
def settings_page(request: Request, db: Database, admin: Admin):
    return render(request, "admin/settings.html", {
        "groups": app_settings.GROUPS,
        "settings": app_settings.SETTINGS,
        "values": {s.key: ("" if s.secret else app_settings.get(db, s.key)) for s in app_settings.SETTINGS},
        "hints": {s.key: app_settings.secret_hint(db, s.key) for s in app_settings.SETTINGS if s.secret},
        "email_problem": app_settings.email_problem(db),
        "errors": {},
    })


@router.post("/settings")
async def save_settings(request: Request, db: Database, admin: Admin):
    form = await request.form()

    # Check the numbers and choices first; save nothing if something is wrong.
    errors = {}
    for info in app_settings.SETTINGS:
        value = str(form.get(info.key, "")).strip()
        if info.kind == "number" and value and not value.isdigit():
            errors[info.key] = "Please type a whole number."
        if info.kind == "choice" and value and value not in info.choices:
            errors[info.key] = "Please choose one of the options."
    if errors:
        flash(request, "Nothing was saved. Please correct the fields marked in red.", "error")
        return render(request, "admin/settings.html", {
            "groups": app_settings.GROUPS,
            "settings": app_settings.SETTINGS,
            "values": {s.key: ("" if s.secret else str(form.get(s.key, ""))) for s in app_settings.SETTINGS},
            "hints": {s.key: app_settings.secret_hint(db, s.key) for s in app_settings.SETTINGS if s.secret},
            "email_problem": app_settings.email_problem(db),
            "errors": errors,
        }, status_code=400)

    changed = []
    for info in app_settings.SETTINGS:
        value = str(form.get(info.key, "")).strip()
        if info.secret:
            # A secret box left empty keeps the saved key; the "Remove" tick clears it.
            if form.get(f"remove_{info.key}") == "yes":
                app_settings.save(db, info.key, "", admin)
                changed.append(info.label)
            elif value:
                app_settings.save(db, info.key, value, admin)
                changed.append(info.label)
        elif value != app_settings.get(db, info.key):
            app_settings.save(db, info.key, value, admin)
            changed.append(info.label)

    if changed:
        # The audit log names what changed, never the values (keys stay secret).
        record(db, "Changed the settings", actor=admin, details=", ".join(changed))
        db.commit()
        flash(request, f"Saved: {', '.join(changed)}.")
    else:
        flash(request, "Nothing was changed.")
    return go_to("/admin/settings")


@router.post("/settings/test-email")
def send_test_email(request: Request, db: Database, admin: Admin):
    problem = app_settings.email_problem(db)
    if problem:
        flash(request, f"Can't send yet: {problem}", "error")
    elif send_email(
        admin.email,
        "Test email from BRAC Project Management",
        f"Hello {admin.full_name},\n\nEmail is working. People can now sign up and get their codes.",
    ):
        flash(request, f"Test email sent to {admin.email}. Check the inbox (and the spam folder).")
    else:
        flash(request, "The test email could not be sent. Check the settings; the server log has the details.", "error")
    return go_to("/admin/settings")
