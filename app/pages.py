"""
Small helpers every page uses: showing a template, redirecting, and
one-time messages ("flash" messages) like "Project created".
"""

from pathlib import Path

from fastapi import Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.clock import local_time_text

templates = Jinja2Templates(directory=Path(__file__).parent / "templates")

# In templates, write  {{ some_time | local_time }}  to show Dhaka time.
templates.env.filters["local_time"] = local_time_text


def render(request: Request, template_name: str, context: dict | None = None, status_code: int = 200):
    """Show an HTML template from app/templates/."""
    return templates.TemplateResponse(request, template_name, context or {}, status_code=status_code)


def go_to(url: str) -> RedirectResponse:
    """Send the browser to another page (used after a form is saved)."""
    return RedirectResponse(url, status_code=303)


def flash(request: Request, message: str, kind: str = "success") -> None:
    """Show a message once, on the next page. kind is "success" or "error"."""
    messages = request.session.get("flash_messages", [])
    messages.append({"message": message, "kind": kind})
    request.session["flash_messages"] = messages


def take_flash_messages(request: Request) -> list[dict]:
    """Used by base.html: returns the waiting messages and removes them."""
    return request.session.pop("flash_messages", [])


templates.env.globals["take_flash_messages"] = take_flash_messages
