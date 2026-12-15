"""Equipment (US-06) and their actuators (US-09)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth.deps import current_user
from app.db import get_db
from app.models import Actuator, AppUser, Equipment, LocationNode
from app.ownership import get_owned
from app.routers.common import apply_update, create_row, delete_row
from app.schemas import (
    ActuatorCreate,
    ActuatorRead,
    ActuatorUpdate,
    EquipmentCreate,
    EquipmentDetail,
    EquipmentRead,
    EquipmentUpdate,
)

router = APIRouter(tags=["équipements"])


@router.get("/nodes/{node_id}/equipment", response_model=list[EquipmentRead])
def list_equipment(node_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)) -> list[Equipment]:
    return get_owned(db, LocationNode, node_id, user).equipment


@router.post("/nodes/{node_id}/equipment", status_code=status.HTTP_201_CREATED, response_model=EquipmentRead)
def create_equipment(
    node_id: int, body: EquipmentCreate, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> Equipment:
    """Add a machine. `service` is free text: the code has no special case per machine type."""
    node = get_owned(db, LocationNode, node_id, user)
    machine = Equipment(**body.model_dump(), location_node_id=node.id)
    create_row(db, machine)
    return machine


@router.get("/equipment/{equipment_id}", response_model=EquipmentDetail)
def read_equipment(equipment_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)) -> Equipment:
    """One machine with its sensors (and their thresholds) and its actuators."""
    return get_owned(db, Equipment, equipment_id, user)


@router.patch("/equipment/{equipment_id}", response_model=EquipmentRead)
def update_equipment(
    equipment_id: int, body: EquipmentUpdate, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> Equipment:
    machine = get_owned(db, Equipment, equipment_id, user)
    apply_update(db, machine, body)
    return machine


@router.delete("/equipment/{equipment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_equipment(equipment_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)) -> None:
    delete_row(db, get_owned(db, Equipment, equipment_id, user))


# --- Actuators (US-09) -------------------------------------------------------


@router.get("/equipment/{equipment_id}/actuators", response_model=list[ActuatorRead])
def list_actuators(equipment_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)) -> list[Actuator]:
    return get_owned(db, Equipment, equipment_id, user).actuators


@router.post("/equipment/{equipment_id}/actuators", status_code=status.HTTP_201_CREATED, response_model=ActuatorRead)
def create_actuator(
    equipment_id: int, body: ActuatorCreate, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> Actuator:
    machine = get_owned(db, Equipment, equipment_id, user)
    actuator = Actuator(**body.model_dump(), equipment_id=machine.id)
    create_row(db, actuator)
    return actuator


@router.patch("/actuators/{actuator_id}", response_model=ActuatorRead)
def update_actuator(
    actuator_id: int, body: ActuatorUpdate, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> Actuator:
    actuator = get_owned(db, Actuator, actuator_id, user)
    apply_update(db, actuator, body)
    return actuator


@router.delete("/actuators/{actuator_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_actuator(actuator_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)) -> None:
    delete_row(db, get_owned(db, Actuator, actuator_id, user))
