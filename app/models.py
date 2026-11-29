"""
The database tables.

Each class below is one table; each attribute is one column.
SQLAlchemy creates the tables from these classes (see app/first_start.py).

Tables in this file:
    BusinessUnit   - BRAC departments, managed by the Admin
    User           - everyone who has an account
    EmailCode      - 6-digit codes we email (email check, password reset)
    Project        - one project
    ProjectMember  - who is in which team of a project
    AuditEntry     - the record of every action (activity log / audit log)
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.clock import utc_now
from app.database import Base


# ---------------------------------------------------------------------------
# Business units
# ---------------------------------------------------------------------------

class BusinessUnit(Base):
    """A BRAC department, e.g. 'MF Technology' or 'Finance & Accounts'.

    People pick their unit when they sign up. It is used in the BRD's
    section 3.0 "Document Resources" and in the Project Charter.
    """

    __tablename__ = "business_units"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150), unique=True)
    # A unit the Admin switches off stays on old records but can't be picked any more.
    is_active: Mapped[bool] = mapped_column(default=True)


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------

class UserStatus:
    """The stages an account goes through. Only ACTIVE people can sign in."""

    EMAIL_UNVERIFIED = "email_unverified"  # signed up, has not typed the emailed code yet
    PENDING_APPROVAL = "pending_approval"  # email confirmed, waiting for the Admin
    ACTIVE = "active"                      # approved by the Admin
    REJECTED = "rejected"                  # the Admin said no
    DEACTIVATED = "deactivated"            # was active, switched off by the Admin

    LABELS = {
        EMAIL_UNVERIFIED: "Email not confirmed",
        PENDING_APPROVAL: "Waiting for approval",
        ACTIVE: "Active",
        REJECTED: "Rejected",
        DEACTIVATED: "Deactivated",
    }


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(150))
    designation: Mapped[str] = mapped_column(String(150))  # job title, e.g. "Product Analyst"
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(100))  # never the password itself

    # The unit they picked from the list...
    business_unit_id: Mapped[int | None] = mapped_column(ForeignKey("business_units.id"))
    # ...or, if their unit was missing, what they typed under "Other".
    business_unit_other: Mapped[str] = mapped_column(String(150), default="")

    status: Mapped[str] = mapped_column(String(30), default=UserStatus.EMAIL_UNVERIFIED)
    is_admin: Mapped[bool] = mapped_column(default=False)
    rejection_reason: Mapped[str] = mapped_column(Text, default="")

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)
    approved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    # lazy="joined": load the unit together with the person, so pages can always show it
    # (even the error page, which is drawn after the database session has closed).
    business_unit: Mapped[BusinessUnit | None] = relationship(lazy="joined")

    @property
    def unit_name(self) -> str:
        """The unit to show: the picked one, or what they typed under Other."""
        if self.business_unit:
            return self.business_unit.name
        return self.business_unit_other

    @property
    def job_line(self) -> str:
        """E.g. 'Product Analyst, MF Technology' (or just the designation if no unit)."""
        return ", ".join(part for part in (self.designation, self.unit_name) if part)

    @property
    def status_label(self) -> str:
        return UserStatus.LABELS.get(self.status, self.status)


class EmailCode(Base):
    """A 6-digit code we emailed to someone.

    purpose is "verify_email" or "reset_password" (later also "sign_document").
    Only a fingerprint (hash) of the code is saved, never the code itself.
    """

    __tablename__ = "email_codes"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    purpose: Mapped[str] = mapped_column(String(30))
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    tries: Mapped[int] = mapped_column(default=0)  # wrong guesses so far
    used: Mapped[bool] = mapped_column(default=False)


# ---------------------------------------------------------------------------
# Projects and teams
# ---------------------------------------------------------------------------

class ProjectStatus:
    ACTIVE = "active"
    ARCHIVED = "archived"  # read-only


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default=ProjectStatus.ACTIVE)
    # Which of the 7 steps the project is on (see PROJECT_STEPS in app/project_rules.py).
    current_step: Mapped[int] = mapped_column(default=1)

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime)

    owner: Mapped[User] = relationship()
    members: Mapped[list["ProjectMember"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )

    @property
    def is_archived(self) -> bool:
        return self.status == ProjectStatus.ARCHIVED


class ProjectMember(Base):
    """One person in one team of one project.

    team is one of the keys in TEAMS (app/project_rules.py):
        "pm", "tech", "stakeholder", "sponsor"

    The head of the "pm" team is the Project Manager (PM).
    A person may be in more than one team (the Team page warns about it).
    """

    __tablename__ = "project_members"
    __table_args__ = (UniqueConstraint("project_id", "user_id", "team"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    team: Mapped[str] = mapped_column(String(20))
    is_head: Mapped[bool] = mapped_column(default=False)
    is_deputy: Mapped[bool] = mapped_column(default=False)
    is_sqa_tester: Mapped[bool] = mapped_column(default=False)  # tech team only

    project: Mapped[Project] = relationship(back_populates="members")
    user: Mapped[User] = relationship()


# ---------------------------------------------------------------------------
# Settings the Admin changes in the app (email, Gemini keys...)
# ---------------------------------------------------------------------------

class Setting(Base):
    """One setting, e.g. key="email_method", value="brevo".

    The list of settings, their labels and defaults is in app/app_settings.py.
    Secret values (API keys, passwords) are saved locked (app/secret_box.py).
    """

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


# ---------------------------------------------------------------------------
# Audit log
# ---------------------------------------------------------------------------

class AuditEntry(Base):
    """One line in the activity log: who did what, when, and in which project.

    Entries are only ever added, never changed or deleted.
    """

    __tablename__ = "audit_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id"))
    action: Mapped[str] = mapped_column(String(200))
    details: Mapped[str] = mapped_column(Text, default="")

    actor: Mapped[User | None] = relationship()
    project: Mapped[Project | None] = relationship()
