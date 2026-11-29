"""
The rules about projects and teams: the 7 steps, the teams, the role names,
and who may see or change a project.

Keep these rules here, not inside the page code, so they are easy to find and change.
"""

from app.models import Project, ProjectMember, User
from app.security import NotAllowed

# The 7 steps every project goes through (FEATURES.md section 1), named as in the prototype.
# The 7th, "Finished", is reached when user testing is signed off.
PROJECT_STEPS = [
    "Gathering information",
    "Proposal and charter",
    "Business requirements",
    "Software requirements",
    "Technical testing",
    "User testing",
    "Finished",
]


def step_text(project: Project) -> str:
    """E.g. 'Step 3 of 7: Business requirements', or 'Finished'."""
    if project.current_step >= len(PROJECT_STEPS):
        return "Finished"
    return f"Step {project.current_step} of {len(PROJECT_STEPS)}: {PROJECT_STEPS[project.current_step - 1]}"


def my_role(project: Project, user: User) -> str:
    """This person's role(s) in the project, e.g. 'Project Owner · Project Manager (PM)'."""
    roles = []
    if is_owner(project, user):
        roles.append("Project Owner")
    roles += [role_title(m) for m in project.members if m.user_id == user.id]
    if not roles and user.is_admin:
        roles.append("Admin (can read)")
    return " · ".join(roles)

# The teams of a project. The key is saved in the database; the text is shown.
TEAMS = {
    "pm": "PM team",
    "tech": "Tech team",
    "stakeholder": "Stakeholder team",
    "sponsor": "Sponsor team",
}

# What the head and the other members of each team are called.
HEAD_TITLES = {
    "pm": "Project Manager",
    "tech": "Tech head",
    "stakeholder": "Stakeholder head",
    "sponsor": "Sponsor head",
}
MEMBER_TITLES = {
    "pm": "PM team member",
    "tech": "Developer",
    "stakeholder": "Stakeholder",
    "sponsor": "Sponsor",
}


def role_title(member: ProjectMember) -> str:
    """E.g. 'Tech head', 'Developer · SQA tester', 'Stakeholder (deputy)'."""
    title = HEAD_TITLES[member.team] if member.is_head else MEMBER_TITLES[member.team]
    if member.is_deputy:
        title += " (deputy)"
    if member.is_sqa_tester:
        title += " · SQA tester"
    return title


def team_members(project: Project, team: str) -> list[ProjectMember]:
    """The members of one team: head first, then deputy, then the rest by name."""
    members = [m for m in project.members if m.team == team]
    return sorted(members, key=lambda m: (not m.is_head, not m.is_deputy, m.user.full_name))


def team_head(project: Project, team: str) -> ProjectMember | None:
    for member in project.members:
        if member.team == team and member.is_head:
            return member
    return None


def is_owner(project: Project, user: User) -> bool:
    return project.owner_id == user.id


def is_pm(project: Project, user: User) -> bool:
    """The PM is the head of the Project Management team."""
    pm = team_head(project, "pm")
    return pm is not None and pm.user_id == user.id


def is_member(project: Project, user: User) -> bool:
    return is_owner(project, user) or any(m.user_id == user.id for m in project.members)


def can_view(project: Project, user: User) -> bool:
    """Members of the project can see it. The Admin can see every project."""
    return user.is_admin or is_member(project, user)


def can_manage(project: Project, user: User) -> bool:
    """The Owner and the PM hold the 'master key'. Archived projects are read-only."""
    if project.is_archived:
        return False
    return is_owner(project, user) or is_pm(project, user)


def check_can_view(project: Project, user: User) -> None:
    if not can_view(project, user):
        raise NotAllowed("You are not part of this project.")


def check_can_manage(project: Project, user: User) -> None:
    if project.is_archived:
        raise NotAllowed("This project is archived, so it can't be changed.")
    if not can_manage(project, user):
        raise NotAllowed("Only the Project Owner or the Project Manager can do this.")


def people_in_several_teams(project: Project) -> list[User]:
    """People in more than one team. They could end up approving their own work."""
    teams_per_person: dict[int, set[str]] = {}
    users: dict[int, User] = {}
    for member in project.members:
        teams_per_person.setdefault(member.user_id, set()).add(member.team)
        users[member.user_id] = member.user
    return [users[uid] for uid, teams in teams_per_person.items() if len(teams) > 1]
