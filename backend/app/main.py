"""Entry point of the NS4E API.

Run it from the backend/ folder:
    .venv/bin/uvicorn app.main:app --reload
Then open http://localhost:8000/docs for the generated, clickable documentation.
"""

import logging

from fastapi import APIRouter, Depends, FastAPI, Response, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth.router import router as auth_router
from app.db import get_db
from app.errors import register_error_handlers
from app.routers import companies, energy, equipment, nodes, readings, sensors

logger = logging.getLogger(__name__)

API_PREFIX = "/api/v1"  # version in the URL: a future v2 can live next to v1

router = APIRouter(prefix=API_PREFIX)


@router.get("/health", tags=["system"])
def health(response: Response, db: Session = Depends(get_db)) -> dict[str, str]:
    """Say whether the API runs and whether it can reach the database.

    Returns:
        {"status": "ok", "database": "ok"} with HTTP 200, or
        {"status": "degraded", "database": "unreachable"} with HTTP 503.
    """
    try:
        db.execute(text("SELECT 1"))  # the cheapest query that needs a real connection
    except SQLAlchemyError:
        # The full error goes to the server log, not to the client:
        # it can contain host names or other internal details.
        logger.exception("Health check: database unreachable")
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "degraded", "database": "unreachable"}
    return {"status": "ok", "database": "ok"}


def create_app() -> FastAPI:
    """Build the FastAPI application and register its routes.

    A factory function (instead of a global built at import) lets tests
    create a fresh app whenever they need one.
    """
    app = FastAPI(
        title="NS4E API",
        description="Neuro-Symbolic for Energy Efficiency: configuration, measurements, decisions.",
        version="0.1.0",
    )
    app.include_router(router)
    # Every group of endpoints lives under /api/v1 (see the API table in the plan).
    for group in (auth_router, companies.router, nodes.router, equipment.router,
                  sensors.router, energy.router, readings.router):
        app.include_router(group, prefix=API_PREFIX)
    register_error_handlers(app)
    return app


app = create_app()
