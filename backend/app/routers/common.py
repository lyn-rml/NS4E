"""Small helpers shared by every router, so PATCH and DELETE behave the same everywhere."""

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.models import Base


def apply_update(db: Session, row: Base, changes: BaseModel) -> None:
    """Copy the fields the client actually SENT onto `row`, then commit.

    exclude_unset=True is what makes PATCH partial: a field absent from the JSON
    body is left untouched, while a field sent as null is set to NULL.
    """
    for field, value in changes.model_dump(exclude_unset=True).items():
        setattr(row, field, value)
    db.commit()
    db.refresh(row)  # reload what PostgreSQL may have filled or changed


def create_row(db: Session, row: Base) -> None:
    """Insert `row`, commit, and reload it (id and server defaults come from PostgreSQL)."""
    db.add(row)
    db.commit()
    db.refresh(row)


def delete_row(db: Session, row: Base) -> None:
    """Delete `row`; PostgreSQL's ON DELETE CASCADE removes what depends on it."""
    db.delete(row)
    db.commit()
