"""Tests of GET /api/v1/health: the API answers, with and without a database."""

from collections.abc import Iterator

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.db import get_db
from app.main import create_app


def test_health_ok_with_real_database() -> None:
    """With the local ns4e database running, the API reports everything ok."""
    client = TestClient(create_app())

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


class _BrokenSession:
    """Stands in for a SQLAlchemy session whose database is down."""

    def execute(self, *args: object, **kwargs: object) -> None:
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))


def test_health_reports_unreachable_database() -> None:
    """When the database fails, the API still answers, with 503 and no internal details."""
    app = create_app()

    def broken_db() -> Iterator[_BrokenSession]:
        yield _BrokenSession()

    # dependency_overrides swaps get_db for our fake, only inside this app.
    app.dependency_overrides[get_db] = broken_db
    client = TestClient(app)

    response = client.get("/api/v1/health")

    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "database": "unreachable"}
