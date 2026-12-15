"""Database connection: one engine for the whole app, one session per HTTP request."""

from collections.abc import Iterator

from sqlalchemy import URL, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

_settings = get_settings()

# URL.create escapes special characters in the password itself,
# which a hand-built "postgresql://user:pass@host" string would not.
DATABASE_URL = URL.create(
    drivername="postgresql+psycopg",  # SQLAlchemy dialect + psycopg 3 driver
    username=_settings.db_user,
    password=_settings.db_password,
    host=_settings.db_host,
    port=_settings.db_port,
    database=_settings.db_name,
)

# The engine keeps a pool of open connections and reuses them between requests.
# pool_pre_ping checks a connection before using it, so a database restart
# does not make the next request fail.
engine = create_engine(DATABASE_URL, pool_pre_ping=True)

# expire_on_commit=False: objects stay readable after commit (needed to return them as JSON).
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: open a session for one request and always close it afterwards.

    Yields:
        A SQLAlchemy session. The code after `yield` runs once the endpoint is done,
        even if it raised an error, so connections go back to the pool.
    """
    session = SessionLocal()
    try:
        yield session
    except Exception:
        # A failed write (e.g. a CHECK refused it) leaves the transaction unusable:
        # undo it, then let the error reach the error handlers (app/errors.py).
        session.rollback()
        raise
    finally:
        session.close()
