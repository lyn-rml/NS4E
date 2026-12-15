"""Tests of perception/messages.py: topics and payloads, without broker or database."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.perception.messages import InvalidTopicError, parse_payload, parse_topic

RECEIVED = datetime(2026, 12, 15, 10, 0, 7, tzinfo=UTC)


# --- Topics ----------------------------------------------------------------------


def test_topic_of_a_pump_sensor() -> None:
    address = parse_topic("ns4e/1/1/2/3/5/data")
    assert (address.company_id, address.zone_id, address.station_id, address.equipment_id, address.sensor_id) == (
        1, 1, 2, 3, 5,
    )


def test_topic_of_a_station_sensor_has_no_equipment() -> None:
    address = parse_topic("ns4e/1/1/2/_/7/data")
    assert address.equipment_id is None and address.sensor_id == 7


@pytest.mark.parametrize(
    "topic",
    [
        "ns4e/1/2/3/5/data",       # 6 levels
        "ns4e/1/1/2/3/5/cmd",      # a command, not a measurement
        "ns4e/1/1/2/3/x/data",     # sensor id is not a number
        "ns4e/1/1/2/3/_/data",     # the sensor level can never be "_"
        "other/1/1/2/3/5/data",    # not our root
    ],
)
def test_bad_topics_are_refused(topic: str) -> None:
    with pytest.raises(InvalidTopicError):
        parse_topic(topic)


# --- Payloads --------------------------------------------------------------------


def test_good_message() -> None:
    body = b'{"sensor_id": 5, "value": 15.12, "unit": "kW", "ts": "2026-12-15T10:00:05.000Z"}'
    measurement = parse_payload(5, body, RECEIVED)

    assert measurement.value == Decimal("15.12")  # exact, not 15.1199999...
    assert measurement.measured_at == datetime(2026, 12, 15, 10, 0, 5, tzinfo=UTC)  # the device's time
    assert measurement.payload["unit"] == "kW"


@pytest.mark.parametrize("raw_value", ['"15.1"', "null", "true", "NaN"])
def test_value_that_is_not_a_number_becomes_null(raw_value: str) -> None:
    body = ('{"value": ' + raw_value + ', "ts": "2026-12-15T10:00:05Z"}').encode()
    measurement = parse_payload(5, body, RECEIVED)

    assert measurement.value is None  # the "unreadable measurement" signal (US-31)
    assert "value" in measurement.payload  # but the message is kept


def test_missing_value_becomes_null() -> None:
    assert parse_payload(5, b'{"ts": "2026-12-15T10:00:05Z"}', RECEIVED).value is None


@pytest.mark.parametrize("raw_ts", ['"hier"', '"2026-12-15T10:00:05"', "12345", None])
def test_missing_or_bad_timestamp_uses_reception_time(raw_ts: str | None) -> None:
    body = b'{"value": 1}' if raw_ts is None else ('{"value": 1, "ts": ' + raw_ts + "}").encode()
    assert parse_payload(5, body, RECEIVED).measured_at == RECEIVED


def test_body_that_is_not_json_is_kept_raw() -> None:
    measurement = parse_payload(5, b"pas du json", RECEIVED)

    assert measurement.value is None
    assert measurement.payload == {"raw": "pas du json"}
    assert measurement.measured_at == RECEIVED
