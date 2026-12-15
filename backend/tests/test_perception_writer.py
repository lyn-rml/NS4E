"""Tests of the sensor directory and the batch writer, on the real database (rolled back)."""

from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.models import Sensor, SensorHistory
from app.perception.directory import SensorDirectory
from app.perception.messages import ParsedMeasurement, parse_topic
from app.perception.writer import HistoryWriter

T0 = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)


@pytest.fixture
def session_factory(db_session: Session) -> Callable[[], Session]:
    """New sessions on the test's connection: their commits stay inside the rolled-back transaction."""
    return lambda: Session(bind=db_session.connection(), join_transaction_mode="create_savepoint",
                           expire_on_commit=False)


def _sensor(db: Session, external_id: str) -> Sensor:
    return db.scalars(select(Sensor).where(Sensor.external_id == external_id)).one()


def _history_count(db: Session, sensor_id: int) -> int:
    """Rows of this sensor at T0 only: real measurements may already be in the table."""
    return db.scalar(select(func.count()).select_from(SensorHistory)
                     .where(SensorHistory.sensor_id == sensor_id, SensorHistory.measured_at == T0))


# --- Directory --------------------------------------------------------------------


def test_directory_accepts_the_right_topic_only(db_session: Session, session_factory: Callable[[], Session]) -> None:
    pump3_power = _sensor(db_session, "pompe-3-puissance")
    pressure = _sensor(db_session, "station-pression")
    directory = SensorDirectory(session_factory)
    assert directory.reload() == 7

    station = pump3_power.equipment.node
    prefix = f"ns4e/{station.company_id}/{station.parent_id}/{station.id}"
    good = directory.resolve(parse_topic(f"{prefix}/{pump3_power.equipment_id}/{pump3_power.id}/data"))
    assert good is not None and good.node_id == station.id

    # The station's pressure sensor has no machine: "_" on the equipment level.
    assert directory.resolve(parse_topic(f"{prefix}/_/{pressure.id}/data")) is not None

    # Same sensor id, published under another machine: refused.
    assert directory.resolve(parse_topic(f"{prefix}/999/{pump3_power.id}/data")) is None
    # A sensor that does not exist: refused.
    assert directory.resolve(parse_topic(f"{prefix}/_/999999/data")) is None
    assert directory.node_ids() == {station.id}


# --- Writer -----------------------------------------------------------------------


def test_writer_stores_a_batch(db_session: Session, session_factory: Callable[[], Session]) -> None:
    sensor = _sensor(db_session, "pompe-1-puissance")
    writer = HistoryWriter(session_factory, batch_size=100)
    for i in range(3):
        assert writer.submit(ParsedMeasurement(sensor.id, Decimal("15.1") + i, {"value": 15.1 + i}, T0))
    writer.submit(ParsedMeasurement(sensor.id, None, {"raw": "???"}, T0))  # unreadable: kept, value NULL

    assert writer.flush_once() == 4
    rows = db_session.scalars(select(SensorHistory)
                              .where(SensorHistory.sensor_id == sensor.id, SensorHistory.measured_at == T0)
                              .order_by(SensorHistory.id)).all()
    assert [row.value for row in rows] == [Decimal("15.1"), Decimal("16.1"), Decimal("17.1"), None]
    assert rows[3].payload == {"raw": "???"}
    assert writer.stats().stored == 4


def test_writer_keeps_the_batch_when_the_database_fails(
    db_session: Session, session_factory: Callable[[], Session]
) -> None:
    sensor = _sensor(db_session, "pompe-2-debit")
    calls = {"n": 0}

    def flaky_factory() -> Session:
        calls["n"] += 1
        if calls["n"] == 1:
            raise OperationalError("connect", {}, Exception("database down"))
        return session_factory()

    writer = HistoryWriter(flaky_factory)
    writer.submit(ParsedMeasurement(sensor.id, Decimal("40"), {"value": 40}, T0))

    assert writer.flush_once() == 0  # database "down": nothing written...
    assert _history_count(db_session, sensor.id) == 0
    assert writer.flush_once() == 1  # ...and nothing lost: written on the next try
    assert _history_count(db_session, sensor.id) == 1
    assert writer.stats().failed_attempts == 1


def test_full_queue_drops_and_counts(session_factory: Callable[[], Session]) -> None:
    writer = HistoryWriter(session_factory, max_queue=2)
    measurement = ParsedMeasurement(1, Decimal("1"), {"value": 1}, T0)

    assert writer.submit(measurement) and writer.submit(measurement)
    assert writer.submit(measurement) is False
    assert writer.stats().dropped_queue_full == 1
