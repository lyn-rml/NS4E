"""FastAPI dependencies that say who is calling.

  * current_user  -> a human administrator, from the Bearer token (all endpoints);
  * config_reader -> the same, OR the simulator with its service key
                     (used only on GET /nodes/{id}/config).
"""

import hmac

from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.auth.security import InvalidTokenError, read_token
from app.config import get_settings
from app.db import get_db
from app.models import AppUser

# auto_error=False: we raise our own 401 (FastAPI's default would be 403).
_bearer = HTTPBearer(auto_error=False)
_service_key = APIKeyHeader(name="X-NS4E-Service-Key", auto_error=False)

_NOT_LOGGED_IN = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Connexion requise.",
    headers={"WWW-Authenticate": "Bearer"},  # standard hint: "send a Bearer token"
)


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> AppUser:
    """Return the logged-in user, or answer 401.

    Reads `Authorization: Bearer <token>`, checks it is a valid *access* token,
    and loads the user (who may have been deleted since the token was made).
    """
    if credentials is None:
        raise _NOT_LOGGED_IN
    try:
        user_id = read_token(credentials.credentials, expected_purpose="access")
    except InvalidTokenError:
        raise _NOT_LOGGED_IN from None

    user = db.get(AppUser, user_id)
    if user is None:
        raise _NOT_LOGGED_IN
    return user


class ServiceAccount:
    """The Java simulator, identified by its service key (not a database user)."""


SIMULATOR = ServiceAccount()


def config_reader(
    service_key: str | None = Depends(_service_key),
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> AppUser | ServiceAccount:
    """Who may read a node's configuration: the simulator (service key) or an admin.

    Least privilege: this dependency is used on ONE read-only endpoint, so a leaked
    key reveals configurations but can change nothing and opens nothing else.
    """
    if service_key is None:
        return current_user(credentials, db)
    expected = get_settings().simulator_api_key
    # compare_digest takes the same time whatever the input, so timing does not
    # reveal how many characters of a guessed key were right. Bytes: any header is accepted.
    if hmac.compare_digest(service_key.encode(), expected.encode()):
        return SIMULATOR
    raise _NOT_LOGGED_IN
