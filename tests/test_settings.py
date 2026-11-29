"""
Tests for Admin → Settings: saving, secret keys, the test email, and sign-up
waiting until email is set up.
"""

from conftest import ADMIN_EMAIL, ADMIN_PASSWORD, sign_in

from app import app_settings
from app.database import SessionLocal
from app.models import Setting


def stored_value(key):
    with SessionLocal() as db:
        row = db.get(Setting, key)
        return row.value if row else None


def test_settings_need_a_signed_in_admin(client):
    # Not signed in: sent to the sign-in page.
    assert "Sign in" in client.get("/admin/settings").text


def test_secret_key_is_saved_locked_and_never_shown(client):
    sign_in(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    response = client.post("/admin/settings", data={
        "email_method": "brevo",
        "email_from_address": "pm@example.com",
        "brevo_api_key": "xkeysib-secret-1234",
        "email_code_minutes": "20",
    })
    assert "Saved:" in response.text

    # Saved locked: the database does not hold the key as typed...
    assert "xkeysib" not in stored_value("brevo_api_key")
    # ...but the app can unlock it.
    with SessionLocal() as db:
        assert app_settings.get(db, "brevo_api_key") == "xkeysib-secret-1234"
        assert app_settings.get_number(db, "email_code_minutes") == 20

    # The page shows only the last 4 characters.
    page = client.get("/admin/settings").text
    assert "xkeysib-secret-1234" not in page
    assert "••••••1234" in page

    # Leaving the box empty keeps the key; the Remove tick clears it.
    client.post("/admin/settings", data={"email_method": "brevo", "email_from_address": "pm@example.com"})
    with SessionLocal() as db:
        assert app_settings.get(db, "brevo_api_key") == "xkeysib-secret-1234"
    client.post("/admin/settings", data={"email_method": "brevo", "email_from_address": "pm@example.com",
                                         "remove_brevo_api_key": "yes"})
    with SessionLocal() as db:
        assert app_settings.get(db, "brevo_api_key") == ""
        assert app_settings.email_problem(db) == "The Brevo API key is missing."


def test_wrong_number_saves_nothing(client):
    sign_in(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    response = client.post("/admin/settings", data={"email_method": "console", "email_code_minutes": "ten"})
    assert response.status_code == 400
    assert "Please type a whole number." in response.text
    assert stored_value("email_code_minutes") is None


def test_audit_log_names_changes_but_not_keys(client):
    sign_in(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    client.post("/admin/settings", data={"email_method": "console", "gemini_key_brd": "AIza-very-secret"})
    log = client.get("/admin/audit-log").text
    assert "Key for the BRD" in log
    assert "AIza-very-secret" not in log


def test_test_email(client, capsys):
    sign_in(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    response = client.post("/admin/settings/test-email")  # the tests use EMAIL_METHOD=console
    assert "Test email sent" in response.text
    assert "Email is working" in capsys.readouterr().out


def test_sign_up_waits_until_email_is_set_up(client):
    sign_in(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    client.post("/admin/settings", data={"email_method": "off"})

    # The Admin is told to set up email...
    assert "Set up email, so new people can sign up" in client.get("/").text
    client.post("/sign-out")

    # ...and sign-up is closed until then.
    assert "Sign-up opens soon" in client.get("/sign-up").text
    client.post("/sign-up", data={"full_name": "X", "designation": "Y", "email": "x@example.com",
                                  "business_unit": "1", "password": "password-123",
                                  "confirm_password": "password-123"})
    with SessionLocal() as db:
        from app.models import User
        assert db.query(User).filter_by(email="x@example.com").first() is None
