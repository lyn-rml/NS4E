"""The signal window: the last 30 s of a node's sensors, on a fixed 5 s grid.

This is the `window` of the agents' shared state (docs/Demo_1, "État partagé du graphe"):

    {sensor_id: [v1, v2, v3, v4, v5, v6]}     one value per 5 s slot, oldest first

Why a fixed grid: sensors do not all publish at the same instant, and messages can be
lost. On a grid, every sensor has exactly 6 slots, so the agents can compare them slot
by slot. A slot with no measurement stays None: a GAP is information (a sensor that
stopped talking, US-31), so it is never filled in by guessing.
"""

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Equipment, LocationNode, Sensor, SensorHistory

logger = logging.getLogger(__name__)

WINDOW = timedelta(seconds=30)
STEP = timedelta(seconds=5)
SLOTS = WINDOW // STEP  # 6

# For the log summary only: quantities whose values add up across sensors (3 pumps of
# 40 m3/h make 80 m3/h). Others (pressure, temperature) are averaged. The official way to
# combine sensors is each requirement's `aggregation`, used by the agents in step 8.
_SUMMED = frozenset({"puissance_electrique", "debit", "occupation"})


@dataclass(frozen=True)
class WindowSensor:
    """What the agents need to read one sensor's series."""

    quantity: str
    unit: str
    equipment_id: int | None


@dataclass(frozen=True)
class SignalWindow:
    """30 s of one node's signal. `values[sensor_id][i]` covers (start + i*5 s, start + (i+1)*5 s]."""

    node_id: int
    node_name: str
    start: datetime
    end: datetime
    step_s: int
    sensors: dict[int, WindowSensor]
    values: dict[int, list[float | None]] = field(default_factory=dict)

    def gaps(self) -> int:
        """Number of empty slots, all sensors together."""
        return sum(series.count(None) for series in self.values.values())


def _sensors_of(node: LocationNode) -> list[Sensor]:
    """The node's own sensors and those of its machines (its stations get their own window)."""
    return [*node.sensors, *(sensor for machine in node.equipment for sensor in machine.sensors)]


def build_window(session: Session, node_id: int, end: datetime) -> SignalWindow:
    """Build the window (end - 30 s, end] of a node from sensor_history.

    Each measurement goes in the slot that contains its time; when a slot gets several,
    the latest one wins. The query is served by the index (sensor_id, measured_at).
    """
    node = session.scalars(
        select(LocationNode).where(LocationNode.id == node_id).options(
            selectinload(LocationNode.sensors),
            selectinload(LocationNode.equipment).selectinload(Equipment.sensors),
        )
    ).one()
    sensors = _sensors_of(node)
    start = end - WINDOW
    values: dict[int, list[float | None]] = {sensor.id: [None] * SLOTS for sensor in sensors}

    rows = session.execute(
        select(SensorHistory.sensor_id, SensorHistory.value, SensorHistory.measured_at)
        .where(
            SensorHistory.sensor_id.in_(values.keys()),
            SensorHistory.measured_at > start,
            SensorHistory.measured_at <= end,
        )
        .order_by(SensorHistory.measured_at)  # oldest first: later rows overwrite earlier ones
    )
    for sensor_id, value, measured_at in rows:
        # (offset - 1 µs) // 5 s maps (0, 5] -> 0, ..., (25, 30] -> 5: the window's end is included.
        slot = (measured_at - start - timedelta(microseconds=1)) // STEP
        values[sensor_id][slot] = None if value is None else float(value)

    return SignalWindow(
        node_id=node.id,
        node_name=node.name,
        start=start,
        end=end,
        step_s=int(STEP.total_seconds()),
        sensors={s.id: WindowSensor(s.measured_quantity, s.unit, s.equipment_id) for s in sensors},
        values=values,
    )


class WindowConsumer(Protocol):
    """Who receives each window. Step 6: a log line. Step 8: the LangGraph agents."""

    def consume(self, window: SignalWindow) -> None: ...


def summarize(window: SignalWindow) -> str:
    """One readable line: each quantity over the window, and the number of gaps.

    e.g. "Station de pompage : puissance_electrique 30.1 kW, debit 80.2 m3/h, pression 2.41 bar, 0 trou"
    """
    means_by_quantity: dict[tuple[str, str], list[float]] = defaultdict(list)
    for sensor_id, series in window.values.items():
        known = [value for value in series if value is not None]
        if known:
            meta = window.sensors[sensor_id]
            means_by_quantity[(meta.quantity, meta.unit)].append(sum(known) / len(known))

    parts = []
    for (quantity, unit), means in sorted(means_by_quantity.items()):
        total = sum(means) if quantity in _SUMMED else sum(means) / len(means)
        parts.append(f"{quantity} {total:.2f} {unit}")
    gaps = window.gaps()
    return f"{window.node_name} : {', '.join(parts) or 'aucune mesure'}, {gaps} trou{'s' if gaps > 1 else ''}"


class LogWindowConsumer:
    """Step 6 consumer: logs one line per window."""

    def consume(self, window: SignalWindow) -> None:
        # astimezone() without argument: the machine's local time, like the log's own clock
        # (the window itself stays in UTC; only the display is converted).
        logger.info("Fenêtre %s → %s | %s", window.start.astimezone().strftime("%H:%M:%S"),
                    window.end.astimezone().strftime("%H:%M:%S"), summarize(window))
