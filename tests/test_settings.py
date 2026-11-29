"""
Tests for Admin → Settings: the Gemini model and keys, saved locked.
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


def test_gemini_key_is_saved_locked_and_never_shown(client):
    sign_in(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    response = client.post("/admin/settings", data={"gemini_key_brd": "AIza-secret-1234"})
    assert "Saved:" in response.text

    # Saved locked: the database does not hold the key as typed...
    assert "AIza" not in stored_value("gemini_key_brd")
    # ...but the app can unlock it.
    with SessionLocal() as db:
        assert app_settings.get(db, "gemini_key_brd") == "AIza-secret-1234"

    # The page shows only the last 4 characters.
    page = client.get("/admin/settings").text
    assert "AIza-secret-1234" not in page
    assert "••••••1234" in page

    # Leaving the box empty keeps the key; the Remove tick clears it.
    client.post("/admin/settings", data={"gemini_model": "gemini-2.5-flash"})
    with SessionLocal() as db:
        assert app_settings.get(db, "gemini_key_brd") == "AIza-secret-1234"
    client.post("/admin/settings", data={"remove_gemini_key_brd": "yes"})
    with SessionLocal() as db:
        assert app_settings.get(db, "gemini_key_brd") == ""


def test_audit_log_names_changes_but_not_keys(client):
    sign_in(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    client.post("/admin/settings", data={"gemini_key_srs": "AIza-very-secret"})
    log = client.get("/admin/audit-log").text
    assert "Key for the SRS" in log
    assert "AIza-very-secret" not in log
