"""Tests of the login flow: register, password, e-mailed code, token (mockups 1-3)."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import AppUser, LoginCode
from tests.conftest import TEST_PASSWORD, FakeMailer, log_in

AUTH = "/api/v1/auth"
NEW_USER = {"company_name": "Usine Test", "email": "Nouvel@Exemple.fr", "password": TEST_PASSWORD}


def _register(client: TestClient) -> None:
    assert client.post(f"{AUTH}/register", json=NEW_USER).status_code == 201


def _login(client: TestClient, email: str = "nouvel@exemple.fr") -> str:
    """Password step only; returns the challenge_id."""
    response = client.post(f"{AUTH}/login", json={"email": email, "password": TEST_PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()["challenge_id"]


# --- Register ------------------------------------------------------------------


def test_register_creates_user_and_company(client: TestClient) -> None:
    response = client.post(f"{AUTH}/register", json=NEW_USER)

    assert response.status_code == 201
    body = response.json()
    assert body["user"]["email"] == "nouvel@exemple.fr"  # stored in lower case
    assert body["user"]["username"] == "nouvel"
    assert "password_hash" not in body["user"]  # never sent back
    assert body["company"]["name"] == "Usine Test"
    assert body["company"]["admin_id"] == body["user"]["id"]


def test_register_twice_is_a_conflict(client: TestClient) -> None:
    _register(client)
    response = client.post(f"{AUTH}/register", json={**NEW_USER, "email": "nouvel@exemple.fr"})
    assert response.status_code == 409


def test_register_refuses_short_password(client: TestClient) -> None:
    response = client.post(f"{AUTH}/register", json={**NEW_USER, "password": "court"})
    assert response.status_code == 422


# --- Password step -------------------------------------------------------------


def test_wrong_password_and_unknown_email_get_the_same_answer(client: TestClient) -> None:
    """The answer must not reveal which e-mails have an account."""
    _register(client)
    wrong_password = client.post(f"{AUTH}/login", json={"email": "nouvel@exemple.fr", "password": "x" * 12})
    unknown_email = client.post(f"{AUTH}/login", json={"email": "personne@exemple.fr", "password": "x" * 12})

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_login_sends_a_six_digit_code(client: TestClient, mailer: FakeMailer) -> None:
    _register(client)
    _login(client)

    assert len(mailer.sent) == 1
    email, code = mailer.sent[0]
    assert email == "nouvel@exemple.fr"
    assert len(code) == 6 and code.isdigit()


def test_mail_failure_answers_503_and_keeps_no_code(
    client: TestClient, mailer: FakeMailer, db_session: Session
) -> None:
    _register(client)
    mailer.fail = True

    response = client.post(f"{AUTH}/login", json={"email": "nouvel@exemple.fr", "password": TEST_PASSWORD})

    assert response.status_code == 503
    # Count only this user's codes: real logins may have left rows for other users.
    user_codes = (
        select(func.count())
        .select_from(LoginCode)
        .join(AppUser, AppUser.id == LoginCode.user_id)
        .where(AppUser.email == "nouvel@exemple.fr")
    )
    assert db_session.scalar(user_codes) == 0


# --- Code step -----------------------------------------------------------------


def test_full_login_gives_a_working_token(client: TestClient, mailer: FakeMailer) -> None:
    _register(client)
    headers = log_in(client, mailer, "nouvel@exemple.fr")

    me = client.get(f"{AUTH}/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "nouvel@exemple.fr"


def test_wrong_code_counts_attempts_then_blocks(client: TestClient, mailer: FakeMailer) -> None:
    _register(client)
    challenge = _login(client)
    wrong = "000000" if mailer.last_code() != "000000" else "111111"

    for remaining in (4, 3, 2, 1, 0):
        response = client.post(f"{AUTH}/verify", json={"challenge_id": challenge, "code": wrong})
        assert response.status_code == 401
        assert f"Essais restants : {remaining}" in response.json()["detail"]

    # Even the right code is refused once the 5 attempts are used.
    blocked = client.post(f"{AUTH}/verify", json={"challenge_id": challenge, "code": mailer.last_code()})
    assert blocked.status_code == 429


def test_a_code_works_only_once(client: TestClient, mailer: FakeMailer) -> None:
    _register(client)
    challenge = _login(client)
    body = {"challenge_id": challenge, "code": mailer.last_code()}

    assert client.post(f"{AUTH}/verify", json=body).status_code == 200
    assert client.post(f"{AUTH}/verify", json=body).status_code == 401


def test_expired_code_is_refused(client: TestClient, mailer: FakeMailer, db_session: Session) -> None:
    _register(client)
    challenge = _login(client)
    db_session.execute(update(LoginCode).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))

    response = client.post(f"{AUTH}/verify", json={"challenge_id": challenge, "code": mailer.last_code()})
    assert response.status_code == 401


def test_forged_challenge_is_refused(client: TestClient) -> None:
    response = client.post(f"{AUTH}/verify", json={"challenge_id": "pas-un-jeton", "code": "123456"})
    assert response.status_code == 401


# --- Resend --------------------------------------------------------------------


def test_resend_too_early_is_refused(client: TestClient) -> None:
    _register(client)
    challenge = _login(client)

    response = client.post(f"{AUTH}/resend", json={"challenge_id": challenge})

    assert response.status_code == 429
    assert 0 < int(response.headers["Retry-After"]) <= 60


def test_resend_replaces_the_code(client: TestClient, mailer: FakeMailer, db_session: Session) -> None:
    _register(client)
    old_challenge = _login(client)
    old_code = mailer.last_code()
    # Pretend the first code was sent 2 minutes ago, past the 60 s wait.
    db_session.execute(update(LoginCode).values(created_at=datetime.now(UTC) - timedelta(minutes=2)))

    resent = client.post(f"{AUTH}/resend", json={"challenge_id": old_challenge})
    assert resent.status_code == 200
    assert len(mailer.sent) == 2

    old = client.post(f"{AUTH}/verify", json={"challenge_id": old_challenge, "code": old_code})
    assert old.status_code == 401  # the old code no longer works
    new = client.post(
        f"{AUTH}/verify", json={"challenge_id": resent.json()["challenge_id"], "code": mailer.last_code()}
    )
    assert new.status_code == 200


# --- Protected endpoints -------------------------------------------------------


def test_endpoints_need_a_token(client: TestClient) -> None:
    response = client.get("/api/v1/companies")
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_a_challenge_is_not_an_access_token(client: TestClient) -> None:
    """The token from step 2 (password only) must not open the API."""
    _register(client)
    challenge = _login(client)

    response = client.get("/api/v1/companies", headers={"Authorization": f"Bearer {challenge}"})
    assert response.status_code == 401
