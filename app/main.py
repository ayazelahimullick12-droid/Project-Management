"""
The starting point of the web app.

Run it on your computer with:
    uvicorn app.main:app --reload
then open http://localhost:8000
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app import settings
from app.first_start import prepare_database
from app.pages import go_to, render
from app.routes import admin, auth, home, projects
from app.security import NotAllowed, NotSignedIn


@asynccontextmanager
async def on_start_and_stop(app: FastAPI):
    prepare_database()  # tables, business units, first Admin
    yield


app = FastAPI(
    title=settings.APP_NAME,
    lifespan=on_start_and_stop,
    docs_url=None,   # no public API documentation pages
    redoc_url=None,
)

# The signed cookie that remembers who is signed in (see app/security.py).
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.SECRET_KEY,
    https_only=settings.HTTPS_ONLY_COOKIES,
    same_site="lax",       # the browser won't send it with forms from other websites
    max_age=12 * 60 * 60,  # signed out after 12 hours
)

# CSS and images in app/static/ are served at /static/...
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")

# The pages.
app.include_router(home.router)
app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(admin.router)


@app.exception_handler(NotSignedIn)
async def send_to_sign_in(request: Request, error: NotSignedIn):
    return go_to("/sign-in")


@app.exception_handler(NotAllowed)
async def show_not_allowed(request: Request, error: NotAllowed):
    return render(request, "error.html", {"message": str(error)}, status_code=403)
