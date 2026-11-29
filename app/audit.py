"""
Writing to the audit log.

Call record(...) whenever someone does something worth remembering.
The caller still has to db.commit() afterwards.
"""

from sqlalchemy.orm import Session

from app.models import AuditEntry, Project, User


def record(
    db: Session,
    action: str,
    actor: User | None = None,
    project: Project | None = None,
    details: str = "",
) -> None:
    """Add one line to the audit log, e.g. record(db, "Created the project", me, project)."""
    db.add(
        AuditEntry(
            action=action,
            actor_id=actor.id if actor else None,
            project_id=project.id if project else None,
            details=details,
        )
    )
