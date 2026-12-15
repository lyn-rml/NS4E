"""Reading one MQTT measurement: pure functions, no database, no network.

A measurement arrives on
    ns4e/{company}/{zone}/{station}/{equipment}/{sensor}/data      (7 levels, "_" = none)
with a JSON body such as
    {"sensor_id": 5, "value": 15.12, "unit": "kW", "ts": "2026-12-15T10:00:05.000Z"}

Rule of thumb: be strict about WHERE a message comes from (a bad topic is refused),
but keep WHAT it says even when it is broken (the raw payload is stored, value = NULL).
A broken measurement is information: it is the "incoherent sensor" signal of US-31.
"""

import json
import logging
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

logger = logging.getLogger(__name__)

TOPIC_LEVELS = 7
NO_LEVEL = "_"
DATA_SUFFIX = "data"


@dataclass(frozen=True)
class TopicAddress:
    """The ids written in a measurement topic. None where the topic says "_"."""

    company_id: int
    zone_id: int
    station_id: int | None
    equipment_id: int | None
    sensor_id: int


@dataclass(frozen=True)
class ParsedMeasurement:
    """One measurement, ready to become a sensor_history row."""

    sensor_id: int
    value: Decimal | None  # None: the message did not carry a usable number
    payload: dict[str, Any]  # the raw message, kept as received
    measured_at: datetime


class InvalidTopicError(ValueError):
    """The topic does not follow the 7-level convention for measurements."""


def _required_level(text: str, name: str) -> int:
    """A topic level that must be an id."""
    if not text.isdigit():
        raise InvalidTopicError(f"niveau {name} invalide : {text!r}")
    return int(text)


def _optional_level(text: str, name: str) -> int | None:
    """A topic level that is an id, or "_" when it does not apply."""
    return None if text == NO_LEVEL else _required_level(text, name)


def parse_topic(topic: str) -> TopicAddress:
    """Read the ids of a measurement topic.

    Raises:
        InvalidTopicError: wrong depth, not a "data" topic, or a level that is not an id.
    """
    levels = topic.split("/")
    if len(levels) != TOPIC_LEVELS or levels[0] != "ns4e" or levels[-1] != DATA_SUFFIX:
        raise InvalidTopicError(f"topic de mesure attendu (ns4e/…/{DATA_SUFFIX}, 7 niveaux) : {topic!r}")
    _, company, zone, station, equipment, sensor, _ = levels
    return TopicAddress(
        company_id=_required_level(company, "entreprise"),
        zone_id=_required_level(zone, "zone"),
        station_id=_optional_level(station, "station"),
        equipment_id=_optional_level(equipment, "équipement"),
        sensor_id=_required_level(sensor, "capteur"),
    )


def _number(raw: Any) -> Decimal | None:
    """A JSON number as an exact Decimal; anything else (text, bool, NaN, missing) -> None."""
    # bool is a subclass of int in Python: true/false must not become 1/0.
    if isinstance(raw, bool) or not isinstance(raw, int | float):
        return None
    if isinstance(raw, float) and not math.isfinite(raw):
        return None
    # str(): 15.12 stays 15.12 (Decimal(15.12) would give 15.1199999999999...).
    return Decimal(str(raw))


def _timestamp(raw: Any, received_at: datetime) -> datetime:
    """The device's time ("ts"), or the reception time when it is missing or unreadable."""
    if isinstance(raw, str):
        try:
            moment = datetime.fromisoformat(raw)
        except ValueError:
            pass
        else:
            # A time without zone is ambiguous: refuse it rather than guess.
            if moment.tzinfo is not None:
                return moment
    logger.warning("Horodatage absent ou illisible (%r) : heure de réception utilisée", raw)
    return received_at


def parse_payload(sensor_id: int, body: bytes, received_at: datetime | None = None) -> ParsedMeasurement:
    """Turn a message body into a measurement. Never raises: a broken body is kept as such.

    Args:
        sensor_id: the id read from the topic (the topic, not the body, decides).
        body: the raw MQTT payload.
        received_at: reception time, used when the body has no usable "ts".
    """
    received_at = received_at or datetime.now(UTC)
    text = body.decode("utf-8", errors="replace")
    try:
        decoded = json.loads(text)
    except json.JSONDecodeError:
        decoded = None

    if not isinstance(decoded, dict):
        # Not a JSON object: keep the text so the problem can be looked at later.
        logger.warning("Message illisible du capteur %s : %.80r", sensor_id, text)
        return ParsedMeasurement(sensor_id, None, {"raw": text}, received_at)

    return ParsedMeasurement(
        sensor_id=sensor_id,
        value=_number(decoded.get("value")),
        payload=decoded,
        measured_at=_timestamp(decoded.get("ts"), received_at),
    )
