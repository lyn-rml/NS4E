"""Which sensors exist, and on which topic each one is allowed to speak.

The topic of a measurement names a sensor id AND where it is (company, zone, station,
equipment). Perception stores a message only if both agree with the database:
a message for sensor 5 published under pump 1 instead of pump 3 is refused, so
forged or misrouted data never reaches sensor_history.
"""

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Equipment, LocationNode, Sensor
from app.perception.messages import TopicAddress

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], Session]

# An unknown sensor id triggers a reload (a sensor may have been added while running),
# but at most this often: a flood of forged ids must not hammer the database.
_MIN_RELOAD_INTERVAL_S = 10.0


@dataclass(frozen=True)
class SensorInfo:
    """A sensor and the topic address it must use."""

    sensor_id: int
    node_id: int  # the zone or station the sensor belongs to (directly or through its machine)
    behavior: str  # periodique, evenementiel, interrogation
    expected: TopicAddress


def _node_of(sensor: Sensor) -> LocationNode:
    """The zone or station a sensor belongs to: its own node, or its machine's node."""
    if sensor.node is not None:
        return sensor.node
    if sensor.equipment is not None:
        return sensor.equipment.node
    # Impossible while the CHECK "exactly one place" holds.
    raise ValueError(f"capteur {sensor.id} posé nulle part")


def _info_of(sensor: Sensor) -> SensorInfo:
    """Compute the topic address a sensor must publish on (same rule as the simulator's Topics)."""
    node = _node_of(sensor)
    expected = TopicAddress(
        company_id=node.company_id,
        # A zone has no parent: it is its own zone. A station's zone is its parent.
        zone_id=node.id if node.parent_id is None else node.parent_id,
        station_id=node.id if node.node_type == "station" else None,
        equipment_id=sensor.equipment_id,
        sensor_id=sensor.id,
    )
    return SensorInfo(sensor.id, node.id, sensor.behavior, expected)


class SensorDirectory:
    """In-memory map sensor id -> SensorInfo, loaded from the database.

    Thread-safe: it is read by paho's thread and reloaded from it too.
    """

    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory
        self._sensors: dict[int, SensorInfo] = {}
        self._lock = threading.Lock()
        self._last_reload = float("-inf")

    def reload(self) -> int:
        """(Re)load every sensor; returns how many are known."""
        with self._session_factory() as session:
            sensors = session.scalars(
                select(Sensor).options(
                    selectinload(Sensor.node),
                    selectinload(Sensor.equipment).selectinload(Equipment.node),
                )
            ).all()
            infos = {sensor.id: _info_of(sensor) for sensor in sensors}
        with self._lock:
            self._sensors = infos
            self._last_reload = time.monotonic()
        logger.info("Annuaire des capteurs chargé : %d capteurs", len(infos))
        return len(infos)

    def resolve(self, address: TopicAddress) -> SensorInfo | None:
        """The sensor a topic speaks for, or None if the topic must be refused."""
        info = self._get(address.sensor_id)
        if info is None and time.monotonic() - self._last_reload >= _MIN_RELOAD_INTERVAL_S:
            self.reload()
            info = self._get(address.sensor_id)
        if info is None:
            logger.warning("Capteur %s inconnu : message ignoré", address.sensor_id)
            return None
        if info.expected != address:
            logger.warning("Capteur %s publié sur un mauvais topic (%s attendu) : message ignoré",
                           address.sensor_id, info.expected)
            return None
        return info

    def node_ids(self) -> set[int]:
        """The nodes that have at least one sensor: the ones that get a signal window."""
        with self._lock:
            return {info.node_id for info in self._sensors.values()}

    def _get(self, sensor_id: int) -> SensorInfo | None:
        with self._lock:
            return self._sensors.get(sensor_id)
