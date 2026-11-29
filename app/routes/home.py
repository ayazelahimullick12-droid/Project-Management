"""
The home page, and /health (Render and keep-awake pings use it).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app import project_rules as rules
from app.database import get_db
from app.models import ProjectStatus, User
from app.pages import render
from app.routes.admin import count_waiting_accounts
from app.routes.projects import projects_for
from app.security import current_user

router = APIRouter()

Database = Annotated[Session, Depends(get_db)]
Me = Annotated[User, Depends(current_user)]


@router.get("/")
def home_page(request: Request, db: Database, me: Me):
    return render(request, "home.html", {
        "projects": projects_for(db, me, ProjectStatus.ACTIVE),
        "steps": rules.PROJECT_STEPS,
        "waiting_accounts": count_waiting_accounts(db) if me.is_admin else 0,
    })


@router.get("/health")
def health():
    return {"ok": True}
