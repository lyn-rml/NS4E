"""Shared test fixtures.

  * db_session: each test runs in a transaction rolled back at the end, so tests
    may write anything and the demo data is never changed;
  * mailer: a fake mail sender that remembers the codes instead of sending them;
  * client: the API wired to both fakes;
  * demo_headers / other_headers: logged-in users, ready to call the API.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.auth.mail import MailDeliveryError, get_mailer
from app.auth.security import hash_password
from app.db import engine, get_db
from app.main import create_app
from app.models import AppUser

TEST_PASSWORD = "mot-de-passe-de-test"  # 20 characters, only exists inside rolled-back tests
DEMO_EMAIL = "admin@ns4e.local"


@pytest.fixture
def db_session() -> Iterator[Session]:
    """A database session whose changes disappear after the test."""
    connection = engine.connect()
    transaction = connection.begin()
    # create_savepoint: a commit() inside the code under test only releases a
    # savepoint, so the outer transaction can still roll everything back.
    session = Session(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False)
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@dataclass
class FakeMailer:
    """Stands in for SmtpMailer: keeps (email, code) pairs; can simulate a dead server."""

    sent: list[tuple[str, str]] = field(default_factory=list)
    fail: bool = False

    def send_login_code(self, to_email: str, code: str) -> None:
        if self.fail:
            raise MailDeliveryError("simulated SMTP failure")
        self.sent.append((to_email, code))

    def last_code(self) -> str:
        return self.sent[-1][1]


@pytest.fixture
def mailer() -> FakeMailer:
    return FakeMailer()


@pytest.fixture
def client(db_session: Session, mailer: FakeMailer) -> TestClient:
    """The API, using the test session and the fake mailer."""
    app = create_app()

    def test_db() -> Iterator[Session]:
        # Same behaviour as app.db.get_db: undo a failed write, then re-raise.
        try:
            yield db_session
        except Exception:
            db_session.rollback()
            raise

    app.dependency_overrides[get_db] = test_db
    app.dependency_overrides[get_mailer] = lambda: mailer
    return TestClient(app)


def log_in(client: TestClient, mailer: FakeMailer, email: str, password: str = TEST_PASSWORD) -> dict[str, str]:
    """Run the whole login flow (password, then e-mailed code) and return auth headers."""
    challenge = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert challenge.status_code == 200, challenge.text
    token = client.post(
        "/api/v1/auth/verify",
        json={"challenge_id": challenge.json()["challenge_id"], "code": mailer.last_code()},
    )
    assert token.status_code == 200, token.text
    return {"Authorization": f"Bearer {token.json()['access_token']}"}


@pytest.fixture
def demo_headers(client: TestClient, mailer: FakeMailer, db_session: Session) -> dict[str, str]:
    """Logged in as the demo admin. Its password is replaced for this test only."""
    db_session.execute(
        update(AppUser).where(AppUser.email == DEMO_EMAIL).values(password_hash=hash_password(TEST_PASSWORD))
    )
    return log_in(client, mailer, DEMO_EMAIL)


@pytest.fixture
def other_headers(client: TestClient, mailer: FakeMailer) -> dict[str, str]:
    """Logged in as another administrator, with a company of their own."""
    response = client.post(
        "/api/v1/auth/register",
        json={"company_name": "Autre Usine", "email": "autre@exemple.fr", "password": TEST_PASSWORD},
    )
    assert response.status_code == 201, response.text
    return log_in(client, mailer, "autre@exemple.fr")
