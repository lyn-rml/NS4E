"""Pydantic schemas: the exact shape of what the API accepts and returns (database v2).

Three kinds per resource:
  * XCreate -> body of a POST (required fields, validated before any SQL runs);
  * XUpdate -> body of a PATCH (every field optional; only the fields sent change);
  * XRead   -> what the API returns (built from the SQLAlchemy object).

The Literal types repeat the database's CHECK lists, so a bad value gets a clear
422 at the door. PostgreSQL still checks them: it stays the final guard.
Units are never sent by the client: each answer carries the `unit` read from the
measured_quantity table (change 11).
"""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.auth.security import PASSWORD_MAX_BYTES

# --- Allowed values (same lists as the CHECK constraints of 01_schema.sql) ------

NodeType = Literal["zone", "station"]
Quantity = Literal["temperature", "puissance_electrique", "debit", "pression", "occupation", "vibration"]
Operator = Literal[">=", "<=", ">", "<"]  # no "=" (change 12)
Aggregation = Literal["sum", "avg", "min", "max"]  # change 13
SensorBehavior = Literal["periodique", "evenementiel", "interrogation"]  # change 25
Severity = Literal["info", "warning", "critical"]
EnergyIndicator = Literal["energie", "puissance_moyenne"]
Period = Literal["jour", "semaine", "mois", "an"]  # change 18
Service = Literal["pompe", "moteur", "serveur", "lampe", "autre"]  # change 21 (+ "autre")
CommandForm = Literal["button", "slider"]  # change 32
AnomalyType = Literal["energie", "mission", "equipement", "capteur"]
EventType = Literal["alerte_seuil", "anomalie"]
BehaviorStatus = Literal["proposee", "validee", "refusee", "executee", "echec"]
BehaviorMode = Literal["manuel", "automatique"]

_QUANTITY_CODES = frozenset(get_args(Quantity))
_REQUIRED_PARAMETER = "puissance_electrique"

# Simple e-mail shape check (something@something.something) without an extra library.
_EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class ReadModel(BaseModel):
    """Base of every XRead: can be built directly from a SQLAlchemy object."""

    model_config = ConfigDict(from_attributes=True)


class CreateModel(BaseModel):
    """Base of every XCreate: refuses unknown fields, so a typo (or a field removed in
    v2, like "unit" or "operator" on a target) is a clear 422, not silently ignored."""

    model_config = ConfigDict(extra="forbid")


class UpdateModel(BaseModel):
    """Base of every XUpdate: refuses unknown fields, so a typo is an error, not ignored."""

    model_config = ConfigDict(extra="forbid")


# --- Authentication ----------------------------------------------------------


def _normalize_email(value: str) -> str:
    """E-mails are compared in lower case: Admin@X.fr and admin@x.fr are one account."""
    return value.strip().lower()


class RegisterRequest(BaseModel):
    """Mockup 1 "Créer un compte": the account and its company in one form."""

    company_name: str = Field(min_length=1, max_length=200)
    email: str = Field(pattern=_EMAIL_PATTERN, max_length=254)
    password: str = Field(min_length=12)  # mockup 1: "12 caractères minimum"

    @field_validator("email")
    @classmethod
    def _lower_email(cls, value: str) -> str:
        return _normalize_email(value)

    @field_validator("password")
    @classmethod
    def _password_fits_bcrypt(cls, value: str) -> str:
        if len(value.encode()) > PASSWORD_MAX_BYTES:
            raise ValueError(f"le mot de passe dépasse {PASSWORD_MAX_BYTES} octets")
        return value


class LoginRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)

    @field_validator("email")
    @classmethod
    def _lower_email(cls, value: str) -> str:
        return _normalize_email(value)


class ChallengeResponse(BaseModel):
    """Password accepted, code sent: the client must now call /auth/verify."""

    challenge_id: str  # signed token naming the pending code, not a guessable number
    expires_at: datetime
    resend_after_seconds: int


class VerifyRequest(BaseModel):
    challenge_id: str
    code: str = Field(pattern=r"^\d{6}$")


class ResendRequest(BaseModel):
    challenge_id: str


class TokenResponse(BaseModel):
    """OAuth2-style answer: send `Authorization: Bearer <access_token>` afterwards."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int  # seconds


class UserRead(ReadModel):
    id: int
    username: str
    email: str
    # password_hash is deliberately absent: it must never leave the server.


# --- Companies ---------------------------------------------------------------


class CompanyCreate(CreateModel):
    name: str = Field(min_length=1, max_length=200)
    address: str | None = None


class CompanyUpdate(UpdateModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    address: str | None = None


class CompanyRead(ReadModel):
    id: int
    name: str
    address: str | None
    admin_id: int


class RegisterResponse(BaseModel):
    user: UserRead
    company: CompanyRead


# --- Zones and stations ------------------------------------------------------


class NodeCreate(CreateModel):
    """A zone (no parent_id) or a station (parent_id = a zone of the same company)."""

    node_type: NodeType
    name: str = Field(min_length=1, max_length=200)
    parent_id: int | None = None
    mission: str | None = None


class NodeUpdate(UpdateModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    mission: str | None = None  # send null to remove the mission
    parent_id: int | None = None  # move a station to another zone


class NodeRead(ReadModel):
    id: int
    company_id: int
    parent_id: int | None
    node_type: NodeType
    name: str
    mission: str | None


# --- Requirements ------------------------------------------------------------


class RequirementCreate(CreateModel):
    """e.g. debit >= 80 with aggregation "sum": the pumps' flows are added up."""

    metric: Quantity
    operator: Operator
    target_value: Decimal
    aggregation: Aggregation
    enabled: bool = True


class RequirementUpdate(UpdateModel):
    metric: Quantity | None = None
    operator: Operator | None = None
    target_value: Decimal | None = None
    aggregation: Aggregation | None = None
    enabled: bool | None = None


class RequirementRead(ReadModel):
    id: int
    location_node_id: int
    metric: Quantity
    operator: Operator
    target_value: Decimal
    unit: str  # from measured_quantity
    aggregation: Aggregation
    enabled: bool


# --- Equipment ---------------------------------------------------------------


def _check_operating_parameters(parameters: dict[str, Any]) -> dict[str, Any]:
    """Change 22: keys are quantity codes, values are numbers in that quantity's unit,
    and the nominal power is required. (The database checks the power; the API also
    checks the other keys, which a CHECK cannot list easily.)"""
    unknown = sorted(set(parameters) - _QUANTITY_CODES)
    if unknown:
        raise ValueError(f"clés inconnues {unknown} : utilisez les grandeurs {sorted(_QUANTITY_CODES)}")
    if _REQUIRED_PARAMETER not in parameters:
        raise ValueError(f"'{_REQUIRED_PARAMETER}' (en kW) est obligatoire")
    not_numbers = sorted(key for key, value in parameters.items()
                         if isinstance(value, bool) or not isinstance(value, int | float))
    if not_numbers:
        raise ValueError(f"valeurs non numériques pour {not_numbers}")
    return parameters


class EquipmentCreate(CreateModel):
    name: str = Field(min_length=1, max_length=200)
    service: Service
    operating_parameters: dict[str, Any]  # e.g. {"puissance_electrique": 15, "debit": 40}

    @field_validator("operating_parameters")
    @classmethod
    def _valid_parameters(cls, value: dict[str, Any]) -> dict[str, Any]:
        return _check_operating_parameters(value)


class EquipmentUpdate(UpdateModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    service: Service | None = None
    operating_parameters: dict[str, Any] | None = None

    @field_validator("operating_parameters")
    @classmethod
    def _valid_parameters(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        return None if value is None else _check_operating_parameters(value)


class EquipmentRead(ReadModel):
    id: int
    location_node_id: int
    name: str
    service: Service
    operating_parameters: dict[str, Any]


# --- Sensors and thresholds --------------------------------------------------


class SensorCreate(CreateModel):
    """The placement (node or machine) comes from the URL, not from the body."""

    name: str = Field(min_length=1, max_length=200)
    external_id: str = Field(min_length=1, max_length=200)  # the device's own name
    measured_quantity: Quantity
    behavior: SensorBehavior = "periodique"
    sampling_interval_s: int | None = Field(default=None, gt=0)
    degraded: bool = False

    @model_validator(mode="after")
    def _interval_matches_behavior(self) -> "SensorCreate":
        # Same rule as the CHECK sensor_interval_if_periodic_ck, with a clear message.
        if (self.behavior == "periodique") != (self.sampling_interval_s is not None):
            raise ValueError("sampling_interval_s est obligatoire pour un capteur périodique, interdit sinon")
        return self


class SensorUpdate(UpdateModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    external_id: str | None = Field(default=None, min_length=1, max_length=200)
    measured_quantity: Quantity | None = None
    behavior: SensorBehavior | None = None
    sampling_interval_s: int | None = Field(default=None, gt=0)
    degraded: bool | None = None  # set by the simulator scenario (US-21)


class ThresholdCreate(CreateModel):
    operator: Operator
    threshold_value: Decimal
    severity: Severity
    enabled: bool = True


class ThresholdUpdate(UpdateModel):
    operator: Operator | None = None
    threshold_value: Decimal | None = None
    severity: Severity | None = None
    enabled: bool | None = None


class ThresholdRead(ReadModel):
    id: int
    sensor_id: int
    operator: Operator
    threshold_value: Decimal
    severity: Severity
    enabled: bool


class SensorRead(ReadModel):
    id: int
    location_node_id: int | None
    equipment_id: int | None
    name: str
    external_id: str
    measured_quantity: Quantity
    unit: str  # from measured_quantity
    behavior: SensorBehavior
    sampling_interval_s: int | None
    degraded: bool


class SensorWithThresholds(SensorRead):
    thresholds: list[ThresholdRead]


# --- Actuators ---------------------------------------------------------------


class ActuatorCommand(BaseModel):
    """One command of an actuator (change 32), e.g. {"command": "OFF", "form": "button"}
    or {"command": "SET_SPEED", "form": "slider", "payload": {"min": 0, "max": 100}}."""

    model_config = ConfigDict(extra="forbid")

    command: str = Field(min_length=1, max_length=50)
    form: CommandForm
    payload: dict[str, Any] | None = None  # description of the accepted value


class ActuatorConfiguration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    commands: list[ActuatorCommand] = Field(min_length=1)

    @field_validator("commands")
    @classmethod
    def _unique_commands(cls, commands: list[ActuatorCommand]) -> list[ActuatorCommand]:
        names = [command.command for command in commands]
        if len(names) != len(set(names)):
            raise ValueError("une commande apparaît deux fois")
        return commands


class ActuatorCreate(CreateModel):
    name: str = Field(min_length=1, max_length=200)
    external_id: str = Field(min_length=1, max_length=200)
    configuration: ActuatorConfiguration


class ActuatorUpdate(UpdateModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    external_id: str | None = Field(default=None, min_length=1, max_length=200)
    configuration: ActuatorConfiguration | None = None


class ActuatorRead(ReadModel):
    id: int
    equipment_id: int
    name: str
    external_id: str
    configuration: dict[str, Any]


# --- Energy (ISO 50001) ------------------------------------------------------


class EnergyObjectiveCreate(CreateModel):
    """Consumption must stay <= target_value (always "at most", change 17), per period."""

    indicator: EnergyIndicator
    target_value: Decimal = Field(ge=0)
    period: Period
    valid_from: datetime
    valid_until: datetime | None = None  # null: the target stays open


class EnergyObjectiveUpdate(UpdateModel):
    target_value: Decimal | None = Field(default=None, ge=0)
    valid_from: datetime | None = None
    valid_until: datetime | None = None  # set a date to close the target


class EnergyObjectiveRead(ReadModel):
    id: int
    location_node_id: int | None
    equipment_id: int | None
    indicator: EnergyIndicator
    target_value: Decimal
    unit: str  # kWh or kW, from measured_quantity
    period: Period
    valid_from: datetime
    valid_until: datetime | None


class EnergyBaselineRead(ReadModel):
    id: int
    location_node_id: int | None
    equipment_id: int | None
    indicator: EnergyIndicator
    reference_value: Decimal
    unit: str
    period: Period
    period_start: datetime
    period_end: datetime
    reference_conditions: dict[str, Any]


# --- Building tree (GET /companies/{id}/tree) --------------------------------


class EquipmentDetail(EquipmentRead):
    sensors: list[SensorWithThresholds]
    actuators: list[ActuatorRead]


class TreeNode(NodeRead):
    """A zone with its stations, or a station; each with its sensors and equipment."""

    sensors: list[SensorWithThresholds]
    equipment: list[EquipmentDetail]
    stations: list["TreeNode"] = Field(default_factory=list)


class CompanyTree(CompanyRead):
    zones: list[TreeNode]


# --- Node configuration bundle (GET /nodes/{id}/config) ----------------------


class EquipmentConfig(EquipmentDetail):
    """A machine in the config bundle. Its own target/baseline travel with it: that is
    how the agents spot which machine overconsumes (Database.md, "Agent neuronal")."""

    energy_objectives: list[EnergyObjectiveRead]  # valid now
    energy_baselines: list[EnergyBaselineRead]


class NodeConfig(NodeRead):
    """Everything the simulator and the agents need about one node (Database.md, "Agent neuronal")."""

    requirements: list[RequirementRead]
    sensors: list[SensorWithThresholds]
    equipment: list[EquipmentConfig]
    energy_objectives: list[EnergyObjectiveRead]  # valid now
    energy_baselines: list[EnergyBaselineRead]
    stations: list["NodeConfig"] = Field(default_factory=list)  # a zone brings its stations along


# --- Measurements and events -------------------------------------------------


class SensorHistoryRead(ReadModel):
    id: int
    sensor_id: int
    value: Decimal | None  # null: the message could not be read
    payload: dict[str, Any]
    measured_at: datetime


class EventSensorValueRead(BaseModel):
    """A measurement kept as a cause of an event (read through sensor_history)."""

    sensor_history_id: int
    sensor_id: int
    value: Decimal | None
    payload: dict[str, Any]
    measured_at: datetime


class SystemBehaviorRead(ReadModel):
    id: int
    actuator_id: int
    command: str
    command_value: dict[str, Any] | None
    status: BehaviorStatus
    mode: BehaviorMode
    reason: str | None
    estimated_saving_kwh: Decimal | None
    requested_at: datetime
    executed_at: datetime | None
    target_equipment_ids: list[int]


class EventRead(ReadModel):
    id: int
    equipment_id: int | None
    location_node_id: int | None
    event_type: EventType
    anomaly_type: AnomalyType | None
    threshold_id: int | None
    detected_at: datetime
    resolved_at: datetime | None
    estimated_impact_kwh: Decimal | None
    description: str | None


class EventDetail(EventRead):
    sensor_values: list[EventSensorValueRead]
    behaviors: list[SystemBehaviorRead]
