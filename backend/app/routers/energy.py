"""Energy targets (US-14) and baselines (US-13, read only), following ISO 50001.

A target is set on a zone/station OR on one machine: the URL says which.
The baseline (EnB) is never typed by hand: it is computed from measurements
(POST .../energy-baselines/compute, Démo step 7), so here it is only read.
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth.deps import current_user
from app.db import get_db
from app.models import AppUser, EnergyBaseline, EnergyObjective, Equipment, LocationNode
from app.ownership import get_owned
from app.routers.common import apply_update, create_row, delete_row
from app.schemas import (
    EnergyBaselineRead,
    EnergyObjectiveCreate,
    EnergyObjectiveRead,
    EnergyObjectiveUpdate,
)

router = APIRouter(tags=["énergie"])


@router.get("/nodes/{node_id}/energy-objectives", response_model=list[EnergyObjectiveRead])
def list_node_objectives(
    node_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> list[EnergyObjective]:
    return get_owned(db, LocationNode, node_id, user).energy_objectives


@router.post("/nodes/{node_id}/energy-objectives", status_code=status.HTTP_201_CREATED, response_model=EnergyObjectiveRead)
def create_node_objective(
    node_id: int, body: EnergyObjectiveCreate, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> EnergyObjective:
    node = get_owned(db, LocationNode, node_id, user)
    objective = EnergyObjective(**body.model_dump(), location_node_id=node.id)
    create_row(db, objective)
    return objective


@router.get("/equipment/{equipment_id}/energy-objectives", response_model=list[EnergyObjectiveRead])
def list_equipment_objectives(
    equipment_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> list[EnergyObjective]:
    return get_owned(db, Equipment, equipment_id, user).energy_objectives


@router.post(
    "/equipment/{equipment_id}/energy-objectives", status_code=status.HTTP_201_CREATED, response_model=EnergyObjectiveRead
)
def create_equipment_objective(
    equipment_id: int, body: EnergyObjectiveCreate, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> EnergyObjective:
    """Target on one machine: it becomes the "significant energy use" watched by the agents."""
    machine = get_owned(db, Equipment, equipment_id, user)
    objective = EnergyObjective(**body.model_dump(), equipment_id=machine.id)
    create_row(db, objective)
    return objective


@router.patch("/energy-objectives/{objective_id}", response_model=EnergyObjectiveRead)
def update_objective(
    objective_id: int, body: EnergyObjectiveUpdate, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> EnergyObjective:
    """Change the value or the dates; set valid_until to close the target.

    indicator and unit cannot change: a different indicator is a different target.
    """
    objective = get_owned(db, EnergyObjective, objective_id, user)
    apply_update(db, objective, body)
    return objective


@router.delete("/energy-objectives/{objective_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_objective(objective_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)) -> None:
    delete_row(db, get_owned(db, EnergyObjective, objective_id, user))


@router.get("/nodes/{node_id}/energy-baselines", response_model=list[EnergyBaselineRead])
def list_node_baselines(
    node_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> list[EnergyBaseline]:
    """Baselines of the node, newest period first (a new one is added when conditions change)."""
    node = get_owned(db, LocationNode, node_id, user)
    return sorted(node.energy_baselines, key=lambda baseline: baseline.period_start, reverse=True)
