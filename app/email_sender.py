"""
Sending emails.

How emails are sent is chosen by the Admin on the Admin → Settings page
(app/app_settings.py):
    off     - email is not set up yet; nothing is sent
    brevo   - Brevo's email API over https (works on Render's free plan)
    smtp    - a normal mail server (Render's FREE plan blocks this)
    console - print the email in the server log (for testing; nothing is sent)

Every other file just calls send_email(...) and doesn't care which method is used.
"""

import json
import smtplib
import urllib.request
from email.message import EmailMessage

from app import app_settings
from app.database import SessionLocal


def send_email(to_address: str, subject: str, body: str) -> bool:
    """Send one plain-text email. Returns True if it went, False if it failed."""
    with SessionLocal() as db:
        config = {info.key: app_settings.get(db, info.key) for info in app_settings.SETTINGS
                  if info.group == app_settings.EMAIL}
        problem = app_settings.email_problem(db)

    if problem:
        print(f"EMAIL NOT SENT to {to_address}: {problem}")
        return False

    try:
        method = config["email_method"]
        if method == "smtp":
            send_with_smtp(config, to_address, subject, body)
        elif method == "brevo":
            send_with_brevo(config, to_address, subject, body)
        else:
            print_to_log(to_address, subject, body)
        return True
    except Exception as error:  # a mail problem must never crash the page
        print(f"EMAIL FAILED to {to_address}: {error}")
        return False


def print_to_log(to_address: str, subject: str, body: str) -> None:
    print("\n" + "=" * 60)
    print(f"EMAIL to: {to_address}")
    print(f"Subject:  {subject}")
    print("-" * 60)
    print(body)
    print("=" * 60 + "\n", flush=True)


def send_with_smtp(config: dict, to_address: str, subject: str, body: str) -> None:
    message = EmailMessage()
    message["From"] = f"{config['email_from_name']} <{config['email_from_address']}>"
    message["To"] = to_address
    message["Subject"] = subject
    message.set_content(body)

    port = int(config["smtp_port"] or 587)
    if config["smtp_security"] == "ssl":
        server = smtplib.SMTP_SSL(config["smtp_host"], port, timeout=20)
    else:
        server = smtplib.SMTP(config["smtp_host"], port, timeout=20)
        server.starttls()  # encrypt the connection
    with server:
        if config["smtp_username"]:
            server.login(config["smtp_username"], config["smtp_password"])
        server.send_message(message)


def send_with_brevo(config: dict, to_address: str, subject: str, body: str) -> None:
    # Brevo's documentation: https://developers.brevo.com/reference/sendtransacemail
    payload = {
        "sender": {"name": config["email_from_name"], "email": config["email_from_address"]},
        "to": [{"email": to_address}],
        "subject": subject,
        "textContent": body,
    }
    request = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "api-key": config["brevo_api_key"],
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=20):
        pass  # a failure raises an error, which send_email catches
