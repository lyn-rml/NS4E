"""Security building blocks: password hashes, login codes and signed tokens.

No database and no HTTP here, only pure functions, so each one is easy to test.

Vocabulary:
  * hash: a one-way fingerprint. You can check a password against it, never read it back.
  * token (JWT): a small text signed with our secret. Whoever holds it proves who they
    are until it expires; nobody can change it without breaking the signature.
"""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Literal

import bcrypt
import jwt

from app.config import get_settings

# bcrypt only reads the first 72 bytes of a password; longer ones are refused
# at the API so two different long passwords can never match.
PASSWORD_MAX_BYTES = 72
_JWT_ALGORITHM = "HS256"

# Two kinds of tokens, never interchangeable:
#   access    -> proves the user is logged in (sent with every request);
#   challenge -> only says "password ok, waiting for the e-mail code".
TokenPurpose = Literal["access", "challenge"]


class InvalidTokenError(Exception):
    """The token is missing, expired, forged, or of the wrong kind."""


# --- Passwords ---------------------------------------------------------------


def hash_password(password: str) -> str:
    """Return a bcrypt hash (with a random salt) of the password."""
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    """Check a password against a bcrypt hash (also those made by pgcrypto in the seed)."""
    return bcrypt.checkpw(password.encode(), password_hash.encode())


# A real hash of a random password, checked when the e-mail is unknown, so a wrong
# e-mail takes as long as a wrong password: timing does not reveal who has an account.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def verify_password_or_dummy(password: str, password_hash: str | None) -> bool:
    """Like verify_password, but spends the same time when there is no user."""
    if password_hash is None:
        verify_password(password, _DUMMY_HASH)
        return False
    return verify_password(password, password_hash)


# --- Login codes ---------------------------------------------------------------


def generate_login_code() -> str:
    """A 6-digit code from the system's secure random source (not `random`)."""
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_login_code(code: str) -> str:
    """Keyed hash (HMAC-SHA256) of a code.

    Only one million codes exist, so a plain hash could be reversed by trying them
    all. With HMAC, trying needs our secret key too, which is not in the database.
    """
    key = get_settings().jwt_secret.encode()
    return hmac.new(key, code.encode(), hashlib.sha256).hexdigest()


def login_code_matches(code: str, code_hash: str) -> bool:
    """Compare in constant time, so response time does not leak how many digits matched."""
    return hmac.compare_digest(hash_login_code(code), code_hash)


# --- Tokens --------------------------------------------------------------------


def create_token(subject_id: int, purpose: TokenPurpose, lifetime: timedelta) -> str:
    """Sign a token for `subject_id` (a user id, or a login_code id for a challenge)."""
    now = datetime.now(UTC)
    claims = {"sub": str(subject_id), "purpose": purpose, "iat": now, "exp": now + lifetime}
    return jwt.encode(claims, get_settings().jwt_secret, algorithm=_JWT_ALGORITHM)


def read_token(token: str, expected_purpose: TokenPurpose) -> int:
    """Check the signature, the expiry and the purpose; return the subject id.

    Raises:
        InvalidTokenError: for any problem; the caller answers 401 without details.
    """
    try:
        # algorithms=[...] is required: it stops a forged token that claims "no algorithm".
        claims = jwt.decode(token, get_settings().jwt_secret, algorithms=[_JWT_ALGORITHM])
    except jwt.PyJWTError as error:
        raise InvalidTokenError(str(error)) from error

    if claims.get("purpose") != expected_purpose:
        raise InvalidTokenError("wrong token purpose")
    try:
        return int(claims["sub"])
    except (KeyError, ValueError) as error:
        raise InvalidTokenError("bad subject") from error
