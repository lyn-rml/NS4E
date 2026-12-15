-- NS4E : schéma PostgreSQL (>= 14)
-- Source : Database.md. Les règles de la section « Contraintes » sont portées ici.
-- La table USER s'appelle app_user : user est un mot réservé de PostgreSQL.

BEGIN;

-- ---------------------------------------------------------------------------
-- Vocabulaires partagés
-- ---------------------------------------------------------------------------

CREATE DOMAIN measured_quantity AS text
    CHECK (VALUE IN ('temperature', 'puissance_electrique', 'debit',
                     'pression', 'occupation', 'vibration'));

CREATE DOMAIN comparison_operator AS text
    CHECK (VALUE IN ('>=', '<=', '>', '<', '='));

CREATE DOMAIN energy_indicator AS text
    CHECK (VALUE IN ('energie', 'puissance_moyenne'));

-- ---------------------------------------------------------------------------
-- Configuration de l'entreprise (exigence 1)
-- ---------------------------------------------------------------------------

CREATE TABLE app_user (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username      text NOT NULL,
    email         text NOT NULL UNIQUE,
    password_hash text NOT NULL
);

CREATE TABLE company (
    id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name     text NOT NULL,
    address  text,
    admin_id bigint NOT NULL REFERENCES app_user (id)
);

-- Zone ou station. La hiérarchie est imposée sans trigger :
--  * une zone n'a pas de parent, une station en a un (CHECK) ;
--  * le parent d'une station est une zone de la même entreprise
--    (clé étrangère composite vers (id, company_id, node_type)) ;
--  * une station n'a donc pas d'enfant, et une zone qui a des stations
--    ne peut pas devenir station (ON UPDATE RESTRICT).
CREATE TABLE location_node (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id       bigint NOT NULL REFERENCES company (id) ON DELETE CASCADE,
    parent_id        bigint,
    node_type        text NOT NULL CHECK (node_type IN ('zone', 'station')),
    name             text NOT NULL,
    mission          text,
    parent_node_type text GENERATED ALWAYS AS
                         (CASE WHEN parent_id IS NOT NULL THEN 'zone' END) STORED,
    CONSTRAINT location_node_parent_matches_type
        CHECK ((node_type = 'zone') = (parent_id IS NULL)),
    CONSTRAINT location_node_identity UNIQUE (id, company_id, node_type),
    CONSTRAINT location_node_parent_is_zone_same_company
        FOREIGN KEY (parent_id, company_id, parent_node_type)
        REFERENCES location_node (id, company_id, node_type)
        ON UPDATE RESTRICT ON DELETE CASCADE
);
CREATE INDEX ON location_node (company_id);
CREATE INDEX ON location_node (parent_id);

CREATE TABLE node_requirement (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    location_node_id bigint NOT NULL REFERENCES location_node (id) ON DELETE CASCADE,
    metric           measured_quantity NOT NULL,
    operator         comparison_operator NOT NULL,
    target_value     numeric NOT NULL,
    unit             text NOT NULL,
    enabled          boolean NOT NULL DEFAULT true
);
CREATE INDEX ON node_requirement (location_node_id);

CREATE TABLE equipment (
    id                   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    location_node_id     bigint NOT NULL REFERENCES location_node (id) ON DELETE CASCADE,
    name                 text NOT NULL,
    service              text NOT NULL,
    operating_parameters jsonb NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(operating_parameters) = 'object')
);
CREATE INDEX ON equipment (location_node_id);

CREATE TABLE energy_objective (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    location_node_id bigint REFERENCES location_node (id) ON DELETE CASCADE,
    equipment_id     bigint REFERENCES equipment (id) ON DELETE CASCADE,
    indicator        energy_indicator NOT NULL,
    operator         comparison_operator NOT NULL,
    target_value     numeric NOT NULL,
    unit             text NOT NULL,
    valid_from       timestamptz NOT NULL DEFAULT now(),
    valid_until      timestamptz,
    CONSTRAINT energy_objective_one_scope
        CHECK ((location_node_id IS NULL) <> (equipment_id IS NULL)),
    CONSTRAINT energy_objective_unit_matches
        CHECK ((indicator = 'energie' AND unit = 'kWh')
            OR (indicator = 'puissance_moyenne' AND unit = 'kW')),
    CONSTRAINT energy_objective_period
        CHECK (valid_until IS NULL OR valid_until > valid_from)
);
CREATE INDEX ON energy_objective (location_node_id);
CREATE INDEX ON energy_objective (equipment_id);

CREATE TABLE sensor (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    location_node_id  bigint REFERENCES location_node (id) ON DELETE CASCADE,
    equipment_id      bigint REFERENCES equipment (id) ON DELETE CASCADE,
    name              text NOT NULL,
    measured_quantity measured_quantity NOT NULL,
    unit              text NOT NULL,
    behavior          text NOT NULL DEFAULT 'periodique'
        CHECK (behavior IN ('periodique', 'evenementiel', 'interrogation', 'degrade')),
    CONSTRAINT sensor_one_mount
        CHECK ((location_node_id IS NULL) <> (equipment_id IS NULL))
);
CREATE INDEX ON sensor (location_node_id);
CREATE INDEX ON sensor (equipment_id);

CREATE TABLE sensor_threshold (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sensor_id       bigint NOT NULL REFERENCES sensor (id) ON DELETE CASCADE,
    operator        comparison_operator NOT NULL,
    threshold_value numeric NOT NULL,
    severity        text NOT NULL CHECK (severity IN ('info', 'warning', 'critical'))
);
CREATE INDEX ON sensor_threshold (sensor_id);

CREATE TABLE actuator (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    equipment_id  bigint NOT NULL REFERENCES equipment (id) ON DELETE CASCADE,
    configuration jsonb NOT NULL
        CHECK (jsonb_typeof(configuration) = 'object' AND configuration ? 'command')
);
CREATE INDEX ON actuator (equipment_id);

-- ---------------------------------------------------------------------------
-- Énergie, simulation, diagnostic, exécution (exigences suivantes)
-- ---------------------------------------------------------------------------

CREATE TABLE energy_baseline (
    id                   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    location_node_id     bigint REFERENCES location_node (id) ON DELETE CASCADE,
    equipment_id         bigint REFERENCES equipment (id) ON DELETE CASCADE,
    indicator            energy_indicator NOT NULL,
    reference_value      numeric NOT NULL,
    unit                 text NOT NULL,
    period_start         timestamptz NOT NULL,
    period_end           timestamptz NOT NULL,
    reference_conditions jsonb NOT NULL DEFAULT '{}'::jsonb,
    CONSTRAINT energy_baseline_one_scope
        CHECK ((location_node_id IS NULL) <> (equipment_id IS NULL)),
    CONSTRAINT energy_baseline_unit_matches
        CHECK ((indicator = 'energie' AND unit = 'kWh')
            OR (indicator = 'puissance_moyenne' AND unit = 'kW')),
    CONSTRAINT energy_baseline_period CHECK (period_end > period_start)
);
CREATE INDEX ON energy_baseline (location_node_id);
CREATE INDEX ON energy_baseline (equipment_id);

CREATE TABLE sensor_history (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sensor_id     bigint NOT NULL REFERENCES sensor (id) ON DELETE CASCADE,
    payload_value jsonb NOT NULL,
    measured_at   timestamptz NOT NULL
);
CREATE INDEX ON sensor_history (sensor_id, measured_at);

CREATE TABLE event (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    equipment_id     bigint REFERENCES equipment (id) ON DELETE CASCADE,
    location_node_id bigint REFERENCES location_node (id) ON DELETE CASCADE,
    event_type       text NOT NULL,
    anomaly_type     text NOT NULL
        CHECK (anomaly_type IN ('energie', 'mission', 'equipement', 'capteur')),
    detected_at      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT event_has_scope
        CHECK (equipment_id IS NOT NULL OR location_node_id IS NOT NULL)
);
CREATE INDEX ON event (detected_at);

CREATE TABLE event_sensor_value (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_id      bigint NOT NULL REFERENCES event (id) ON DELETE CASCADE,
    sensor_id     bigint NOT NULL REFERENCES sensor (id) ON DELETE CASCADE,
    payload_value jsonb NOT NULL
);

CREATE TABLE system_behavior (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_id      bigint NOT NULL REFERENCES event (id) ON DELETE CASCADE,
    actuator_id   bigint NOT NULL REFERENCES actuator (id) ON DELETE CASCADE,
    command       text NOT NULL,
    command_value text,
    requested_at  timestamptz NOT NULL DEFAULT now(),
    executed_at   timestamptz,
    CONSTRAINT system_behavior_order
        CHECK (executed_at IS NULL OR executed_at >= requested_at)
);

CREATE TABLE behavior_target (
    behavior_id  bigint NOT NULL REFERENCES system_behavior (id) ON DELETE CASCADE,
    equipment_id bigint NOT NULL REFERENCES equipment (id) ON DELETE CASCADE,
    PRIMARY KEY (behavior_id, equipment_id)
);

COMMIT;
