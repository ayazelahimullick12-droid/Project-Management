"""
Shared setup for the tests. Run all tests with:   pytest

Each test gets a brand-new empty database, an Admin account, and a "browser"
(client) to click through the app with.
"""

import os
import re
import sys
from pathlib import Path

import pytest

# Settings must be in place BEFORE the app is imported.
TEST_DB = Path(__file__).parent / "test.db"
os.environ.update({
    "SECRET_KEY": "test-secret-key",
    "DATABASE_URL": f"sqlite:///{TEST_DB}",
    "FIRST_ADMIN_EMAIL": "admin@example.com",
    "FIRST_ADMIN_PASSWORD": "admin-password-1",
    "EMAIL_METHOD": "console",
    "HTTPS_ONLY_COOKIES": "false",
})
sys.path.insert(0, str(Path(__file__).parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "admin-password-1"


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)  # start every test from an empty database
    with TestClient(app) as test_client:  # "with" runs the app's first-start code
        yield test_client


def last_emailed_code(captured_output: str) -> str:
    """Emails are printed (EMAIL_METHOD=console). Find the newest 6-digit code."""
    codes = re.findall(r"code is: (\d{6})", captured_output)
    assert codes, "no code was emailed"
    return codes[-1]


def sign_in(client, email, password):
    return client.post("/sign-in", data={"email": email, "password": password})


def sign_up(client, email, full_name="Rokeya Begum", unit="1"):
    return client.post("/sign-up", data={
        "full_name": full_name,
        "designation": "Product Analyst",
        "email": email,
        "business_unit": unit,
        "password": "password-123",
        "confirm_password": "password-123",
    })
