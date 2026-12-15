"""Zones and stations (US-02, US-03), their mission (US-04) and requirements (US-05)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import current_user
from app.db import get_db
from app.models import AppUser, Company, LocationNode, NodeRequirement
from app.ownership import get_owned
from app.routers.common import apply_update, create_row, delete_row
from app.schemas import (
    NodeCreate,
    NodeRead,
    NodeType,
    NodeUpdate,
    RequirementCreate,
    RequirementRead,
    RequirementUpdate,
)

router = APIRouter(tags=["zones et stations"])


def _check_parent(db: Session, parent_id: int, company_id: int, user: AppUser) -> None:
    """A station's parent must be one of the user's zones, in the same company.

    404 if the parent is not ours (never confirm that someone else's node exists),
    422 with a clear message if it is ours but not a valid parent.
    """
    parent = get_owned(db, LocationNode, parent_id, user)
    if parent.node_type != "zone":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Le parent d'une station doit être une zone.")
    if parent.company_id != company_id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "La zone parente doit être dans la même entreprise.")


@router.get("/companies/{company_id}/nodes", response_model=list[NodeRead])
def list_nodes(
    company_id: int,
    node_type: Annotated[NodeType | None, Query(description="zone ou station")] = None,
    db: Session = Depends(get_db),
    user: AppUser = Depends(current_user),
) -> list[LocationNode]:
    company = get_owned(db, Company, company_id, user)
    query = select(LocationNode).where(LocationNode.company_id == company.id).order_by(LocationNode.id)
    if node_type is not None:
        query = query.where(LocationNode.node_type == node_type)
    return list(db.scalars(query))


@router.post("/companies/{company_id}/nodes", status_code=status.HTTP_201_CREATED, response_model=NodeRead)
def create_node(
    company_id: int, body: NodeCreate, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> LocationNode:
    """Create a zone, or a station when parent_id names a zone.

    The zone/station rules are enforced by PostgreSQL (CHECK + composite foreign key,
    change 8). The parent is also checked here first, only to answer in plain French
    instead of the database's technical message.
    """
    company = get_owned(db, Company, company_id, user)
    if body.parent_id is not None:
        _check_parent(db, body.parent_id, company.id, user)
    node = LocationNode(**body.model_dump(), company_id=company.id)
    create_row(db, node)
    return node


@router.get("/nodes/{node_id}", response_model=NodeRead)
def read_node(node_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)) -> LocationNode:
    return get_owned(db, LocationNode, node_id, user)


@router.patch("/nodes/{node_id}", response_model=NodeRead)
def update_node(
    node_id: int, body: NodeUpdate, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> LocationNode:
    """Rename, set or remove the mission (US-04), or move a station to another zone."""
    node = get_owned(db, LocationNode, node_id, user)
    if body.parent_id is not None:
        _check_parent(db, body.parent_id, node.company_id, user)
    apply_update(db, node, body)
    return node


@router.delete("/nodes/{node_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_node(node_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)) -> None:
    """Delete a zone (with its stations) or a station, and everything placed on it."""
    delete_row(db, get_owned(db, LocationNode, node_id, user))


# --- Requirements (US-05) ----------------------------------------------------


@router.get("/nodes/{node_id}/requirements", response_model=list[RequirementRead])
def list_requirements(
    node_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> list[NodeRequirement]:
    return get_owned(db, LocationNode, node_id, user).requirements


@router.post("/nodes/{node_id}/requirements", status_code=status.HTTP_201_CREATED, response_model=RequirementRead)
def create_requirement(
    node_id: int, body: RequirementCreate, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> NodeRequirement:
    node = get_owned(db, LocationNode, node_id, user)
    requirement = NodeRequirement(**body.model_dump(), location_node_id=node.id)
    create_row(db, requirement)
    return requirement


@router.patch("/requirements/{requirement_id}", response_model=RequirementRead)
def update_requirement(
    requirement_id: int, body: RequirementUpdate, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> NodeRequirement:
    requirement = get_owned(db, NodeRequirement, requirement_id, user)
    apply_update(db, requirement, body)
    return requirement


@router.delete("/requirements/{requirement_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_requirement(
    requirement_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> None:
    delete_row(db, get_owned(db, NodeRequirement, requirement_id, user))
