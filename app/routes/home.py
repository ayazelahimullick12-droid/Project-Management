"""
The home page ("To do"), and /health (Render and keep-awake pings use it).

The list of tasks itself is made in app/todo.py (current_user puts it in request.state.tasks).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app import display
from app.models import User
from app.pages import render
from app.security import current_user

router = APIRouter()

Me = Annotated[User, Depends(current_user)]


@router.get("/")
def home_page(request: Request, me: Me):
    return render(request, "home.html", {
        "today": display.today_text(),
        "greeting": display.greeting(),
    })


@router.get("/health")
def health():
    return {"ok": True}
