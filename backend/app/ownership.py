"""Ownership: a user may only see and change the data of the companies they administer.

Every endpoint that receives an id loads the row through `get_owned`. If the row
does not exist OR belongs to another administrator, the answer is the same 404:
the API never confirms that someone else's data exists.
"""

from typing import TypeVar

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import (
    Actuator,
    AppUser,
    Base,
    Company,
    EnergyBaseline,
    EnergyObjective,
    Equipment,
    Event,
    LocationNode,
    NodeRequirement,
    Sensor,
    SensorThreshold,
)

ModelT = TypeVar("ModelT", bound=Base)


def _node_or_equipment_node(node: LocationNode | None, equipment: Equipment | None) -> LocationNode:
    """For rows placed on a node OR an equipment: the node they belong to."""
    if node is not None:
        return node
    if equipment is not None:
        return equipment.node
    # Impossible while the CHECK "exactly one of the two keys" holds.
    raise ValueError("row attached to neither a node nor an equipment")


def company_id_of(row: Base) -> int:
    """Walk up from any configuration row to the id of its company."""
    match row:
        case Company():
            return row.id
        case LocationNode():
            return row.company_id
        case NodeRequirement():
            return row.node.company_id
        case Equipment():
            return row.node.company_id
        case Actuator():
            return row.equipment.node.company_id
        case Sensor() | EnergyObjective() | EnergyBaseline() | Event():
            return _node_or_equipment_node(row.node, row.equipment).company_id
        case SensorThreshold():
            return company_id_of(row.sensor)
    raise TypeError(f"no ownership rule for {type(row).__name__}")


def get_owned(db: Session, model: type[ModelT], row_id: int, user: AppUser) -> ModelT:
    """Load `model` row `row_id` if `user` administers its company, else answer 404.

    Args:
        db: the request's database session.
        model: the SQLAlchemy class, e.g. Equipment.
        row_id: the id from the URL.
        user: the logged-in user (from current_user).
    """
    row = db.get(model, row_id)
    if row is not None:
        company = db.get(Company, company_id_of(row))
        if company is not None and company.admin_id == user.id:
            return row
    raise HTTPException(status.HTTP_404_NOT_FOUND, f"{model.__name__} {row_id} introuvable.")
