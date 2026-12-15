-- =============================================================================
-- 02_seed_demo1.sql: data for Démo 1, "Une pompe de trop".
--
-- Loads one company with one pumping station:
--   3 pumps (15 kW, 40 m³/h each), 7 sensors, 3 ON/OFF actuators,
--   2 mission requirements (debit >= 80 m³/h, pression >= 2 bar)
--   and the energy target (puissance moyenne <= 30 kW).
-- The energy baseline (EnB) is NOT loaded: it is computed from measurements
-- in Démo step 7, as ISO 50001 requires.
--
-- Run it after 01_schema.sql. The admin password comes from .env, so it is
-- never written in this file:
--
--     set -a; . ./.env; set +a
--     psql -v ON_ERROR_STOP=1 -v admin_password="$NS4E_ADMIN_PASSWORD" \
--          -f database/init/02_seed_demo1.sql
--
-- Safe to run twice: if the demo company already exists, the script stops
-- and nothing is duplicated.
-- =============================================================================

-- Stop early, with a clear message, if the password variable was not given.
\if :{?admin_password}
\else
    \echo 'ERREUR : lancez psql avec -v admin_password="$NS4E_ADMIN_PASSWORD" (voir .env).'
    \quit
\endif

BEGIN;

-- pgcrypto gives crypt() and gen_salt(): bcrypt password hashing inside PostgreSQL.
-- It is a "trusted" extension, so the database owner may enable it.
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- A DO block cannot read psql variables (:'name') directly, so the password is
-- handed over through a setting that only lives until the end of this transaction.
-- "IS NOT NULL" makes psql print only true/false, never the password itself.
SELECT set_config('ns4e.admin_password', :'admin_password', true) IS NOT NULL AS mot_de_passe_recu;

-- A DO block is an anonymous PL/pgSQL program: it lets us keep the ids that
-- PostgreSQL generates (RETURNING ... INTO) instead of guessing numbers.
DO $$
DECLARE
    admin_password text := current_setting('ns4e.admin_password');
    v_admin   bigint;
    v_company bigint;
    v_zone    bigint;
    v_station bigint;
    v_pump    bigint;
    v_sensor  bigint;
    pump_no   int;
BEGIN
    -- Guard: never load the demo twice.
    IF EXISTS (SELECT 1 FROM company WHERE name = 'NS4E Demo Industries') THEN
        RAISE EXCEPTION 'La démo 1 est déjà chargée (entreprise "NS4E Demo Industries" trouvée).';
    END IF;

    -- Same rule as the sign-up screen of the mockups: 12 characters minimum.
    IF length(admin_password) < 12 THEN
        RAISE EXCEPTION 'Le mot de passe admin doit faire au moins 12 caractères.';
    END IF;

    -- 1. Administrator account. gen_salt('bf') = bcrypt; the plain password is never stored.
    INSERT INTO app_user (username, email, password_hash)
    VALUES ('admin', 'admin@ns4e.local', crypt(admin_password, gen_salt('bf')))
    RETURNING id INTO v_admin;

    -- 2. Company, zone and station (names from the mockups).
    INSERT INTO company (name, admin_id)
    VALUES ('NS4E Demo Industries', v_admin)
    RETURNING id INTO v_company;

    INSERT INTO location_node (company_id, parent_id, node_type, name, mission)
    VALUES (v_company, NULL, 'zone', 'Zone industrielle Nord', 'production et utilités')
    RETURNING id INTO v_zone;

    INSERT INTO location_node (company_id, parent_id, node_type, name, mission)
    VALUES (v_company, v_zone, 'station', 'Station de pompage', 'pompage d''eau')
    RETURNING id INTO v_station;

    -- 3. Three identical pumps, each with 2 sensors and 1 actuator.
    FOR pump_no IN 1..3 LOOP
        -- Keys are quantity codes; values are in their unit (measured_quantity):
        -- 15 kW, 40 m3/h, 2.5 bar (change 22).
        INSERT INTO equipment (location_node_id, name, service, operating_parameters)
        VALUES (v_station, 'Pompe ' || pump_no, 'pompe',
                '{"puissance_electrique": 15, "debit": 40, "pression": 2.5}')
        RETURNING id INTO v_pump;

        -- Sensors on the pump: power and flow, one message every 5 s.
        -- external_id: the name the simulator knows the sensor by (change 24).
        INSERT INTO sensor (equipment_id, name, external_id, measured_quantity, behavior, sampling_interval_s)
        VALUES (v_pump, 'Puissance pompe ' || pump_no, 'pompe-' || pump_no || '-puissance',
                'puissance_electrique', 'periodique', 5),
               (v_pump, 'Débit pompe ' || pump_no, 'pompe-' || pump_no || '-debit',
                'debit', 'periodique', 5);

        -- ON/OFF relay: a LIST of commands (change 32). The agents need OFF,
        -- the simulator scenario needs ON; "form" is the control shown in the interface.
        INSERT INTO actuator (equipment_id, name, external_id, configuration)
        VALUES (v_pump, 'Relais pompe ' || pump_no, 'pompe-' || pump_no || '-relais',
                '{"commands": [{"command": "ON", "form": "button"}, {"command": "OFF", "form": "button"}]}');
    END LOOP;

    -- 4. Station pressure sensor (the 7th sensor) and its alert threshold.
    -- The threshold raises the alert; the requirement below judges the mission.
    -- They share the number 2, each on its own side (see Database.md).
    INSERT INTO sensor (location_node_id, name, external_id, measured_quantity, behavior, sampling_interval_s)
    VALUES (v_station, 'Pression station', 'station-pression', 'pression', 'periodique', 5)
    RETURNING id INTO v_sensor;

    INSERT INTO sensor_threshold (sensor_id, operator, threshold_value, severity)
    VALUES (v_sensor, '<', 2, 'critical');

    -- 5. Mission requirements of the station (units come from measured_quantity).
    -- aggregation (change 13): the flow is the SUM of the pumps' flows; for the
    -- pressure, the lowest reading decides (MIN).
    INSERT INTO node_requirement (location_node_id, metric, operator, target_value, aggregation)
    VALUES (v_station, 'debit',    '>=', 80, 'sum'),
           (v_station, 'pression', '>=', 2,  'min');

    -- 6. Energy target (ISO 50001): average power of the station <= 30 kW
    -- (always "at most", change 17), measured per day (change 18), open-ended.
    INSERT INTO energy_objective (location_node_id, indicator, target_value, period, valid_from)
    VALUES (v_station, 'puissance_moyenne', 30, 'jour', '2026-12-15 00:00:00+01');

    RAISE NOTICE 'Démo 1 chargée : entreprise %, station %.', v_company, v_station;
END;
$$;

COMMIT;
