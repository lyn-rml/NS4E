"""Tests of the read endpoints: config bundle, sensor history, events."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Actuator, Equipment, Event, EventSensorValue, Sensor, SensorHistory, SystemBehavior

API = "/api/v1"


def _station_id(client: TestClient, headers: dict[str, str]) -> int:
    company = client.get(f"{API}/companies", headers=headers).json()[0]
    nodes = client.get(f"{API}/companies/{company['id']}/nodes", params={"node_type": "station"}, headers=headers)
    return nodes.json()[0]["id"]


def _pump(db: Session, name: str = "Pompe 3") -> Equipment:
    return db.scalars(select(Equipment).where(Equipment.name == name)).one()


def test_station_config_bundle(client: TestClient, demo_headers: dict[str, str]) -> None:
    """What the simulator loads: the full Démo 1 station."""
    config = client.get(f"{API}/nodes/{_station_id(client, demo_headers)}/config", headers=demo_headers).json()

    assert config["mission"] == "pompage d'eau"
    assert {(r["metric"], r["operator"], r["target_value"], r["unit"], r["aggregation"])
            for r in config["requirements"]} == {
        ("debit", ">=", "80", "m3/h", "sum"), ("pression", ">=", "2", "bar", "min"),
    }
    assert len(config["equipment"]) == 3
    all_sensors = config["sensors"] + [s for m in config["equipment"] for s in m["sensors"]]
    assert len(all_sensors) == 7
    # What the simulator needs per sensor: its unit and its interval.
    assert all(s["sampling_interval_s"] == 5 and s["unit"] for s in all_sensors)
    assert sum(len(m["actuators"]) for m in config["equipment"]) == 3
    assert [(o["indicator"], o["target_value"], o["unit"], o["period"]) for o in config["energy_objectives"]] == [
        ("puissance_moyenne", "30", "kW", "jour"),
    ]
    assert config["energy_baselines"] == []  # computed in Démo step 7


def test_simulator_service_key_reads_the_config(client: TestClient, demo_headers: dict[str, str]) -> None:
    """The simulator cannot log in by e-mail code: its service key opens /config, and only that."""
    station_id = _station_id(client, demo_headers)
    key = {"X-NS4E-Service-Key": get_settings().simulator_api_key}

    with_key = client.get(f"{API}/nodes/{station_id}/config", headers=key)
    assert with_key.status_code == 200
    assert with_key.json()["name"] == "Station de pompage"

    wrong_key = client.get(f"{API}/nodes/{station_id}/config", headers={"X-NS4E-Service-Key": "x" * 64})
    assert wrong_key.status_code == 401

    # Least privilege: the key opens nothing else.
    assert client.get(f"{API}/companies", headers=key).status_code == 401
    assert client.get(f"{API}/nodes/{station_id}", headers=key).status_code == 401
    assert client.get(f"{API}/nodes/999999999/config", headers=key).status_code == 404


def test_zone_config_includes_its_station(client: TestClient, demo_headers: dict[str, str]) -> None:
    station = client.get(f"{API}/nodes/{_station_id(client, demo_headers)}", headers=demo_headers).json()
    zone = client.get(f"{API}/nodes/{station['parent_id']}/config", headers=demo_headers).json()
    assert [s["name"] for s in zone["stations"]] == ["Station de pompage"]


def test_sensor_history_window_and_order(client: TestClient, demo_headers: dict[str, str], db_session: Session) -> None:
    pump = _pump(db_session)
    sensor = next(s for s in pump.sensors if s.measured_quantity == "puissance_electrique")
    start = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
    # 10 measurements, one every 5 s, as the simulator will send them.
    # value = the extracted number (change 37); payload = the raw message.
    db_session.add_all(
        SensorHistory(sensor_id=sensor.id, value=Decimal(15 + i), payload={"value": 15.0 + i, "unit": "kW"},
                      measured_at=start + timedelta(seconds=5 * i))
        for i in range(10)
    )
    db_session.flush()
    url = f"{API}/sensors/{sensor.id}/history"

    # Bounded to the test's own minute: real measurements may exist at other times.
    test_minute = {"from": start.isoformat(), "to": (start + timedelta(minutes=1)).isoformat()}
    latest_three = client.get(url, params={**test_minute, "limit": 3}, headers=demo_headers).json()
    assert [row["value"] for row in latest_three] == ["22", "23", "24"]  # newest, in time order
    assert latest_three[0]["payload"]["unit"] == "kW"

    window = client.get(
        url,
        params={"from": (start + timedelta(seconds=10)).isoformat(), "to": (start + timedelta(seconds=25)).isoformat()},
        headers=demo_headers,
    ).json()
    assert [row["value"] for row in window] == ["17", "18", "19"]  # "to" excluded

    assert client.get(url, params={"limit": 0}, headers=demo_headers).status_code == 422


def test_events_list_and_detail(client: TestClient, demo_headers: dict[str, str], db_session: Session) -> None:
    """An energy anomaly on Pompe 3 with its cause and the OFF command, as the agents will write it."""
    pump = _pump(db_session)
    power_sensor = next(s for s in pump.sensors if s.measured_quantity == "puissance_electrique")
    actuator = db_session.scalars(select(Actuator).where(Actuator.equipment_id == pump.id)).one()

    measurement = SensorHistory(sensor_id=power_sensor.id, value=Decimal("15.2"), payload={"value": 15.2},
                                measured_at=datetime(2026, 12, 15, 10, 4, tzinfo=UTC))
    event = Event(equipment_id=pump.id, event_type="anomalie", anomaly_type="energie",
                  estimated_impact_kwh=Decimal("15"), description="Pompe 3 en trop : 45 kW pour une cible de 30 kW.")
    db_session.add_all([measurement, event])
    db_session.flush()
    # The cause is a POINTER to the measurement, not a copy (change 41).
    db_session.add(EventSensorValue(event_id=event.id, sensor_history_id=measurement.id))
    behavior = SystemBehavior(event_id=event.id, actuator_id=actuator.id, command="OFF", mode="manuel",
                              reason="débit restant 80 m3/h >= 80", targets=[pump])
    db_session.add(behavior)
    db_session.add(Event(location_node_id=pump.location_node_id, event_type="anomalie", anomaly_type="mission"))
    db_session.flush()
    station_id = pump.location_node_id

    all_events = client.get(f"{API}/nodes/{station_id}/events", headers=demo_headers).json()
    assert {e["anomaly_type"] for e in all_events} == {"energie", "mission"}
    energy_only = client.get(
        f"{API}/nodes/{station_id}/events", params={"anomaly_type": "energie"}, headers=demo_headers
    ).json()
    assert [e["id"] for e in energy_only] == [event.id]

    detail = client.get(f"{API}/events/{event.id}", headers=demo_headers).json()
    assert detail["description"].startswith("Pompe 3 en trop")
    cause = detail["sensor_values"][0]
    assert (cause["sensor_history_id"], cause["sensor_id"], cause["value"]) == (measurement.id, power_sensor.id, "15.2")
    action = detail["behaviors"][0]
    assert (action["command"], action["status"], action["mode"]) == ("OFF", "proposee", "manuel")
    assert action["target_equipment_ids"] == [pump.id]
    assert action["executed_at"] is None


def test_readings_respect_ownership(
    client: TestClient, demo_headers: dict[str, str], other_headers: dict[str, str], db_session: Session
) -> None:
    sensor = db_session.scalars(select(Sensor)).first()
    assert sensor is not None
    assert client.get(f"{API}/sensors/{sensor.id}/history", headers=other_headers).status_code == 404
    assert client.get(f"{API}/nodes/{_station_id(client, demo_headers)}/events", headers=other_headers).status_code == 404
