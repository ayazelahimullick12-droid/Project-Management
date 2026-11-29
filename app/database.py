"""
The connection to the database.

The tables themselves are described in app/models.py.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app import settings

# SQLite (used on your computer) needs one extra option to work with a web server.
extra_options = {}
if settings.DATABASE_URL.startswith("sqlite"):
    extra_options = {"check_same_thread": False}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=extra_options,
    pool_pre_ping=True,  # re-opens connections the database closed while idle
)

# A "session" is one conversation with the database: read, change, then commit.
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Every table class in app/models.py builds on this."""


def get_db():
    """
    Give one page request its own database session, and close it afterwards.

    Pages ask for it like this:   def my_page(db: Session = Depends(get_db))
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
