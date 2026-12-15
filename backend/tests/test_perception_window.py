"""Tests of the signal window: 30 s, 6 slots of 5 s, gaps kept visible."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import LocationNode, Sensor, SensorHistory
from app.perception.window import SLOTS, build_window, summarize

END = datetime(2026, 12, 15, 10, 0, 30, tzinfo=UTC)  # window = (10:00:00, 10:00:30]


def _sensor(db: Session, external_id: str) -> Sensor:
    return db.scalars(select(Sensor).where(Sensor.external_id == external_id)).one()


def _station(db: Session) -> LocationNode:
    return db.scalars(select(LocationNode).where(LocationNode.name == "Station de pompage")).one()


def _record(db: Session, sensor: Sensor, seconds: float, value: str | None) -> None:
    """One measurement `seconds` after 10:00:00."""
    db.add(SensorHistory(sensor_id=sensor.id, value=None if value is None else Decimal(value),
                         payload={"value": value}, measured_at=END - timedelta(seconds=30 - seconds)))


def test_values_land_in_their_5_second_slot(db_session: Session) -> None:
    power = _sensor(db_session, "pompe-1-puissance")
    for second, value in [(5, "15.0"), (10, "15.2"), (15, "14.9"), (20, "15.1"), (25, "15.0"), (30, "15.3")]:
        _record(db_session, power, second, value)
    _record(db_session, power, 0, "99")    # exactly at the start: belongs to the PREVIOUS window
    _record(db_session, power, 31, "99")   # after the end: ignored
    db_session.flush()

    window = build_window(db_session, _station(db_session).id, END)

    assert window.values[power.id] == [15.0, 15.2, 14.9, 15.1, 15.0, 15.3]
    assert window.step_s == 5 and len(window.values[power.id]) == SLOTS


def test_latest_value_wins_in_a_slot(db_session: Session) -> None:
    power = _sensor(db_session, "pompe-1-puissance")
    _record(db_session, power, 1, "10")
    _record(db_session, power, 4, "12")  # same slot (0, 5], later: kept
    db_session.flush()

    assert build_window(db_session, _station(db_session).id, END).values[power.id][0] == 12.0


def test_gaps_stay_visible(db_session: Session) -> None:
    flow = _sensor(db_session, "pompe-2-debit")
    _record(db_session, flow, 5, "40")
    _record(db_session, flow, 20, None)  # an unreadable message is a gap too
    db_session.flush()

    window = build_window(db_session, _station(db_session).id, END)

    assert window.values[flow.id] == [40.0, None, None, None, None, None]
    # 7 sensors x 6 slots = 42 slots, only 1 filled.
    assert window.gaps() == 41


def test_station_window_includes_its_pumps_and_summarizes(db_session: Session) -> None:
    station = _station(db_session)
    for number in (1, 2):
        _record(db_session, _sensor(db_session, f"pompe-{number}-puissance"), 5, "15")
        _record(db_session, _sensor(db_session, f"pompe-{number}-debit"), 5, "40")
    _record(db_session, _sensor(db_session, "pompe-3-puissance"), 5, "0")
    _record(db_session, _sensor(db_session, "station-pression"), 5, "2.4")
    db_session.flush()

    window = build_window(db_session, station.id, END)

    assert len(window.sensors) == 7  # 2 per pump + the station's pressure
    assert {meta.unit for meta in window.sensors.values()} == {"kW", "m3/h", "bar"}
    line = summarize(window)
    assert line.startswith("Station de pompage : ")
    assert "puissance_electrique 30.00 kW" in line  # pumps add up
    assert "debit 80.00 m3/h" in line
    assert "pression 2.40 bar" in line
