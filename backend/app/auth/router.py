"""Login endpoints (mockups 1-3): /auth/register, /login, /verify, /resend, /me.

The flow:
  1. register  -> account + company created (no token yet);
  2. login     -> password checked, a 6-digit code is e-mailed, a `challenge_id` returned;
  3. verify    -> challenge_id + code checked, the access token is returned;
  (3b. resend  -> a new code for the same login, at most once every 60 s.)
Only step 3 gives a token: knowing the password alone is not enough to log in.
"""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.deps import current_user
from app.auth.mail import MailDeliveryError, Mailer, get_mailer
from app.auth.security import (
    InvalidTokenError,
    create_token,
    generate_login_code,
    hash_login_code,
    hash_password,
    login_code_matches,
    read_token,
    verify_password_or_dummy,
)
from app.config import get_settings
from app.db import get_db
from app.models import AppUser, Company, LoginCode
from app.schemas import (
    ChallengeResponse,
    CompanyRead,
    LoginRequest,
    RegisterRequest,
    RegisterResponse,
    ResendRequest,
    TokenResponse,
    UserRead,
    VerifyRequest,
)

router = APIRouter(prefix="/auth", tags=["auth"])

# One message for "unknown e-mail" and "wrong password": the answer must not tell
# an attacker which e-mails have an account.
_BAD_CREDENTIALS = HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou mot de passe incorrect.")
_BAD_CHALLENGE = HTTPException(status.HTTP_401_UNAUTHORIZED, "Code expiré ou invalide : reconnectez-vous.")


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=RegisterResponse)
def register(body: RegisterRequest, db: Session = Depends(get_db)) -> RegisterResponse:
    """Create an administrator account and its company (US-01, mockup 1)."""
    if db.scalar(select(AppUser.id).where(func.lower(AppUser.email) == body.email)) is not None:
        # Checked here for a clear message; the UNIQUE constraint still guards
        # against two simultaneous sign-ups (it would answer 409 too).
        raise HTTPException(status.HTTP_409_CONFLICT, "Un compte existe déjà avec cet e-mail.")

    user = AppUser(
        username=body.email.split("@")[0],  # not asked on the form; can be changed later
        email=body.email,
        password_hash=hash_password(body.password),
    )
    company = Company(name=body.company_name, admin=user)
    db.add_all([user, company])
    db.commit()  # one transaction: both rows, or neither
    return RegisterResponse(user=UserRead.model_validate(user), company=CompanyRead.model_validate(company))


def _send_new_code(db: Session, user: AppUser, mailer: Mailer) -> ChallengeResponse:
    """Create a login code for `user`, e-mail it, and return the challenge to verify it.

    The code is saved only if the e-mail could be sent, so a mail failure never
    leaves a usable code that nobody received.
    """
    settings = get_settings()
    now = datetime.now(UTC)
    code = generate_login_code()
    login_code = LoginCode(
        user_id=user.id,
        code_hash=hash_login_code(code),  # the plain code exists only in the e-mail
        created_at=now,
        expires_at=now + timedelta(minutes=settings.login_code_minutes),
    )
    db.add(login_code)
    db.flush()  # sends the INSERT now, so login_code.id is known

    try:
        mailer.send_login_code(user.email, code)
    except MailDeliveryError:
        db.rollback()
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Le service e-mail est indisponible, réessayez plus tard."
        ) from None
    db.commit()

    return ChallengeResponse(
        # A signed token, not the raw id: it cannot be guessed or changed.
        challenge_id=create_token(login_code.id, "challenge", timedelta(minutes=settings.login_code_minutes)),
        expires_at=login_code.expires_at,
        resend_after_seconds=settings.login_code_resend_seconds,
    )


def _load_pending_code(db: Session, challenge_id: str) -> LoginCode:
    """Read the challenge and lock its login code row; 401 if it is unusable.

    with_for_update (SELECT ... FOR UPDATE) locks the row until commit, so two
    simultaneous tries cannot both use the same attempt or the same code.
    """
    try:
        code_id = read_token(challenge_id, expected_purpose="challenge")
    except InvalidTokenError:
        raise _BAD_CHALLENGE from None

    login_code = db.scalar(select(LoginCode).where(LoginCode.id == code_id).with_for_update())
    if login_code is None or login_code.used_at is not None or login_code.expires_at <= datetime.now(UTC):
        raise _BAD_CHALLENGE
    return login_code


@router.post("/login", response_model=ChallengeResponse)
def login(body: LoginRequest, db: Session = Depends(get_db), mailer: Mailer = Depends(get_mailer)) -> ChallengeResponse:
    """Check e-mail + password, then e-mail a 6-digit code (mockup 2)."""
    user = db.scalar(select(AppUser).where(func.lower(AppUser.email) == body.email))
    # The password is always checked (against a dummy hash if there is no user),
    # so both failures take the same time.
    password_ok = verify_password_or_dummy(body.password, user.password_hash if user else None)
    if user is None or not password_ok:
        raise _BAD_CREDENTIALS
    return _send_new_code(db, user, mailer)


@router.post("/verify", response_model=TokenResponse)
def verify(body: VerifyRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Check the e-mailed code and return the access token (mockup 3)."""
    settings = get_settings()
    login_code = _load_pending_code(db, body.challenge_id)

    if login_code.attempts >= settings.login_code_max_attempts:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Trop d'essais : reconnectez-vous pour un nouveau code.")

    if not login_code_matches(body.code, login_code.code_hash):
        login_code.attempts += 1
        db.commit()  # the failed attempt must be counted even though we answer an error
        remaining = settings.login_code_max_attempts - login_code.attempts
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"Code incorrect. Essais restants : {remaining}.")

    login_code.used_at = datetime.now(UTC)  # a code works only once
    db.commit()
    lifetime = timedelta(minutes=settings.access_token_minutes)
    return TokenResponse(
        access_token=create_token(login_code.user_id, "access", lifetime),
        expires_in=int(lifetime.total_seconds()),
    )


@router.post("/resend", response_model=ChallengeResponse)
def resend(body: ResendRequest, db: Session = Depends(get_db), mailer: Mailer = Depends(get_mailer)) -> ChallengeResponse:
    """Replace the pending code by a new one (mockup 3, "Renvoyer le code")."""
    settings = get_settings()
    login_code = _load_pending_code(db, body.challenge_id)

    wait = login_code.created_at + timedelta(seconds=settings.login_code_resend_seconds) - datetime.now(UTC)
    if wait > timedelta(0):
        seconds = int(wait.total_seconds()) + 1
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Attendez {seconds} s avant de redemander un code.",
            headers={"Retry-After": str(seconds)},  # standard header: when to try again
        )

    login_code.expires_at = datetime.now(UTC)  # the old code stops working
    return _send_new_code(db, login_code.user, mailer)


@router.get("/me", response_model=UserRead)
def me(user: AppUser = Depends(current_user)) -> AppUser:
    """The logged-in user."""
    return user
