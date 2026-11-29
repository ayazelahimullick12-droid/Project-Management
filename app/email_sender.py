"""
Sending emails.

settings.EMAIL_METHOD picks how:
    console - print the email in the terminal (for your computer; nothing is sent)
    smtp    - a normal mail server. Render's FREE plan blocks this.
    brevo   - Brevo's email API over https. Works on Render's free plan.

Every other file just calls send_email(...) and doesn't care which method is used.
"""

import json
import smtplib
import urllib.request
from email.message import EmailMessage

from app import settings


def send_email(to_address: str, subject: str, body: str) -> bool:
    """Send one plain-text email. Returns True if it went, False if it failed."""
    try:
        if settings.EMAIL_METHOD == "smtp":
            send_with_smtp(to_address, subject, body)
        elif settings.EMAIL_METHOD == "brevo":
            send_with_brevo(to_address, subject, body)
        else:
            print_to_terminal(to_address, subject, body)
        return True
    except Exception as error:  # a mail problem must never crash the page
        print(f"EMAIL FAILED to {to_address}: {error}")
        return False


def print_to_terminal(to_address: str, subject: str, body: str) -> None:
    print("\n" + "=" * 60)
    print(f"EMAIL to: {to_address}")
    print(f"Subject:  {subject}")
    print("-" * 60)
    print(body)
    print("=" * 60 + "\n")


def send_with_smtp(to_address: str, subject: str, body: str) -> None:
    message = EmailMessage()
    message["From"] = f"{settings.EMAIL_FROM_NAME} <{settings.EMAIL_FROM_ADDRESS}>"
    message["To"] = to_address
    message["Subject"] = subject
    message.set_content(body)

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=20) as server:
        server.starttls()  # encrypt the connection
        if settings.SMTP_USERNAME:
            server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        server.send_message(message)


def send_with_brevo(to_address: str, subject: str, body: str) -> None:
    # Brevo's documentation: https://developers.brevo.com/reference/sendtransacemail
    payload = {
        "sender": {"name": settings.EMAIL_FROM_NAME, "email": settings.EMAIL_FROM_ADDRESS},
        "to": [{"email": to_address}],
        "subject": subject,
        "textContent": body,
    }
    request = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "api-key": settings.BREVO_API_KEY,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=20):
        pass  # a failure raises an error, which send_email catches
