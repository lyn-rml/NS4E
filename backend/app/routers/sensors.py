"""Sensors (US-07) and their alert thresholds (US-08).

A sensor is placed on a zone/station OR on a machine: the URL says which
(/nodes/{id}/sensors or /equipment/{id}/sensors), so the body never carries both keys.
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth.deps import current_user
from app.db import get_db
from app.models import AppUser, Equipment, LocationNode, Sensor, SensorThreshold
from app.ownership import get_owned
from app.routers.common import apply_update, create_row, delete_row
from app.schemas import (
    SensorCreate,
    SensorRead,
    SensorUpdate,
    SensorWithThresholds,
    ThresholdCreate,
    ThresholdRead,
    ThresholdUpdate,
)

router = APIRouter(tags=["capteurs"])


@router.get("/nodes/{node_id}/sensors", response_model=list[SensorWithThresholds])
def list_node_sensors(node_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)) -> list[Sensor]:
    """Sensors placed directly on the zone or station (not those on its machines)."""
    return get_owned(db, LocationNode, node_id, user).sensors


@router.post("/nodes/{node_id}/sensors", status_code=status.HTTP_201_CREATED, response_model=SensorRead)
def create_node_sensor(
    node_id: int, body: SensorCreate, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> Sensor:
    node = get_owned(db, LocationNode, node_id, user)
    sensor = Sensor(**body.model_dump(), location_node_id=node.id)
    create_row(db, sensor)
    return sensor


@router.get("/equipment/{equipment_id}/sensors", response_model=list[SensorWithThresholds])
def list_equipment_sensors(
    equipment_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> list[Sensor]:
    return get_owned(db, Equipment, equipment_id, user).sensors


@router.post("/equipment/{equipment_id}/sensors", status_code=status.HTTP_201_CREATED, response_model=SensorRead)
def create_equipment_sensor(
    equipment_id: int, body: SensorCreate, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> Sensor:
    machine = get_owned(db, Equipment, equipment_id, user)
    sensor = Sensor(**body.model_dump(), equipment_id=machine.id)
    create_row(db, sensor)
    return sensor


@router.get("/sensors/{sensor_id}", response_model=SensorWithThresholds)
def read_sensor(sensor_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)) -> Sensor:
    return get_owned(db, Sensor, sensor_id, user)


@router.patch("/sensors/{sensor_id}", response_model=SensorRead)
def update_sensor(
    sensor_id: int, body: SensorUpdate, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> Sensor:
    sensor = get_owned(db, Sensor, sensor_id, user)
    apply_update(db, sensor, body)
    return sensor


@router.delete("/sensors/{sensor_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_sensor(sensor_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)) -> None:
    """Delete the sensor, its thresholds and its measurement history."""
    delete_row(db, get_owned(db, Sensor, sensor_id, user))


# --- Thresholds (US-08) ------------------------------------------------------


@router.get("/sensors/{sensor_id}/thresholds", response_model=list[ThresholdRead])
def list_thresholds(
    sensor_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> list[SensorThreshold]:
    return get_owned(db, Sensor, sensor_id, user).thresholds


@router.post("/sensors/{sensor_id}/thresholds", status_code=status.HTTP_201_CREATED, response_model=ThresholdRead)
def create_threshold(
    sensor_id: int, body: ThresholdCreate, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> SensorThreshold:
    sensor = get_owned(db, Sensor, sensor_id, user)
    threshold = SensorThreshold(**body.model_dump(), sensor_id=sensor.id)
    create_row(db, threshold)
    return threshold


@router.patch("/thresholds/{threshold_id}", response_model=ThresholdRead)
def update_threshold(
    threshold_id: int, body: ThresholdUpdate, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> SensorThreshold:
    threshold = get_owned(db, SensorThreshold, threshold_id, user)
    apply_update(db, threshold, body)
    return threshold


@router.delete("/thresholds/{threshold_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_threshold(threshold_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)) -> None:
    delete_row(db, get_owned(db, SensorThreshold, threshold_id, user))
