"""
Projects and their teams:
    /projects                      - your projects
    /projects/new                  - start a project (you become Owner and PM)
    /projects/{id}                 - overview: steps, about, team
    /projects/{id}/team            - add, remove, head, deputy, SQA tester
    /projects/{id}/activity        - the project's activity log
    /projects/{id}/archive         - the Owner archives it (read-only)

Who may do what is decided in app/project_rules.py.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import project_rules as rules
from app.audit import record
from app.clock import utc_now
from app.database import get_db
from app.models import AuditEntry, Project, ProjectMember, ProjectStatus, User, UserStatus
from app.pages import flash, go_to, render
from app.security import NotAllowed, current_user
from app.todo import Task, tasks_in_project

router = APIRouter(prefix="/projects")

Database = Annotated[Session, Depends(get_db)]
Me = Annotated[User, Depends(current_user)]
FormText = Annotated[str, Form()]


def find_project(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise NotAllowed("That project does not exist.")
    return project


def find_member(project: Project, member_id: int) -> ProjectMember:
    for member in project.members:
        if member.id == member_id:
            return member
    raise NotAllowed("That person is not in this project.")


def projects_for(db: Session, user: User, status: str) -> list[Project]:
    """The projects this person may see. The Admin sees every project."""
    query = select(Project).where(Project.status == status).order_by(Project.created_at.desc())
    if not user.is_admin:
        member_of = select(ProjectMember.project_id).where(ProjectMember.user_id == user.id)
        query = query.where(or_(Project.owner_id == user.id, Project.id.in_(member_of)))
    return list(db.scalars(query))


# ---------------------------------------------------------------------------
# List and create
# ---------------------------------------------------------------------------

def project_status(project: Project, my_tasks: list[Task]) -> dict:
    """Where a project stands for this person, in one sentence (as in the prototype).
    action=True shows it in magenta: it is this person's turn."""
    if project.is_archived:
        return {"text": "Archived · read-only", "action": False}
    if my_tasks:
        more = f" (and {len(my_tasks) - 1} more)" if len(my_tasks) > 1 else ""
        return {"text": f"Your turn: {my_tasks[0].title}{more}", "action": True}
    return {"text": NEXT_STEP_TEXT.get(project.current_step, ""), "action": False}


# What the project is waiting for at each step, until each step is built.
NEXT_STEP_TEXT = {
    1: "Next: describe the request in Questions & facts.",
}


@router.get("")
def projects_page(request: Request, db: Database, me: Me, show: str = "active"):
    status = ProjectStatus.ARCHIVED if show == "archived" else ProjectStatus.ACTIVE
    projects = projects_for(db, me, status)
    tasks = request.state.tasks
    return render(request, "projects/list.html", {
        "section": "projects",
        "projects": projects,
        "statuses": {p.id: project_status(p, tasks_in_project(tasks, p)) for p in projects},
        "archived_count": len(projects_for(db, me, ProjectStatus.ARCHIVED)),
        "show": show,
    })


@router.get("/new")
def new_project_page(request: Request, me: Me):
    return render(request, "projects/new.html", {"section": "projects", "form": {}, "errors": {}})


@router.post("/new")
def create_project(request: Request, db: Database, me: Me, name: FormText = "", description: FormText = ""):
    name, description = name.strip(), description.strip()
    if not name:
        return render(request, "projects/new.html", {
            "section": "projects",
            "form": {"name": name, "description": description},
            "errors": {"name": "Please give the project a name."},
        }, status_code=400)

    # The person who starts the project is its Owner and its PM.
    project = Project(name=name, description=description, owner_id=me.id)
    project.members.append(ProjectMember(user_id=me.id, team="pm", is_head=True))
    db.add(project)
    db.flush()
    record(db, "Created the project", actor=me, project=project)
    db.commit()

    flash(request, "Project created. You are its Owner and Project Manager. Add your team next.")
    return go_to(f"/projects/{project.id}/team")


# ---------------------------------------------------------------------------
# Overview and activity
# ---------------------------------------------------------------------------

def recent_activity(db: Session, project: Project, limit: int) -> list[AuditEntry]:
    query = (
        select(AuditEntry)
        .where(AuditEntry.project_id == project.id)
        .order_by(AuditEntry.at.desc(), AuditEntry.id.desc())
        .limit(limit)
    )
    return list(db.scalars(query))


@router.get("/{project_id}")
def overview_page(request: Request, db: Database, me: Me, project_id: int):
    project = find_project(db, project_id)
    rules.check_can_view(project, me)
    my_tasks = tasks_in_project(request.state.tasks, project)
    return render(request, "projects/overview.html", {
        "section": "projects",
        "project": project,
        "tab": "overview",
        "my_role": rules.my_role(project, me),
        "my_tasks": my_tasks,
        "now_text": project_status(project, my_tasks)["text"],
        "people_count": len({m.user_id for m in project.members} | {project.owner_id}),
        "is_owner": rules.is_owner(project, me),
        "activity": recent_activity(db, project, limit=8),
    })


@router.get("/{project_id}/activity")
def activity_page(request: Request, db: Database, me: Me, project_id: int):
    project = find_project(db, project_id)
    rules.check_can_view(project, me)
    return render(request, "projects/activity.html", {
        "section": "projects",
        "project": project,
        "tab": "activity",
        "activity": recent_activity(db, project, limit=500),
    })


# ---------------------------------------------------------------------------
# Team
# ---------------------------------------------------------------------------

@router.get("/{project_id}/team")
def team_page(request: Request, db: Database, me: Me, project_id: int):
    project = find_project(db, project_id)
    rules.check_can_view(project, me)

    # Everyone who could be added: active accounts.
    people = db.scalars(select(User).where(User.status == UserStatus.ACTIVE).order_by(User.full_name))
    return render(request, "projects/team.html", {
        "section": "projects",
        "project": project,
        "tab": "team",
        "can_manage": rules.can_manage(project, me),
        "people": list(people),
        "in_several_teams": rules.people_in_several_teams(project),
    })


@router.post("/{project_id}/team/add")
def add_member(request: Request, db: Database, me: Me, project_id: int, user_id: FormText = "", team: FormText = ""):
    project = find_project(db, project_id)
    rules.check_can_manage(project, me)

    person = db.get(User, int(user_id)) if user_id.isdigit() else None
    if person is None or person.status != UserStatus.ACTIVE:
        flash(request, "Please choose a person.", "error")
        return go_to(f"/projects/{project.id}/team")
    if team not in rules.TEAMS:
        flash(request, "Please choose a team.", "error")
        return go_to(f"/projects/{project.id}/team")
    if any(m.user_id == person.id and m.team == team for m in project.members):
        flash(request, f"{person.full_name} is already in the {rules.TEAMS[team]}.", "error")
        return go_to(f"/projects/{project.id}/team")

    # The first person added to an empty team becomes its head.
    becomes_head = rules.team_head(project, team) is None
    project.members.append(ProjectMember(user_id=person.id, team=team, is_head=becomes_head))
    record(db, f"Added {person.full_name} to the {rules.TEAMS[team]}", actor=me, project=project)
    db.commit()

    message = f"{person.full_name} added to the {rules.TEAMS[team]}"
    if becomes_head:
        message += f" as {rules.HEAD_TITLES[team]}"
    flash(request, message + ".")
    return go_to(f"/projects/{project.id}/team")


@router.post("/{project_id}/team/{member_id}/make-head")
def make_head(request: Request, db: Database, me: Me, project_id: int, member_id: int):
    project = find_project(db, project_id)
    rules.check_can_manage(project, me)
    member = find_member(project, member_id)

    # Only one head per team: the old head becomes an ordinary member.
    old_head = rules.team_head(project, member.team)
    if old_head:
        old_head.is_head = False
    member.is_head = True
    member.is_deputy = False

    title = rules.HEAD_TITLES[member.team]
    record(db, f"Made {member.user.full_name} the {title}", actor=me, project=project)
    db.commit()
    flash(request, f"{member.user.full_name} is now the {title}.")
    return go_to(f"/projects/{project.id}/team")


@router.post("/{project_id}/team/{member_id}/make-deputy")
def make_deputy(request: Request, db: Database, me: Me, project_id: int, member_id: int):
    project = find_project(db, project_id)
    rules.check_can_manage(project, me)
    member = find_member(project, member_id)
    if member.is_head:
        flash(request, "The head can't also be the deputy.", "error")
        return go_to(f"/projects/{project.id}/team")

    # Only one deputy per team.
    for other in project.members:
        if other.team == member.team:
            other.is_deputy = False
    member.is_deputy = True

    record(db, f"Made {member.user.full_name} the deputy of the {rules.TEAMS[member.team]}", actor=me, project=project)
    db.commit()
    flash(request, f"{member.user.full_name} is now the deputy.")
    return go_to(f"/projects/{project.id}/team")


@router.post("/{project_id}/team/{member_id}/remove-deputy")
def remove_deputy(request: Request, db: Database, me: Me, project_id: int, member_id: int):
    project = find_project(db, project_id)
    rules.check_can_manage(project, me)
    member = find_member(project, member_id)
    member.is_deputy = False
    record(db, f"{member.user.full_name} is no longer a deputy", actor=me, project=project)
    db.commit()
    flash(request, f"{member.user.full_name} is no longer the deputy.")
    return go_to(f"/projects/{project.id}/team")


@router.post("/{project_id}/team/{member_id}/sqa-tester")
def switch_sqa_tester(request: Request, db: Database, me: Me, project_id: int, member_id: int):
    project = find_project(db, project_id)
    rules.check_can_manage(project, me)
    member = find_member(project, member_id)
    if member.team != "tech":
        flash(request, "Only members of the Tech team can be SQA testers.", "error")
        return go_to(f"/projects/{project.id}/team")

    member.is_sqa_tester = not member.is_sqa_tester
    action = "Tagged" if member.is_sqa_tester else "Untagged"
    record(db, f"{action} {member.user.full_name} as an SQA tester", actor=me, project=project)
    db.commit()
    flash(request, f"{action} {member.user.full_name} as an SQA tester.")
    return go_to(f"/projects/{project.id}/team")


@router.post("/{project_id}/team/{member_id}/remove")
def remove_member(request: Request, db: Database, me: Me, project_id: int, member_id: int):
    project = find_project(db, project_id)
    rules.check_can_manage(project, me)
    member = find_member(project, member_id)

    if member.team == "pm" and member.is_head:
        flash(request, "The project always needs a PM. Make someone else the PM first.", "error")
        return go_to(f"/projects/{project.id}/team")

    name, team_name = member.user.full_name, rules.TEAMS[member.team]
    project.members.remove(member)  # deletes the row (cascade="all, delete-orphan")
    record(db, f"Removed {name} from the {team_name}", actor=me, project=project)
    db.commit()
    flash(request, f"{name} removed from the {team_name}.")
    return go_to(f"/projects/{project.id}/team")


# ---------------------------------------------------------------------------
# Archive
# ---------------------------------------------------------------------------

@router.post("/{project_id}/archive")
def archive_project(request: Request, db: Database, me: Me, project_id: int):
    project = find_project(db, project_id)
    if not rules.is_owner(project, me):
        raise NotAllowed("Only the Project Owner can archive the project.")
    if project.is_archived:
        return go_to(f"/projects/{project.id}")

    project.status = ProjectStatus.ARCHIVED
    project.archived_at = utc_now()
    record(db, "Archived the project", actor=me, project=project)
    db.commit()
    flash(request, "The project is archived. It is now read-only.")
    return go_to(f"/projects/{project.id}")


@router.post("/{project_id}/restore")
def restore_project(request: Request, db: Database, me: Me, project_id: int):
    project = find_project(db, project_id)
    if not rules.is_owner(project, me):
        raise NotAllowed("Only the Project Owner can restore the project.")

    project.status = ProjectStatus.ACTIVE
    project.archived_at = None
    record(db, "Restored the project from the archive", actor=me, project=project)
    db.commit()
    flash(request, "The project is active again.")
    return go_to(f"/projects/{project.id}")
