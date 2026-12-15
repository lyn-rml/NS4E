"""Tests of the configuration endpoints (US-01 to US-09, US-14) on database v2:
CRUD, rules from the schema, refused deletes, ownership."""

from fastapi.testclient import TestClient

API = "/api/v1"

ON_OFF = {"commands": [{"command": "ON", "form": "button"}, {"command": "OFF", "form": "button"}]}


def _demo_ids(client: TestClient, headers: dict[str, str]) -> dict[str, int]:
    """Ids of the demo company, zone, station and Pompe 1, read from the tree."""
    company = client.get(f"{API}/companies", headers=headers).json()[0]
    tree = client.get(f"{API}/companies/{company['id']}/tree", headers=headers).json()
    zone = tree["zones"][0]
    station = zone["stations"][0]
    pump = next(machine for machine in station["equipment"] if machine["name"] == "Pompe 1")
    return {"company": company["id"], "zone": zone["id"], "station": station["id"], "pump": pump["id"]}


# --- Companies and tree --------------------------------------------------------


def test_demo_tree_has_the_pumping_station(client: TestClient, demo_headers: dict[str, str]) -> None:
    company = client.get(f"{API}/companies", headers=demo_headers).json()
    assert [c["name"] for c in company] == ["NS4E Demo Industries"]

    tree = client.get(f"{API}/companies/{company[0]['id']}/tree", headers=demo_headers).json()
    zone = tree["zones"][0]
    station = zone["stations"][0]
    assert (zone["name"], station["name"]) == ("Zone industrielle Nord", "Station de pompage")
    assert len(station["equipment"]) == 3
    assert all(len(pump["sensors"]) == 2 and len(pump["actuators"]) == 1 for pump in station["equipment"])
    pressure = station["sensors"][0]
    assert (pressure["name"], pressure["external_id"], pressure["unit"]) == ("Pression station", "station-pression", "bar")
    assert pressure["thresholds"][0]["severity"] == "critical"


def test_company_crud(client: TestClient, demo_headers: dict[str, str]) -> None:
    created = client.post(f"{API}/companies", json={"name": "Usine B"}, headers=demo_headers)
    assert created.status_code == 201
    company_id = created.json()["id"]

    renamed = client.patch(f"{API}/companies/{company_id}", json={"name": "Usine B2"}, headers=demo_headers)
    assert renamed.json()["name"] == "Usine B2"

    # Same name twice for the same admin: refused (UNIQUE (admin_id, name)).
    duplicate = client.post(f"{API}/companies", json={"name": "Usine B2"}, headers=demo_headers)
    assert duplicate.status_code == 409

    assert client.delete(f"{API}/companies/{company_id}", headers=demo_headers).status_code == 204
    assert client.get(f"{API}/companies/{company_id}", headers=demo_headers).status_code == 404


def test_unknown_field_in_patch_is_refused(client: TestClient, demo_headers: dict[str, str]) -> None:
    ids = _demo_ids(client, demo_headers)
    response = client.patch(f"{API}/companies/{ids['company']}", json={"nom": "typo"}, headers=demo_headers)
    assert response.status_code == 422


# --- Zones, stations, mission, requirements ------------------------------------


def test_zone_and_station_rules(client: TestClient, demo_headers: dict[str, str]) -> None:
    ids = _demo_ids(client, demo_headers)
    nodes = f"{API}/companies/{ids['company']}/nodes"

    zone = client.post(nodes, json={"node_type": "zone", "name": "Zone Sud"}, headers=demo_headers)
    assert zone.status_code == 201
    station = client.post(
        nodes,
        json={"node_type": "station", "name": "Compresseurs", "parent_id": zone.json()["id"], "mission": "air"},
        headers=demo_headers,
    )
    assert station.status_code == 201

    # A station inside a station: refused with a clear message (the composite foreign
    # key of the database would refuse it too).
    nested = client.post(
        nodes,
        json={"node_type": "station", "name": "Sous-station", "parent_id": ids["station"]},
        headers=demo_headers,
    )
    assert nested.status_code == 422
    assert nested.json()["detail"] == "Le parent d'une station doit être une zone."

    # A station without parent: refused by the CHECK constraint, its code passed on.
    orphan = client.post(nodes, json={"node_type": "station", "name": "Orpheline"}, headers=demo_headers)
    assert orphan.status_code == 422
    assert orphan.json()["code"] == "23514"

    # Two zones with the same name in one company: refused (sibling names are unique).
    twin = client.post(nodes, json={"node_type": "zone", "name": "Zone Sud"}, headers=demo_headers)
    assert twin.status_code == 409

    # The session still works after refused writes.
    zones = client.get(nodes, params={"node_type": "zone"}, headers=demo_headers).json()
    assert {z["name"] for z in zones} == {"Zone industrielle Nord", "Zone Sud"}


def test_deleting_a_zone_with_stations_is_refused(client: TestClient, demo_headers: dict[str, str]) -> None:
    """ON DELETE RESTRICT: no zone (and all it contains) lost with one click."""
    ids = _demo_ids(client, demo_headers)

    response = client.delete(f"{API}/nodes/{ids['zone']}", headers=demo_headers)

    assert response.status_code == 409
    assert "dépendent" in response.json()["detail"]
    assert client.get(f"{API}/nodes/{ids['zone']}", headers=demo_headers).status_code == 200


def test_set_and_remove_mission(client: TestClient, demo_headers: dict[str, str]) -> None:
    ids = _demo_ids(client, demo_headers)
    url = f"{API}/nodes/{ids['zone']}"

    assert client.patch(url, json={"mission": "utilités"}, headers=demo_headers).json()["mission"] == "utilités"
    assert client.patch(url, json={"mission": None}, headers=demo_headers).json()["mission"] is None
    # Fields not sent are untouched (partial update).
    assert client.get(url, headers=demo_headers).json()["name"] == "Zone industrielle Nord"


def test_requirements_crud(client: TestClient, demo_headers: dict[str, str]) -> None:
    ids = _demo_ids(client, demo_headers)
    url = f"{API}/nodes/{ids['station']}/requirements"

    created = client.post(
        url, json={"metric": "temperature", "operator": "<=", "target_value": 40, "aggregation": "max"},
        headers=demo_headers,
    )
    assert created.status_code == 201
    assert created.json()["unit"] == "°C"  # read from measured_quantity, never sent
    requirement_id = created.json()["id"]
    assert len(client.get(url, headers=demo_headers).json()) == 3

    disabled = client.patch(f"{API}/requirements/{requirement_id}", json={"enabled": False}, headers=demo_headers)
    assert disabled.json()["enabled"] is False

    for bad in ({"operator": "="}, {"aggregation": "median"}, {"unit": "kW"}):
        body = {"metric": "debit", "operator": ">=", "target_value": 1, "aggregation": "sum", **bad}
        assert client.post(url, json=body, headers=demo_headers).status_code == 422, bad

    assert client.delete(f"{API}/requirements/{requirement_id}", headers=demo_headers).status_code == 204


# --- Equipment, sensors, thresholds, actuators ---------------------------------


def test_add_a_machine_with_sensor_threshold_and_actuator(client: TestClient, demo_headers: dict[str, str]) -> None:
    """The StationBuilder screen (mockup 5): a free-type machine, fully equipped."""
    ids = _demo_ids(client, demo_headers)

    machine = client.post(
        f"{API}/nodes/{ids['zone']}/equipment",
        json={"name": "Compresseur A", "service": "autre", "operating_parameters": {"puissance_electrique": 22}},
        headers=demo_headers,
    )
    assert machine.status_code == 201
    machine_id = machine.json()["id"]

    sensor = client.post(
        f"{API}/equipment/{machine_id}/sensors",
        json={"name": "Vibration A", "external_id": "compresseur-a-vibration",
              "measured_quantity": "vibration", "sampling_interval_s": 5},
        headers=demo_headers,
    )
    assert sensor.status_code == 201
    assert sensor.json()["equipment_id"] == machine_id and sensor.json()["location_node_id"] is None
    assert sensor.json()["unit"] == "mm/s"
    sensor_id = sensor.json()["id"]

    threshold = client.post(
        f"{API}/sensors/{sensor_id}/thresholds",
        json={"operator": ">", "threshold_value": 7.1, "severity": "warning"},
        headers=demo_headers,
    )
    assert threshold.status_code == 201

    actuator = client.post(
        f"{API}/equipment/{machine_id}/actuators",
        json={"name": "Relais A", "external_id": "compresseur-a-relais", "configuration": ON_OFF},
        headers=demo_headers,
    )
    assert actuator.status_code == 201
    actuator_id = actuator.json()["id"]

    detail = client.get(f"{API}/equipment/{machine_id}", headers=demo_headers).json()
    assert detail["sensors"][0]["thresholds"][0]["threshold_value"] == "7.1"
    assert [c["command"] for c in detail["actuators"][0]["configuration"]["commands"]] == ["ON", "OFF"]

    # RESTRICT: a machine that still carries a sensor and an actuator cannot be deleted...
    assert client.delete(f"{API}/equipment/{machine_id}", headers=demo_headers).status_code == 409
    # ...but once they are removed, it can. The threshold goes with its sensor (CASCADE).
    assert client.delete(f"{API}/sensors/{sensor_id}", headers=demo_headers).status_code == 204
    assert client.delete(f"{API}/actuators/{actuator_id}", headers=demo_headers).status_code == 204
    assert client.delete(f"{API}/equipment/{machine_id}", headers=demo_headers).status_code == 204


def test_machine_rules(client: TestClient, demo_headers: dict[str, str]) -> None:
    ids = _demo_ids(client, demo_headers)
    url = f"{API}/nodes/{ids['station']}/equipment"

    for label, body in {
        "service hors liste": {"name": "X", "service": "pump", "operating_parameters": {"puissance_electrique": 1}},
        "sans puissance": {"name": "X", "service": "pompe", "operating_parameters": {"debit": 40}},
        "clé inconnue": {"name": "X", "service": "pompe", "operating_parameters": {"puissance_electrique": 1, "puissance": 1}},
        "puissance en texte": {"name": "X", "service": "pompe", "operating_parameters": {"puissance_electrique": "15"}},
    }.items():
        assert client.post(url, json=body, headers=demo_headers).status_code == 422, label

    twin = {"name": "Pompe 1", "service": "pompe", "operating_parameters": {"puissance_electrique": 15}}
    assert client.post(url, json=twin, headers=demo_headers).status_code == 409


def test_sensor_and_actuator_rules(client: TestClient, demo_headers: dict[str, str]) -> None:
    ids = _demo_ids(client, demo_headers)
    sensors = f"{API}/nodes/{ids['station']}/sensors"
    base = {"name": "C", "external_id": "c-1", "measured_quantity": "debit"}

    assert client.post(sensors, json=base, headers=demo_headers).status_code == 422  # periodic without interval
    assert client.post(sensors, json={**base, "behavior": "evenementiel", "sampling_interval_s": 5},
                       headers=demo_headers).status_code == 422
    assert client.post(sensors, json={**base, "measured_quantity": "humidite", "sampling_interval_s": 5},
                       headers=demo_headers).status_code == 422
    # external_id already used by a seeded sensor: refused by the database (UNIQUE).
    assert client.post(sensors, json={**base, "external_id": "pompe-1-debit", "sampling_interval_s": 5},
                       headers=demo_headers).status_code == 409

    actuators = f"{API}/equipment/{ids['pump']}/actuators"
    for label, configuration in {
        "liste vide": {"commands": []},
        "pas une liste": {"commands": "ON"},
        "forme inconnue": {"commands": [{"command": "ON", "form": "switch"}]},
        "commande en double": {"commands": [{"command": "ON", "form": "button"}, {"command": "ON", "form": "button"}]},
    }.items():
        body = {"name": "R", "external_id": "r-1", "configuration": configuration}
        assert client.post(actuators, json=body, headers=demo_headers).status_code == 422, label


# --- Energy targets ------------------------------------------------------------


def test_energy_objectives(client: TestClient, demo_headers: dict[str, str]) -> None:
    ids = _demo_ids(client, demo_headers)

    on_pump = client.post(
        f"{API}/equipment/{ids['pump']}/energy-objectives",
        json={"indicator": "puissance_moyenne", "target_value": 15, "period": "jour",
              "valid_from": "2026-12-15T00:00:00+01:00"},
        headers=demo_headers,
    )
    assert on_pump.status_code == 201
    assert on_pump.json()["equipment_id"] == ids["pump"] and on_pump.json()["location_node_id"] is None
    assert on_pump.json()["unit"] == "kW"

    station_targets = f"{API}/nodes/{ids['station']}/energy-objectives"
    target = {"indicator": "energie", "target_value": 1, "period": "jour", "valid_from": "2027-01-01T00:00:00Z"}
    # A measure is not an energy indicator; "operator" and "unit" no longer exist (changes 11, 17).
    assert client.post(station_targets, json={**target, "indicator": "debit"}, headers=demo_headers).status_code == 422
    assert client.post(station_targets, json={**target, "operator": "<="}, headers=demo_headers).status_code == 422
    assert client.post(station_targets, json={**target, "unit": "kWh"}, headers=demo_headers).status_code == 422
    assert client.post(station_targets, json=target, headers=demo_headers).status_code == 201

    # Same station, same indicator, same period, overlapping dates: refused (EXCLUDE, 409).
    overlap = client.post(
        station_targets,
        json={"indicator": "puissance_moyenne", "target_value": 25, "period": "jour", "valid_from": "2027-01-01T00:00:00Z"},
        headers=demo_headers,
    )
    assert overlap.status_code == 409
    assert overlap.json()["code"] == "23P01"

    # Closing before the start is refused by the CHECK on dates.
    closed_too_early = client.patch(
        f"{API}/energy-objectives/{on_pump.json()['id']}",
        json={"valid_until": "2026-01-01T00:00:00+01:00"},
        headers=demo_headers,
    )
    assert closed_too_early.status_code == 422
    assert closed_too_early.json()["code"] == "23514"


# --- Ownership -----------------------------------------------------------------


def test_other_admin_cannot_see_or_touch_the_demo(
    client: TestClient, demo_headers: dict[str, str], other_headers: dict[str, str]
) -> None:
    ids = _demo_ids(client, demo_headers)

    assert [c["name"] for c in client.get(f"{API}/companies", headers=other_headers).json()] == ["Autre Usine"]
    for url in (f"/companies/{ids['company']}", f"/nodes/{ids['station']}", f"/equipment/{ids['pump']}",
                f"/nodes/{ids['station']}/config"):
        assert client.get(f"{API}{url}", headers=other_headers).status_code == 404, url
    assert client.delete(f"{API}/equipment/{ids['pump']}", headers=other_headers).status_code == 404

    # Using a demo zone as parent from another company: 404, never a hint that it exists.
    own_company = client.get(f"{API}/companies", headers=other_headers).json()[0]["id"]
    response = client.post(
        f"{API}/companies/{own_company}/nodes",
        json={"node_type": "station", "name": "Intruse", "parent_id": ids["zone"]},
        headers=other_headers,
    )
    assert response.status_code == 404


def test_unknown_id_is_404(client: TestClient, demo_headers: dict[str, str]) -> None:
    assert client.get(f"{API}/nodes/999999999", headers=demo_headers).status_code == 404
