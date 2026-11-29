"""
Runs every time the app starts (see app/main.py).

1. Creates any missing database tables.
2. Adds a starting list of BRAC business units, if the list is empty.
3. Creates the first Admin account, if there is no Admin yet.

Note: step 1 only creates NEW tables. It does not change tables that already
exist. When a table changes later, we will add a proper migration tool.
"""

from sqlalchemy import select

from app import settings
from app.audit import record
from app.clock import utc_now
from app.database import Base, SessionLocal, engine
from app.models import BusinessUnit, User, UserStatus
from app.security import hash_password

# Taken from the units named in BRAC's Project Charters.
# The Admin can rename, add or switch off units on the Business units page.
STARTING_BUSINESS_UNITS = [
    "BRAC IT",
    "CSAU",
    "Digital Transformation Unit",
    "Entrepreneurship Development Unit",
    "Finance & Accounts",
    "MF Operations",
    "MF Technology",
    "Microinsurance Unit",
    "Product Development Unit",
]


def prepare_database() -> None:
    Base.metadata.create_all(engine)

    with SessionLocal() as db:
        add_starting_business_units(db)
        create_first_admin(db)
        db.commit()


def add_starting_business_units(db) -> None:
    if db.scalar(select(BusinessUnit).limit(1)) is not None:
        return  # the list already exists; leave the Admin's changes alone
    for name in STARTING_BUSINESS_UNITS:
        db.add(BusinessUnit(name=name))


def create_first_admin(db) -> None:
    admin_exists = db.scalar(select(User).where(User.is_admin.is_(True)).limit(1))
    if admin_exists:
        return

    if not settings.FIRST_ADMIN_EMAIL or not settings.FIRST_ADMIN_PASSWORD:
        print(
            "WARNING: there is no Admin account. Set FIRST_ADMIN_EMAIL and "
            "FIRST_ADMIN_PASSWORD, then restart the app."
        )
        return

    admin = User(
        full_name=settings.FIRST_ADMIN_NAME,
        designation="Administrator",
        email=settings.FIRST_ADMIN_EMAIL,
        password_hash=hash_password(settings.FIRST_ADMIN_PASSWORD),
        status=UserStatus.ACTIVE,
        is_admin=True,
        approved_at=utc_now(),
    )
    db.add(admin)
    db.flush()  # gives the admin an id, so the audit entry can point to it
    record(db, "Admin account created on first start", actor=admin)
    print(f"Created the first Admin account: {admin.email}")
