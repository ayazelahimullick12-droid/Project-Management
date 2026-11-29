"""
Every setting the app needs, read from environment variables.

- On your computer they come from the `.env` file (copy `.env.example` to `.env`).
- On Render they are typed into the service's "Environment" page.

Nothing secret (passwords, keys) is ever written in the code itself.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_FOLDER = Path(__file__).parent.parent  # the brac-pm-app folder

load_dotenv(PROJECT_FOLDER / ".env")  # reads the .env file, if there is one


def read(name: str, default: str = "") -> str:
    """Return one environment variable, without spaces around it.
    A missing or empty variable gives the default."""
    value = os.getenv(name, "").strip()
    return value or default


def read_yes_no(name: str, default: str = "false") -> bool:
    """Return True when the variable says true / yes / 1."""
    return read(name, default).lower() in ("true", "yes", "1")


APP_NAME = "BRAC Project Management"

# The address people type to open the app. Used in links inside emails.
SITE_URL = read("SITE_URL", "http://localhost:8000").rstrip("/")

# A long random text used to sign the sign-in cookie.
# Make one with:  python -c "import secrets; print(secrets.token_hex(32))"
SECRET_KEY = read("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY is missing. Copy .env.example to .env and fill it in.")

# True on Render (https). False on your computer (plain http).
HTTPS_ONLY_COOKIES = read_yes_no("HTTPS_ONLY_COOKIES")

# Where the data lives.
#   On your computer: a small SQLite file, nothing to install.
#   On Render: MySQL, e.g. mysql+pymysql://user:password@host:3306/brac_pm
DATABASE_URL = read("DATABASE_URL", f"sqlite:///{PROJECT_FOLDER / 'local.db'}")

# Times are saved in UTC and shown in this time zone.
TIME_ZONE = read("TIME_ZONE", "Asia/Dhaka")

# The first Admin account, created the first time the app starts
# (only if no Admin exists yet). See app/first_start.py.
FIRST_ADMIN_NAME = read("FIRST_ADMIN_NAME", "Admin")
FIRST_ADMIN_EMAIL = read("FIRST_ADMIN_EMAIL").lower()
FIRST_ADMIN_PASSWORD = read("FIRST_ADMIN_PASSWORD")

# How emails are sent. See app/email_sender.py.
#   console = print them in the terminal (for your computer)
#   smtp    = a normal mail server (blocked on Render's free plan)
#   brevo   = Brevo's email API over https (works on Render's free plan)
EMAIL_METHOD = read("EMAIL_METHOD", "console").lower()
EMAIL_FROM_ADDRESS = read("EMAIL_FROM_ADDRESS", "no-reply@example.com")
EMAIL_FROM_NAME = read("EMAIL_FROM_NAME", APP_NAME)

SMTP_HOST = read("SMTP_HOST")
SMTP_PORT = int(read("SMTP_PORT", "587"))
SMTP_USERNAME = read("SMTP_USERNAME")
SMTP_PASSWORD = read("SMTP_PASSWORD")

BREVO_API_KEY = read("BREVO_API_KEY")

# How long an emailed code (email check, password reset) keeps working.
EMAIL_CODE_MINUTES = int(read("EMAIL_CODE_MINUTES", "15"))
