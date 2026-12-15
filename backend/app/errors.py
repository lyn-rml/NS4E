"""Turn database refusals into clear HTTP answers.

PostgreSQL enforces the business rules (CHECK constraints, the zone/station
trigger, foreign keys, unique e-mail). When it refuses a write, it sends a
5-character error code (SQLSTATE). This module maps that code to an HTTP status
and passes PostgreSQL's own message to the client, e.g.
    422 {"detail": "Station \"X\" : le parent 2 doit être une zone", "code": "P0001"}
"""

import logging

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError

logger = logging.getLogger(__name__)

# SQLSTATE -> HTTP status. Only codes that describe the CLIENT's data are listed.
_STATUS_BY_SQLSTATE = {
    "23514": status.HTTP_422_UNPROCESSABLE_CONTENT,  # check_violation (a CHECK said no)
    "23503": status.HTTP_422_UNPROCESSABLE_CONTENT,  # foreign_key_violation (points to nothing valid)
    "23502": status.HTTP_422_UNPROCESSABLE_CONTENT,  # not_null_violation
    "23505": status.HTTP_409_CONFLICT,               # unique_violation (e.g. e-mail or name used)
    "23P01": status.HTTP_409_CONFLICT,               # exclusion_violation (two targets overlap)
}

_FOREIGN_KEY_VIOLATION = "23503"
_DELETE_REFUSED = "Suppression refusée : des éléments en dépendent encore (supprimez-les d'abord)."


def _database_error_handler(request: Request, exc: DBAPIError) -> JSONResponse:
    """Answer 422/409 for a refused write; 500 without details for anything else."""
    sqlstate = getattr(exc.orig, "sqlstate", None)

    # ON DELETE RESTRICT raises the same code as an insert pointing to nothing (23503).
    # On a DELETE it means "still has dependents": a conflict with existing data (409).
    if sqlstate == _FOREIGN_KEY_VIOLATION and request.method == "DELETE":
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT, content={"detail": _DELETE_REFUSED, "code": sqlstate}
        )

    http_status = _STATUS_BY_SQLSTATE.get(sqlstate or "")

    if http_status is None:
        # Not the client's fault (database down, bug in a query...): log everything,
        # tell the client nothing internal.
        logger.exception("Unexpected database error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Erreur interne de la base de données."},
        )

    # diag.message_primary is PostgreSQL's one-line message, without the SQL query.
    message = exc.orig.diag.message_primary if exc.orig is not None else str(exc)
    return JSONResponse(status_code=http_status, content={"detail": message, "code": sqlstate})


def register_error_handlers(app: FastAPI) -> None:
    """Attach the handlers to the application (called by create_app)."""
    app.add_exception_handler(DBAPIError, _database_error_handler)  # type: ignore[arg-type]
