"""Read-only endpoints for the simulator, the agents and the monitoring screens.

  * /nodes/{id}/config     -> the full configuration of a zone or station;
  * /sensors/{id}/history  -> measurements (US-26);
  * /nodes/{id}/events     -> anomalies (US-34), and /events/{id} for one of them.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.auth.deps import ServiceAccount, config_reader, current_user
from app.db import get_db
from app.models import (
    AppUser,
    EnergyObjective,
    Equipment,
    Event,
    EventSensorValue,
    LocationNode,
    Sensor,
    SensorHistory,
    SystemBehavior,
)
from app.ownership import get_owned
from app.schemas import (
    AnomalyType,
    EnergyBaselineRead,
    EnergyObjectiveRead,
    EquipmentConfig,
    EquipmentDetail,
    EventDetail,
    EventRead,
    EventSensorValueRead,
    NodeConfig,
    NodeRead,
    RequirementRead,
    SensorHistoryRead,
    SensorWithThresholds,
    SystemBehaviorRead,
)

router = APIRouter(tags=["mesures et événements"])


# --- Configuration bundle ----------------------------------------------------


def _valid_now(objectives: list[EnergyObjective], now: datetime) -> list[EnergyObjectiveRead]:
    """Targets in force at `now`: started, and not closed yet (valid_until NULL = open)."""
    return [
        EnergyObjectiveRead.model_validate(objective)
        for objective in objectives
        if objective.valid_from <= now and (objective.valid_until is None or objective.valid_until > now)
    ]


def _equipment_config(machine: Equipment, now: datetime) -> EquipmentConfig:
    return EquipmentConfig(
        **EquipmentDetail.model_validate(machine).model_dump(),
        energy_objectives=_valid_now(machine.energy_objectives, now),
        energy_baselines=[EnergyBaselineRead.model_validate(b) for b in machine.energy_baselines],
    )


def _node_config(node: LocationNode, now: datetime) -> NodeConfig:
    """Build the bundle for one node; a zone includes its stations (Database.md)."""
    return NodeConfig(
        **NodeRead.model_validate(node).model_dump(),
        requirements=[RequirementRead.model_validate(r) for r in node.requirements],
        sensors=[SensorWithThresholds.model_validate(s) for s in node.sensors],
        equipment=[_equipment_config(machine, now) for machine in node.equipment],
        energy_objectives=_valid_now(node.energy_objectives, now),
        energy_baselines=[EnergyBaselineRead.model_validate(b) for b in node.energy_baselines],
        stations=[_node_config(station, now) for station in node.children],
    )


@router.get("/nodes/{node_id}/config", response_model=NodeConfig)
def node_config(
    node_id: int, db: Session = Depends(get_db), reader: AppUser | ServiceAccount = Depends(config_reader)
) -> NodeConfig:
    """Mission, requirements, machines, sensors with thresholds, actuators, targets in
    force and baselines: what the Java simulator loads at start and the agents receive.

    Callable by an admin (own nodes only) or by the simulator with its service key.
    """
    if isinstance(reader, ServiceAccount):
        node = db.get(LocationNode, node_id)
        if node is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"LocationNode {node_id} introuvable.")
    else:
        node = get_owned(db, LocationNode, node_id, reader)
    return _node_config(node, datetime.now(UTC))


# --- Measurements ------------------------------------------------------------


@router.get("/sensors/{sensor_id}/history", response_model=list[SensorHistoryRead])
def sensor_history(
    sensor_id: int,
    from_: Annotated[datetime | None, Query(alias="from", description="ISO 8601, ex. 2026-12-15T10:00:00+01:00")] = None,
    to: Annotated[datetime | None, Query(description="ISO 8601, fin exclue")] = None,
    limit: Annotated[int, Query(ge=1, le=5000)] = 500,
    db: Session = Depends(get_db),
    user: AppUser = Depends(current_user),
) -> list[SensorHistory]:
    """Measurements of a sensor in time order: the `limit` most recent ones in the window.

    The table grows by one row every 5 s per sensor, so a limit is always applied.
    """
    sensor = get_owned(db, Sensor, sensor_id, user)
    query = select(SensorHistory).where(SensorHistory.sensor_id == sensor.id)
    if from_ is not None:
        query = query.where(SensorHistory.measured_at >= from_)
    if to is not None:
        query = query.where(SensorHistory.measured_at < to)
    # Newest first to keep the latest rows, then reversed for charts (oldest -> newest).
    # The index (sensor_id, measured_at) serves this query directly.
    newest_first = list(db.scalars(query.order_by(SensorHistory.measured_at.desc()).limit(limit)))
    return newest_first[::-1]


# --- Events ------------------------------------------------------------------


@router.get("/nodes/{node_id}/events", response_model=list[EventRead])
def node_events(
    node_id: int,
    anomaly_type: AnomalyType | None = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    db: Session = Depends(get_db),
    user: AppUser = Depends(current_user),
) -> list[Event]:
    """Events of the node, of its stations, and of their machines; newest first."""
    node = get_owned(db, LocationNode, node_id, user)
    node_ids = [node.id, *(station.id for station in node.children)]
    machine_ids = select(Equipment.id).where(Equipment.location_node_id.in_(node_ids))

    query = select(Event).where(or_(Event.location_node_id.in_(node_ids), Event.equipment_id.in_(machine_ids)))
    if anomaly_type is not None:
        query = query.where(Event.anomaly_type == anomaly_type)
    return list(db.scalars(query.order_by(Event.detected_at.desc()).limit(limit)))


def _behavior_read(behavior: SystemBehavior) -> SystemBehaviorRead:
    return SystemBehaviorRead(
        id=behavior.id,
        actuator_id=behavior.actuator_id,
        command=behavior.command,
        command_value=behavior.command_value,
        status=behavior.status,
        mode=behavior.mode,
        reason=behavior.reason,
        estimated_saving_kwh=behavior.estimated_saving_kwh,
        requested_at=behavior.requested_at,
        executed_at=behavior.executed_at,
        target_equipment_ids=[machine.id for machine in behavior.targets],
    )


def _cause_read(link: EventSensorValue) -> EventSensorValueRead:
    """A cause of an event, read through the measurement it points to (change 41)."""
    measurement = link.measurement
    return EventSensorValueRead(
        sensor_history_id=measurement.id,
        sensor_id=measurement.sensor_id,
        value=measurement.value,
        payload=measurement.payload,
        measured_at=measurement.measured_at,
    )


@router.get("/events/{event_id}", response_model=EventDetail)
def read_event(event_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)) -> EventDetail:
    """One event with the sensor values kept as its cause and the commands it triggered."""
    get_owned(db, Event, event_id, user)  # ownership check first (404 otherwise)
    event = db.scalars(
        select(Event)
        .where(Event.id == event_id)
        .options(
            selectinload(Event.sensor_values).selectinload(EventSensorValue.measurement),
            selectinload(Event.behaviors).selectinload(SystemBehavior.targets),
        )
    ).one()
    return EventDetail(
        **EventRead.model_validate(event).model_dump(),
        sensor_values=[_cause_read(link) for link in event.sensor_values],
        behaviors=[_behavior_read(b) for b in event.behaviors],
    )
