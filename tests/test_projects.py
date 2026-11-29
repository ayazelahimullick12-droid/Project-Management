"""
Tests for projects and teams.
"""

from conftest import ADMIN_EMAIL, ADMIN_PASSWORD, last_emailed_code, sign_in, sign_up

from app.database import SessionLocal
from app.models import Project, User


def make_active_person(client, capsys, email, full_name):
    """Sign someone up, confirm their email and have the Admin approve them."""
    sign_up(client, email, full_name=full_name)
    client.post("/verify-email", data={"code": last_emailed_code(capsys.readouterr().out)})
    sign_in(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    with SessionLocal() as db:
        user_id = db.query(User).filter_by(email=email).one().id
    client.post(f"/admin/accounts/{user_id}/approve")
    client.post("/sign-out")
    return user_id


def the_project():
    with SessionLocal() as db:
        project = db.query(Project).one()
        _ = [(m.team, m.is_head, m.user.full_name) for m in project.members]  # load before closing
        return project


def test_creator_becomes_owner_and_pm(client, capsys):
    make_active_person(client, capsys, "pm@example.com", "Pia Manager")
    sign_in(client, "pm@example.com", "password-123")

    response = client.post("/projects/new", data={"name": "Shuchona Loan in ERP", "description": "A new loan"})
    assert "You are its Owner and Project Manager" in response.text

    project = the_project()
    assert project.members[0].team == "pm" and project.members[0].is_head


def test_team_add_head_and_remove(client, capsys):
    dev_id = make_active_person(client, capsys, "dev@example.com", "Dev One")
    make_active_person(client, capsys, "pm@example.com", "Pia Manager")
    sign_in(client, "pm@example.com", "password-123")
    client.post("/projects/new", data={"name": "Project A"})
    project = the_project()

    # The first person in an empty team becomes its head.
    response = client.post(f"/projects/{project.id}/team/add", data={"user_id": str(dev_id), "team": "tech"})
    assert "as Tech head" in response.text

    # Adding the same person to the same team again is refused.
    response = client.post(f"/projects/{project.id}/team/add", data={"user_id": str(dev_id), "team": "tech"})
    assert "already in the Tech team" in response.text

    # The PM (head of the pm team) can't be removed.
    pm_member = next(m for m in the_project().members if m.team == "pm")
    response = client.post(f"/projects/{project.id}/team/{pm_member.id}/remove")
    assert "always needs a PM" in response.text

    # Someone in two teams triggers the warning.
    client.post(f"/projects/{project.id}/team/add", data={"user_id": str(dev_id), "team": "stakeholder"})
    response = client.get(f"/projects/{project.id}/team")
    assert "could approve their own work" in response.text


def test_outsider_cannot_see_or_change_a_project(client, capsys):
    make_active_person(client, capsys, "outsider@example.com", "Out Sider")
    make_active_person(client, capsys, "pm@example.com", "Pia Manager")
    sign_in(client, "pm@example.com", "password-123")
    client.post("/projects/new", data={"name": "Secret Project"})
    project = the_project()
    client.post("/sign-out")

    sign_in(client, "outsider@example.com", "password-123")
    assert client.get(f"/projects/{project.id}").status_code == 403
    assert client.post(f"/projects/{project.id}/archive").status_code == 403
    assert "Secret Project" not in client.get("/projects").text


def test_archived_project_is_read_only(client, capsys):
    other_id = make_active_person(client, capsys, "other@example.com", "Other Person")
    make_active_person(client, capsys, "pm@example.com", "Pia Manager")
    sign_in(client, "pm@example.com", "password-123")
    client.post("/projects/new", data={"name": "Old Project"})
    project = the_project()

    client.post(f"/projects/{project.id}/archive")
    response = client.post(f"/projects/{project.id}/team/add", data={"user_id": str(other_id), "team": "tech"})
    assert response.status_code == 403
    assert "archived" in response.text
