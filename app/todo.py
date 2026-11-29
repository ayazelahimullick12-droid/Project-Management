"""
The "To do" list: everything waiting for one person, oldest first.

Each item is a Task with a title, the project it belongs to (if any), how long it
has waited, the button text and where the button goes. Home shows the list, the
logo shows how many there are, and project pages show the ones in that project.

More kinds of task are added in later steps (questions, approvals, tests...).
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import app_settings
from app import project_rules as rules
from app.models import Project, ProjectMember, ProjectStatus, User, UserStatus


@dataclass
class Task:
    title: str
    button: str
    url: str
    since: datetime | None = None
    project: Project | None = None
    place: str = ""  # shown instead of a project, e.g. "Admin"


def tasks_for(db: Session, user: User) -> list[Task]:
    tasks: list[Task] = []

    # The Admin sets up email first: without it nobody can sign up.
    if user.is_admin and app_settings.email_problem(db):
        tasks.append(Task(
            title="Set up email, so new people can sign up",
            button="Set up",
            url="/admin/settings",
            place="Admin",
        ))

    # The Admin approves new accounts.
    if user.is_admin:
        waiting = db.scalars(
            select(User).where(User.status == UserStatus.PENDING_APPROVAL).order_by(User.created_at)
        )
        for person in waiting:
            tasks.append(Task(
                title=f"Approve or reject the account of {person.full_name}",
                button="Review",
                url=f"/admin/accounts/{person.id}",
                since=person.created_at,
                place="Admin",
            ))

    # The Owner or PM of a project that has nobody else yet: add the team.
    member_of = select(ProjectMember.project_id).where(ProjectMember.user_id == user.id)
    projects = db.scalars(
        select(Project)
        .where(Project.status == ProjectStatus.ACTIVE)
        .where(or_(Project.owner_id == user.id, Project.id.in_(member_of)))
    )
    for project in projects:
        others = {m.user_id for m in project.members} - {project.owner_id}
        if rules.can_manage(project, user) and not others:
            tasks.append(Task(
                title="Add people to the team",
                button="Add people",
                url=f"/projects/{project.id}/team",
                since=project.created_at,
                project=project,
            ))

    tasks.sort(key=lambda t: t.since or datetime.min)  # oldest first; set-up tasks (no date) on top
    return tasks


def tasks_in_project(tasks: list[Task], project: Project) -> list[Task]:
    return [t for t in tasks if t.project is not None and t.project.id == project.id]
