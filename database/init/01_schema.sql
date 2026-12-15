-- =============================================================================
-- 01_schema.sql: the NS4E database schema, version 2 (PostgreSQL 17).
--
-- 17 tables: the 15 business tables of docs/Database.md, the reference table
-- measured_quantity (change 11) and login_code (login by e-mail code).
-- It applies the 45 changes approved in docs/database-changes.md; the numbers
-- in the comments ("change 8") point to that file.
--
-- Run it once, on the EMPTY database `ns4e`:
--
--     set -a; . ./.env; set +a
--     psql -v ON_ERROR_STOP=1 -f database/init/01_schema.sql
--
-- Everything is inside one transaction (BEGIN ... COMMIT): if any line fails,
-- nothing is created, so the database is never left half-built.
--
-- Rules used everywhere (not repeated on each table):
--   * ids are bigint identity columns (auto-numbered by PostgreSQL);
--   * lists of allowed values are text + CHECK (easier to change than ENUM types);
--   * decimals are numeric (exact), JSON is jsonb (change 20), dates timestamptz (16);
--   * every foreign key is NOT NULL when the link is required, and has an index
--     (PostgreSQL does not index foreign keys by itself, change 5). When a UNIQUE
--     constraint already starts with the column, its index serves and no second
--     index is created;
--   * "exactly one of the two" is num_nonnulls(a, b) = 1 (change 15);
--   * ON DELETE RESTRICT where losing data with one click would hurt; CASCADE only
--     for rows that mean nothing without their parent (settings, link rows).
--     A refused delete raises SQLSTATE 23503 (foreign_key_violation), the same code
--     as an insert pointing to nothing; the API tells them apart by the request.
-- =============================================================================

BEGIN;

-- btree_gist lets an EXCLUDE constraint mix "=" on ids and "&&" on date ranges
-- (changes 19 and 35). It ships with PostgreSQL and is a "trusted" extension:
-- the database owner may enable it without admin rights.
CREATE EXTENSION IF NOT EXISTS btree_gist;

-- -----------------------------------------------------------------------------
-- 1. Reference data: quantities and their units (change 11)
-- -----------------------------------------------------------------------------

-- One row per quantity: its code, its unit, and its category. The unit lives HERE
-- only: no other table has a unit column, so "a flow in kW" cannot be written.
CREATE TABLE measured_quantity (
    code     text PRIMARY KEY,
    unit     text NOT NULL,
    category text NOT NULL CHECK (category IN ('mesure', 'indicateur_energie')),

    -- Target of the composite foreign keys below: they check the code AND its category.
    CONSTRAINT measured_quantity_code_category_uk UNIQUE (code, category)
);

INSERT INTO measured_quantity (code, unit, category) VALUES
    ('temperature',          '°C',        'mesure'),
    ('puissance_electrique', 'kW',        'mesure'),
    ('debit',                'm3/h',      'mesure'),
    ('pression',             'bar',       'mesure'),
    ('occupation',           'personnes', 'mesure'),
    ('vibration',            'mm/s',      'mesure'),
    ('energie',              'kWh',       'indicateur_energie'),
    ('puissance_moyenne',    'kW',        'indicateur_energie');

-- -----------------------------------------------------------------------------
-- 2. Accounts and companies
-- -----------------------------------------------------------------------------

-- A user account ("user" is a reserved word, change 1). Login is by e-mail;
-- username is only a display name and may repeat.
CREATE TABLE app_user (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username      text NOT NULL,
    email         text NOT NULL,
    password_hash text NOT NULL  -- the bcrypt hash only, never the password
);

-- Change 2: an index on an EXPRESSION. Lyn@x.com and lyn@x.com are one account.
CREATE UNIQUE INDEX app_user_email_lower_uk ON app_user (lower(email));

-- A company has exactly one administrator (NOT NULL + foreign key, change 3).
CREATE TABLE company (
    id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name     text NOT NULL,
    address  text,
    -- RESTRICT (change 4): a user who still administers a company cannot be deleted.
    admin_id bigint NOT NULL REFERENCES app_user (id) ON DELETE RESTRICT,

    -- No two "Usine Nord" for the same admin. Its index (admin_id first) also
    -- serves "list my companies" (change 5).
    CONSTRAINT company_admin_name_uk UNIQUE (admin_id, name)
);

-- -----------------------------------------------------------------------------
-- 3. Zones and stations (one self-referencing table)
-- -----------------------------------------------------------------------------

CREATE TABLE location_node (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- RESTRICT: a company that still has zones cannot be deleted.
    company_id bigint NOT NULL REFERENCES company (id) ON DELETE RESTRICT,
    parent_id  bigint,
    node_type  text NOT NULL CHECK (node_type IN ('zone', 'station')),  -- change 6
    name       text NOT NULL,
    mission    text,  -- free text (US-04); the requirements carry the numbers

    -- Generated column (change 8): 'zone' when there is a parent, NULL otherwise.
    -- PostgreSQL computes it; nobody can write it by hand.
    parent_type text GENERATED ALWAYS AS (CASE WHEN parent_id IS NULL THEN NULL ELSE 'zone' END) STORED,

    -- Change 7: a zone has no parent, a station always has one.
    CONSTRAINT location_node_parent_by_type_ck CHECK (
        (node_type = 'zone'    AND parent_id IS NULL) OR
        (node_type = 'station' AND parent_id IS NOT NULL)
    ),

    -- Change 8: a composite foreign key checks three things at once. The parent
    -- (parent_id) must exist, belong to the SAME company (company_id), and be a
    -- 'zone' (parent_type). So a station can never be a parent, and no station can
    -- hang under another company's zone. For a zone, parent_id is NULL and the key
    -- is not checked (MATCH SIMPLE). RESTRICT: a zone with stations cannot be deleted.
    CONSTRAINT location_node_id_company_type_uk UNIQUE (id, company_id, node_type),
    CONSTRAINT location_node_parent_fk FOREIGN KEY (parent_id, company_id, parent_type)
        REFERENCES location_node (id, company_id, node_type) ON DELETE RESTRICT,

    -- No two "Station 1" in the same zone, and no two zones with the same name in a
    -- company. NULLS NOT DISTINCT (PostgreSQL 15+): two zones have parent_id NULL,
    -- and here NULL must count as equal, otherwise zones would escape the rule.
    -- Its index (company_id first) also serves "the zones of my company" (change 9).
    CONSTRAINT location_node_sibling_name_uk UNIQUE NULLS NOT DISTINCT (company_id, parent_id, name)
);

CREATE INDEX location_node_parent_id_idx ON location_node (parent_id);  -- change 9

-- -----------------------------------------------------------------------------
-- 4. Mission requirements
-- -----------------------------------------------------------------------------

-- A requirement of a zone or station, e.g. debit >= 80 (in m3/h, the unit of 'debit').
CREATE TABLE node_requirement (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- CASCADE (change 14): a requirement means nothing without its node.
    location_node_id bigint NOT NULL REFERENCES location_node (id) ON DELETE CASCADE,
    metric           text NOT NULL,
    -- Constant generated column, used by the composite foreign key: the metric
    -- must be a quantity of category 'mesure' (not an energy indicator).
    metric_category  text GENERATED ALWAYS AS ('mesure') STORED,
    -- No "=" (change 12): a measured decimal is almost never exactly equal.
    operator         text NOT NULL CHECK (operator IN ('>=', '<=', '>', '<')),
    target_value     numeric NOT NULL,
    -- Change 13: how the sensors of the node are combined into one observed value.
    aggregation      text NOT NULL CHECK (aggregation IN ('sum', 'avg', 'min', 'max')),
    enabled          boolean NOT NULL DEFAULT true,

    CONSTRAINT node_requirement_metric_fk FOREIGN KEY (metric, metric_category)
        REFERENCES measured_quantity (code, category)
);

CREATE INDEX node_requirement_location_node_id_idx ON node_requirement (location_node_id);

-- -----------------------------------------------------------------------------
-- 5. Equipment
-- -----------------------------------------------------------------------------

CREATE TABLE equipment (
    id                   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- RESTRICT: a node that still has equipment cannot be deleted.
    location_node_id     bigint NOT NULL REFERENCES location_node (id) ON DELETE RESTRICT,
    name                 text NOT NULL,
    -- Change 21: a fixed list (a dropdown in the interface). 'autre' is the free-type
    -- machine of mockup 5, simulated as a generic ON/OFF load.
    service              text NOT NULL CHECK (service IN ('pompe', 'moteur', 'serveur', 'lampe', 'autre')),
    -- Change 22: keys are quantity codes and values are in that quantity's unit,
    -- e.g. {"puissance_electrique": 15, "debit": 40} = 15 kW and 40 m3/h.
    operating_parameters jsonb NOT NULL,

    CONSTRAINT equipment_parameters_object_ck CHECK (jsonb_typeof(operating_parameters) = 'object'),
    -- The nominal power is required (savings US-39, ranking US-16), and must be a number.
    -- IS NOT DISTINCT FROM, not "=": when the key is missing, jsonb_typeof gives NULL,
    -- and a CHECK whose result is NULL counts as PASSED. This form turns NULL into false.
    CONSTRAINT equipment_parameters_power_ck
        CHECK (jsonb_typeof(operating_parameters -> 'puissance_electrique') IS NOT DISTINCT FROM 'number'),
    -- No two "Pompe 1" in the same station; its index also serves the foreign key.
    CONSTRAINT equipment_node_name_uk UNIQUE (location_node_id, name)
);

-- -----------------------------------------------------------------------------
-- 6. Energy targets and baselines (ISO 50001)
-- -----------------------------------------------------------------------------

-- Energy target (§3.4.15) on a node OR a machine: actual consumption <= target_value,
-- measured per `period`, while the target is valid. No operator column (change 17):
-- a target is always "at most".
CREATE TABLE energy_objective (
    id                 bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    location_node_id   bigint REFERENCES location_node (id) ON DELETE CASCADE,
    equipment_id       bigint REFERENCES equipment (id) ON DELETE CASCADE,
    indicator          text NOT NULL,
    indicator_category text GENERATED ALWAYS AS ('indicateur_energie') STORED,
    target_value       numeric NOT NULL,
    period             text NOT NULL CHECK (period IN ('jour', 'semaine', 'mois', 'an')),  -- change 18
    valid_from         timestamptz NOT NULL,
    valid_until        timestamptz,  -- NULL: the target stays open

    CONSTRAINT energy_objective_one_scope_ck CHECK (num_nonnulls(location_node_id, equipment_id) = 1),
    CONSTRAINT energy_objective_period_ck CHECK (valid_until IS NULL OR valid_until > valid_from),
    CONSTRAINT energy_objective_indicator_fk FOREIGN KEY (indicator, indicator_category)
        REFERENCES measured_quantity (code, category),
    -- Change 19: no two targets that are the same on every point (scope, indicator,
    -- period) with overlapping validity. && means "the date ranges overlap".
    -- coalesce(..., 0): the unused scope column is NULL, and NULL = NULL is not
    -- "true" in SQL, so without it two overlapping targets of the same station
    -- would NOT be caught. Ids start at 1, so 0 never matches a real row.
    CONSTRAINT energy_objective_no_overlap EXCLUDE USING gist (
        (coalesce(location_node_id, 0)) WITH =,
        (coalesce(equipment_id, 0))     WITH =,
        indicator                       WITH =,
        period                          WITH =,
        tstzrange(valid_from, valid_until) WITH &&
    )
);

CREATE INDEX energy_objective_location_node_id_idx ON energy_objective (location_node_id);
CREATE INDEX energy_objective_equipment_id_idx     ON energy_objective (equipment_id);

-- Energy baseline (EnB, §3.4.7): consumption measured over a CLOSED past period,
-- expressed per `period` so it compares with a target of the same period (change 34).
CREATE TABLE energy_baseline (
    id                   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    location_node_id     bigint REFERENCES location_node (id) ON DELETE CASCADE,
    equipment_id         bigint REFERENCES equipment (id) ON DELETE CASCADE,
    indicator            text NOT NULL,
    indicator_category   text GENERATED ALWAYS AS ('indicateur_energie') STORED,
    reference_value      numeric NOT NULL,
    period               text NOT NULL CHECK (period IN ('jour', 'semaine', 'mois', 'an')),
    period_start         timestamptz NOT NULL,
    period_end           timestamptz NOT NULL,
    reference_conditions jsonb NOT NULL DEFAULT '{}',  -- mission, equipment running...

    CONSTRAINT energy_baseline_one_scope_ck CHECK (num_nonnulls(location_node_id, equipment_id) = 1),
    CONSTRAINT energy_baseline_period_ck CHECK (period_end > period_start),
    CONSTRAINT energy_baseline_conditions_object_ck CHECK (jsonb_typeof(reference_conditions) = 'object'),
    CONSTRAINT energy_baseline_indicator_fk FOREIGN KEY (indicator, indicator_category)
        REFERENCES measured_quantity (code, category),
    -- Change 35: same rule as the targets; a new baseline starts after the old one.
    CONSTRAINT energy_baseline_no_overlap EXCLUDE USING gist (
        (coalesce(location_node_id, 0)) WITH =,
        (coalesce(equipment_id, 0))     WITH =,
        indicator                       WITH =,
        period                          WITH =,
        tstzrange(period_start, period_end) WITH &&
    )
);

CREATE INDEX energy_baseline_location_node_id_idx ON energy_baseline (location_node_id);
CREATE INDEX energy_baseline_equipment_id_idx     ON energy_baseline (equipment_id);

-- -----------------------------------------------------------------------------
-- 7. Sensors, thresholds, actuators
-- -----------------------------------------------------------------------------

CREATE TABLE sensor (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- RESTRICT: equipment (or a node) that still carries sensors cannot be deleted.
    location_node_id    bigint REFERENCES location_node (id) ON DELETE RESTRICT,
    equipment_id        bigint REFERENCES equipment (id) ON DELETE RESTRICT,
    name                text NOT NULL,              -- change 24: "Débitmètre P1"
    -- Change 24: the name the device itself knows (simulator, Arduino card).
    -- MQTT topics still use the database ids (docs/Demo_1, section MQTT).
    external_id         text NOT NULL UNIQUE,
    measured_quantity   text NOT NULL,
    quantity_category   text GENERATED ALWAYS AS ('mesure') STORED,
    -- Change 25: HOW it sends (behavior) and WHETHER it works (degraded) are two questions.
    behavior            text NOT NULL CHECK (behavior IN ('periodique', 'evenementiel', 'interrogation')),
    degraded            boolean NOT NULL DEFAULT false,
    sampling_interval_s integer CHECK (sampling_interval_s > 0),

    CONSTRAINT sensor_one_scope_ck CHECK (num_nonnulls(location_node_id, equipment_id) = 1),
    -- Change 26: an interval is required for a periodic sensor, forbidden otherwise.
    CONSTRAINT sensor_interval_if_periodic_ck CHECK ((behavior = 'periodique') = (sampling_interval_s IS NOT NULL)),
    CONSTRAINT sensor_quantity_fk FOREIGN KEY (measured_quantity, quantity_category)
        REFERENCES measured_quantity (code, category)
);

CREATE INDEX sensor_location_node_id_idx ON sensor (location_node_id);
CREATE INDEX sensor_equipment_id_idx     ON sensor (equipment_id);

-- An alert threshold, in the unit of its sensor's quantity.
CREATE TABLE sensor_threshold (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- CASCADE (change 27): a threshold is a setting of its sensor.
    sensor_id       bigint NOT NULL REFERENCES sensor (id) ON DELETE CASCADE,
    operator        text NOT NULL CHECK (operator IN ('>=', '<=', '>', '<')),
    threshold_value numeric NOT NULL,
    severity        text NOT NULL CHECK (severity IN ('info', 'warning', 'critical')),
    enabled         boolean NOT NULL DEFAULT true,  -- change 29: silence without deleting

    -- Change 28: one "warning >" per sensor; a high AND a low threshold stay possible.
    -- Its index (sensor_id first) serves the foreign key.
    CONSTRAINT sensor_threshold_kind_uk UNIQUE (sensor_id, severity, operator)
);

CREATE TABLE actuator (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    equipment_id  bigint NOT NULL REFERENCES equipment (id) ON DELETE RESTRICT,
    name          text NOT NULL,           -- change 31: "Relais pompe 1"
    external_id   text NOT NULL UNIQUE,    -- change 31: the device's own name
    -- Change 32: a LIST of commands, e.g.
    -- {"commands": [{"command": "ON", "form": "button"}, {"command": "OFF", "form": "button"}]}
    configuration jsonb NOT NULL,

    CONSTRAINT actuator_configuration_object_ck CHECK (jsonb_typeof(configuration) = 'object'),
    -- IS NOT DISTINCT FROM: a missing "commands" key must fail too (see equipment).
    CONSTRAINT actuator_commands_array_ck CHECK (jsonb_typeof(configuration -> 'commands') IS NOT DISTINCT FROM 'array')
);

CREATE INDEX actuator_equipment_id_idx ON actuator (equipment_id);

-- -----------------------------------------------------------------------------
-- 8. Measurements
-- -----------------------------------------------------------------------------

-- The biggest table: one row per message of each sensor.
CREATE TABLE sensor_history (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- RESTRICT: the history feeds the baseline and explains past events.
    sensor_id   bigint NOT NULL REFERENCES sensor (id) ON DELETE RESTRICT,
    -- Change 37: the number, extracted once, so averages over months stay fast.
    -- NULL means the message could not be read (a sign for US-31).
    value       numeric,
    payload     jsonb NOT NULL,  -- the raw message, kept as received
    measured_at timestamptz NOT NULL,

    CONSTRAINT sensor_history_payload_object_ck CHECK (jsonb_typeof(payload) = 'object')
);

-- Change 36: "this sensor between two dates", in that column order.
CREATE INDEX sensor_history_sensor_time_idx ON sensor_history (sensor_id, measured_at);

-- -----------------------------------------------------------------------------
-- 9. Events and decisions (written by the agents)
-- -----------------------------------------------------------------------------

-- A threshold alert (US-28) or an anomaly found by the agents (US-29 to US-32).
CREATE TABLE event (
    id                   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    equipment_id         bigint REFERENCES equipment (id) ON DELETE RESTRICT,
    location_node_id     bigint REFERENCES location_node (id) ON DELETE RESTRICT,
    event_type           text NOT NULL CHECK (event_type IN ('alerte_seuil', 'anomalie')),  -- change 39
    anomaly_type         text CHECK (anomaly_type IN ('energie', 'mission', 'equipement', 'capteur')),
    threshold_id         bigint REFERENCES sensor_threshold (id) ON DELETE SET NULL,  -- which threshold
    detected_at          timestamptz NOT NULL DEFAULT now(),
    resolved_at          timestamptz,           -- change 40, US-48; NULL = still open
    estimated_impact_kwh numeric,               -- change 40, US-35: priority by impact
    description          text,                  -- change 40, US-33/US-40: the explanation

    CONSTRAINT event_one_scope_ck CHECK (num_nonnulls(location_node_id, equipment_id) = 1),  -- change 38
    -- An alert has no anomaly type; an anomaly has one and no threshold.
    CONSTRAINT event_type_fields_ck CHECK (
        (event_type = 'alerte_seuil' AND anomaly_type IS NULL) OR
        (event_type = 'anomalie' AND anomaly_type IS NOT NULL AND threshold_id IS NULL)
    ),
    CONSTRAINT event_resolved_ck CHECK (resolved_at IS NULL OR resolved_at >= detected_at)
);

CREATE INDEX event_equipment_id_idx     ON event (equipment_id);
CREATE INDEX event_location_node_id_idx ON event (location_node_id);
CREATE INDEX event_threshold_id_idx     ON event (threshold_id);

-- Change 41: the measurements that caused an event, pointed to, not copied.
-- A link table: the pair is the key.
CREATE TABLE event_sensor_value (
    event_id          bigint NOT NULL REFERENCES event (id) ON DELETE CASCADE,
    sensor_history_id bigint NOT NULL REFERENCES sensor_history (id) ON DELETE RESTRICT,
    PRIMARY KEY (event_id, sensor_history_id)
);

CREATE INDEX event_sensor_value_history_id_idx ON event_sensor_value (sensor_history_id);

-- An action proposed by the agents, then validated/refused and executed (changes 42-44).
CREATE TABLE system_behavior (
    id                   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_id             bigint NOT NULL REFERENCES event (id) ON DELETE CASCADE,
    -- RESTRICT: an actuator that already acted cannot be deleted (US-44, US-45).
    actuator_id          bigint NOT NULL REFERENCES actuator (id) ON DELETE RESTRICT,
    command              text NOT NULL,   -- one of the actuator's commands (checked by the API)
    command_value        jsonb,           -- change 44: e.g. {"value": 60}; NULL for OFF
    status               text NOT NULL DEFAULT 'proposee'
                         CHECK (status IN ('proposee', 'validee', 'refusee', 'executee', 'echec')),
    mode                 text NOT NULL CHECK (mode IN ('manuel', 'automatique')),
    reason               text,            -- change 43, US-40: why recommended or refused
    estimated_saving_kwh numeric,         -- change 43, US-39
    requested_at         timestamptz NOT NULL DEFAULT now(),
    executed_at          timestamptz,

    CONSTRAINT system_behavior_dates_ck CHECK (executed_at IS NULL OR executed_at >= requested_at)
);

CREATE INDEX system_behavior_event_id_idx    ON system_behavior (event_id);
CREATE INDEX system_behavior_actuator_id_idx ON system_behavior (actuator_id);

-- The machines an action targets. Always includes the machine that carries the
-- actuator (an API rule), so its node's requirements are checked too.
CREATE TABLE behavior_target (
    behavior_id  bigint NOT NULL REFERENCES system_behavior (id) ON DELETE CASCADE,  -- change 45
    equipment_id bigint NOT NULL REFERENCES equipment (id) ON DELETE RESTRICT,
    PRIMARY KEY (behavior_id, equipment_id)
);

CREATE INDEX behavior_target_equipment_id_idx ON behavior_target (equipment_id);  -- change 45

-- -----------------------------------------------------------------------------
-- 10. Login codes (not a business table)
-- -----------------------------------------------------------------------------

-- A 6-digit code sent by e-mail (mockup 3): valid 10 minutes, 5 attempts.
-- Only a keyed hash (HMAC) of the code is stored.
CREATE TABLE login_code (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id    bigint NOT NULL REFERENCES app_user (id) ON DELETE CASCADE,
    code_hash  text NOT NULL,
    expires_at timestamptz NOT NULL,
    attempts   int NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 5),
    used_at    timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX login_code_user_id_idx ON login_code (user_id);

COMMIT;
