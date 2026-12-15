"""Tests of app/models.py against the real ns4e database.

1. The models match the tables created by 01_schema.sql (names and columns).
2. The demo station (02_seed_demo1.sql) can be read through the relationships.
"""

from decimal import Decimal

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.db import engine
from app.models import Base, Company, LocationNode


def test_models_match_database_schema() -> None:
    """Every model table exists in PostgreSQL with exactly the same columns.

    The SQL files are the source of the schema; this test catches a model that
    drifts from them (a renamed or forgotten column) before an endpoint fails.
    """
    inspector = inspect(engine)
    database_tables = set(inspector.get_table_names())

    for table in Base.metadata.sorted_tables:
        assert table.name in database_tables, f"table {table.name} missing in PostgreSQL"
        database_columns = {column["name"] for column in inspector.get_columns(table.name)}
        model_columns = {column.name for column in table.columns}
        assert model_columns == database_columns, f"columns differ for {table.name}"

    # 15 business tables + measured_quantity (change 11) + login_code.
    assert len(Base.metadata.tables) == 17


@pytest.fixture
def demo_station(db_session: Session) -> LocationNode:
    """The pumping station of Démo 1, found by name (never by id)."""
    station = db_session.scalar(
        select(LocationNode).where(LocationNode.name == "Station de pompage")
    )
    assert station is not None, "load database/init/02_seed_demo1.sql first"
    return station


def test_demo_hierarchy(db_session: Session, demo_station: LocationNode) -> None:
    """Company -> zone -> station, with the admin account."""
    company = db_session.scalar(select(Company).where(Company.name == "NS4E Demo Industries"))

    assert company is not None
    assert company.admin.email == "admin@ns4e.local"
    assert demo_station.node_type == "station"
    assert demo_station.parent is not None
    assert demo_station.parent.name == "Zone industrielle Nord"
    assert demo_station.parent.node_type == "zone"
    assert demo_station.company_id == company.id


def test_demo_pumps_sensors_actuators(demo_station: LocationNode) -> None:
    """3 pumps of 15 kW / 40 m³/h, each with 2 sensors and an ON/OFF actuator."""
    pumps = sorted(demo_station.equipment, key=lambda pump: pump.name)

    assert [pump.name for pump in pumps] == ["Pompe 1", "Pompe 2", "Pompe 3"]
    for pump in pumps:
        assert pump.service == "pompe"
        # Keys are quantity codes (change 22); jsonb -> Python dict.
        assert pump.operating_parameters["puissance_electrique"] == 15
        assert pump.operating_parameters["debit"] == 40
        assert sorted(s.measured_quantity for s in pump.sensors) == ["debit", "puissance_electrique"]
        assert all(s.sampling_interval_s == 5 and not s.degraded for s in pump.sensors)
        assert len(pump.actuators) == 1
        commands = pump.actuators[0].configuration["commands"]
        assert [c["command"] for c in commands] == ["ON", "OFF"]

    # 6 sensors on the pumps + 1 pressure sensor on the station = 7.
    pressure = demo_station.sensors[0]
    assert (pressure.measured_quantity, pressure.external_id, pressure.unit) == ("pression", "station-pression", "bar")
    assert pressure.thresholds[0].severity == "critical"


def test_demo_mission_and_energy_target(demo_station: LocationNode) -> None:
    """Requirements debit >= 80 (sum) and pression >= 2 (min); target <= 30 kW per day; no baseline yet."""
    requirements = {(r.metric, r.operator, r.target_value, r.unit, r.aggregation) for r in demo_station.requirements}

    assert requirements == {
        ("debit", ">=", Decimal("80"), "m3/h", "sum"),
        ("pression", ">=", Decimal("2"), "bar", "min"),
    }
    assert len(demo_station.energy_objectives) == 1
    target = demo_station.energy_objectives[0]
    assert (target.indicator, target.target_value, target.unit, target.period) == (
        "puissance_moyenne", Decimal("30"), "kW", "jour",
    )
    assert target.valid_until is None
    # The EnB is computed from measurements in Démo step 7, not seeded.
    assert demo_station.energy_baselines == []
