"""
Tests for accounts: sign up -> confirm email -> Admin approves -> sign in.
"""

from conftest import ADMIN_EMAIL, ADMIN_PASSWORD, last_emailed_code, sign_in, sign_up

from app.database import SessionLocal
from app.models import User, UserStatus


def get_user(email):
    with SessionLocal() as db:
        return db.query(User).filter_by(email=email).one()


def test_first_admin_is_created_and_can_sign_in(client):
    response = sign_in(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    assert response.status_code == 200  # followed the redirect to Home
    assert "Hello, Admin" in response.text


def test_wrong_password_is_refused(client):
    response = sign_in(client, ADMIN_EMAIL, "wrong-password")
    assert "The email or password is not right." in response.text


def test_full_sign_up_and_approval(client, capsys):
    # 1. Sign up -> asked for the emailed code
    response = sign_up(client, "rokeya@example.com")
    assert "Confirm your email" in response.text
    assert get_user("rokeya@example.com").status == UserStatus.EMAIL_UNVERIFIED

    # 2. A wrong code is refused, the right one is accepted
    response = client.post("/verify-email", data={"code": "000000"})
    assert "not right" in response.text
    code = last_emailed_code(capsys.readouterr().out)
    response = client.post("/verify-email", data={"code": code})
    assert "waiting for approval" in response.text
    assert get_user("rokeya@example.com").status == UserStatus.PENDING_APPROVAL

    # 3. Can't sign in before approval
    response = sign_in(client, "rokeya@example.com", "password-123")
    assert "waiting for approval" in response.text

    # 4. The Admin approves
    client.post("/sign-out")
    sign_in(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    user_id = get_user("rokeya@example.com").id
    response = client.post(f"/admin/accounts/{user_id}/approve")
    assert "can now sign in" in response.text
    client.post("/sign-out")

    # 5. Now they can sign in
    response = sign_in(client, "rokeya@example.com", "password-123")
    assert "Hello, Rokeya Begum" in response.text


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


def test_other_business_unit_can_be_added_on_approval(client, capsys):
    client.post("/sign-up", data={
        "full_name": "Karim Ahmed", "designation": "Analyst", "email": "karim@example.com",
        "business_unit": "other", "business_unit_other": "Human Resources",
        "password": "password-123", "confirm_password": "password-123",
    })
    client.post("/verify-email", data={"code": last_emailed_code(capsys.readouterr().out)})

    sign_in(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    user_id = get_user("karim@example.com").id
    client.post(f"/admin/accounts/{user_id}/approve", data={"add_unit_to_list": "yes"})

    user = get_user("karim@example.com")
    assert user.business_unit_other == ""
    with SessionLocal() as db:
        assert db.get(User, user.id).unit_name == "Human Resources"


def test_only_admin_can_open_admin_pages(client, capsys):
    sign_up(client, "normal@example.com")
    client.post("/verify-email", data={"code": last_emailed_code(capsys.readouterr().out)})
    sign_in(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    client.post(f"/admin/accounts/{get_user('normal@example.com').id}/approve")
    client.post("/sign-out")

    sign_in(client, "normal@example.com", "password-123")
    response = client.get("/admin/accounts")
    assert response.status_code == 403


def test_deactivated_person_is_signed_out(client, capsys):
    sign_up(client, "gone@example.com")
    client.post("/verify-email", data={"code": last_emailed_code(capsys.readouterr().out)})
    sign_in(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    user_id = get_user("gone@example.com").id
    client.post(f"/admin/accounts/{user_id}/approve")
    client.post(f"/admin/accounts/{user_id}/deactivate")
    client.post("/sign-out")

    response = sign_in(client, "gone@example.com", "password-123")
    assert "deactivated" in response.text


def test_password_reset(client, capsys):
    client.post("/forgot-password", data={"email": ADMIN_EMAIL})
    code = last_emailed_code(capsys.readouterr().out)
    response = client.post("/reset-password", data={
        "email": ADMIN_EMAIL, "code": code,
        "password": "new-password-9", "confirm_password": "new-password-9",
    })
    assert "Your password has been changed" in response.text
    assert "Hello, Admin" in sign_in(client, ADMIN_EMAIL, "new-password-9").text
