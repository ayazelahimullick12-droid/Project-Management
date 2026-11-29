"""
Tests for accounts: sign up -> the Admin approves -> sign in.
The app sends no emails.
"""

from conftest import ADMIN_EMAIL, ADMIN_PASSWORD, approve, sign_in, sign_up

from app.database import SessionLocal
from app.models import User, UserStatus


def get_user(email):
    with SessionLocal() as db:
        return db.query(User).filter_by(email=email).one()


def test_first_admin_is_created_and_can_sign_in(client):
    response = sign_in(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    assert response.status_code == 200  # followed the redirect to Home
    assert ", Admin</h1>" in response.text


def test_wrong_password_is_refused(client):
    response = sign_in(client, ADMIN_EMAIL, "wrong-password")
    assert "The email or password is not right." in response.text


def test_full_sign_up_and_approval(client):
    # 1. Sign up -> waiting for the Admin
    response = sign_up(client, "rokeya@example.com")
    assert "waiting for approval" in response.text
    assert get_user("rokeya@example.com").status == UserStatus.PENDING_APPROVAL

    # 2. Can't sign in before approval
    response = sign_in(client, "rokeya@example.com", "password-123")
    assert "waiting for approval" in response.text

    # 3. The Admin sees it in their To do, and approves
    sign_in(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    assert "Approve or reject the account of Rokeya Begum" in client.get("/").text
    user_id = get_user("rokeya@example.com").id
    response = client.post(f"/admin/accounts/{user_id}/approve")
    assert "can now sign in" in response.text
    client.post("/sign-out")

    # 4. Now they can sign in
    response = sign_in(client, "rokeya@example.com", "password-123")
    assert ", Rokeya</h1>" in response.text


def test_rejected_person_sees_the_reason(client):
    sign_up(client, "no@example.com")
    sign_in(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    client.post(f"/admin/accounts/{get_user('no@example.com').id}/reject", data={"reason": "Not BRAC staff"})
    client.post("/sign-out")
    response = sign_in(client, "no@example.com", "password-123")
    assert "Reason: Not BRAC staff" in response.text


def test_sign_up_checks_the_fields(client):
    response = client.post("/sign-up", data={
        "full_name": "", "designation": "", "email": "not-an-email",
        "business_unit": "", "password": "short", "confirm_password": "other",
    })
    assert response.status_code == 400
    assert "Please enter your full name." in response.text
    assert "Please enter a valid email address." in response.text
    assert "Please choose your business unit." in response.text
    assert "Use at least 8 characters." in response.text


def test_same_email_cannot_sign_up_twice(client):
    sign_up(client, "dup@example.com")
    response = sign_up(client, "dup@example.com")
    assert "already exists" in response.text


def test_other_business_unit_can_be_added_on_approval(client):
    client.post("/sign-up", data={
        "full_name": "Karim Ahmed", "designation": "Analyst", "email": "karim@example.com",
        "business_unit": "other", "business_unit_other": "Human Resources",
        "password": "password-123", "confirm_password": "password-123",
    })
    sign_in(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    user_id = get_user("karim@example.com").id
    client.post(f"/admin/accounts/{user_id}/approve", data={"add_unit_to_list": "yes"})

    user = get_user("karim@example.com")
    assert user.business_unit_other == ""
    with SessionLocal() as db:
        assert db.get(User, user.id).unit_name == "Human Resources"


def test_only_admin_can_open_admin_pages(client):
    sign_up(client, "normal@example.com")
    approve(client, "normal@example.com")
    sign_in(client, "normal@example.com", "password-123")
    assert client.get("/admin/accounts").status_code == 403


def test_deactivated_person_cannot_sign_in(client):
    sign_up(client, "gone@example.com")
    user_id = approve(client, "gone@example.com")
    sign_in(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    client.post(f"/admin/accounts/{user_id}/deactivate")
    client.post("/sign-out")
    response = sign_in(client, "gone@example.com", "password-123")
    assert "deactivated" in response.text


def test_admin_sets_a_new_password(client):
    sign_up(client, "forgot@example.com")
    user_id = approve(client, "forgot@example.com")
    sign_in(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    response = client.post(f"/admin/accounts/{user_id}/set-password",
                           data={"password": "temporary-99", "confirm_password": "temporary-99"})
    assert "New password set" in response.text
    client.post("/sign-out")
    assert ", Rokeya</h1>" in sign_in(client, "forgot@example.com", "temporary-99").text


def test_change_my_password(client):
    sign_in(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    response = client.post("/my-password", data={
        "current_password": "wrong", "password": "new-password-9", "confirm_password": "new-password-9",
    })
    assert "Your current password is not right." in response.text

    response = client.post("/my-password", data={
        "current_password": ADMIN_PASSWORD, "password": "new-password-9", "confirm_password": "new-password-9",
    })
    assert "Your password has been changed." in response.text
    client.post("/sign-out")
    assert ", Admin</h1>" in sign_in(client, ADMIN_EMAIL, "new-password-9").text
