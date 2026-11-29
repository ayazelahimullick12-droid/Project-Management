"""
The connection to the database.

The tables themselves are described in app/models.py.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app import settings

if settings.DATABASE_URL.startswith("sqlite"):
    # SQLite (used on your computer) needs one extra option to work with a web server.
    engine = create_engine(
        settings.DATABASE_URL,
        connect_args={"check_same_thread": False},
    )
else:
    # MySQL. Free databases allow only a few connections at once, so the app keeps
    # at most DATABASE_MAX_CONNECTIONS open and makes a page wait for a free one.
    engine = create_engine(
        settings.DATABASE_URL,
        pool_size=settings.DATABASE_MAX_CONNECTIONS,
        max_overflow=0,       # never open more than pool_size
        pool_timeout=30,      # seconds a page waits for a free connection
        pool_recycle=280,     # renew connections before the server drops idle ones
        pool_pre_ping=True,   # check a connection still works before using it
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
