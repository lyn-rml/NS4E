-- =============================================================================
-- check_rules.sql: proves that the v2 schema REFUSES bad data.
--
-- Each case tries a forbidden write and expects PostgreSQL to reject it with a
-- precise error code (SQLSTATE). A case passes only if it fails for the right
-- reason: a typo that fails on a missing foreign key, for example, is a FAIL.
-- A few "control" writes must be ACCEPTED: without them, a table that refuses
-- everything would make every case pass.
--
-- Needs 01_schema.sql and 02_seed_demo1.sql. Run:
--
--     set -a; . ./.env; set +a
--     psql -v ON_ERROR_STOP=1 -f database/tests/check_rules.sql
--
-- Everything ends with ROLLBACK: the database is left exactly as it was.
-- =============================================================================

BEGIN;

-- Error codes used below:
--   23514 check_violation        a CHECK constraint said no
--   23503 foreign_key_violation  the row points to something that does not fit
--   23505 unique_violation       a duplicate
--   23P01 exclusion_violation    two periods overlap (EXCLUDE)
--   23503 is ALSO raised for a delete refused by ON DELETE RESTRICT (rows still depend on it)

-- Runs one SQL statement that must fail with the expected SQLSTATE.
-- Returns true for PASS, false for FAIL, and prints the verdict.
CREATE FUNCTION pg_temp.expect_error(label text, statement text, expected_state text)
RETURNS boolean
LANGUAGE plpgsql AS $$
BEGIN
    -- BEGIN ... EXCEPTION works like a SAVEPOINT: the failed write is undone
    -- and the transaction continues with the next case.
    BEGIN
        EXECUTE statement;
    EXCEPTION WHEN OTHERS THEN
        IF SQLSTATE = expected_state THEN
            RAISE NOTICE 'PASS  %', label;
            RETURN true;
        END IF;
        RAISE NOTICE 'FAIL  % (erreur % au lieu de % : %)', label, SQLSTATE, expected_state, SQLERRM;
        RETURN false;
    END;
    RAISE NOTICE 'FAIL  % (accepté alors qu''il devait être refusé)', label;
    RETURN false;
END;
$$;

DO $$
DECLARE
    v_admin    bigint;
    v_company  bigint;
    v_other    bigint;  -- a second company and zone, created only for the test
    v_other_zone bigint;
    v_zone     bigint;
    v_station  bigint;
    v_pump     bigint;
    v_pressure bigint;  -- the station's pressure sensor
    v_actuator bigint;
    v_event    bigint;
    test       record;
    failures   int := 0;
    total      int := 0;
BEGIN
    -- Look up the demo rows by name (never by id number).
    SELECT id, admin_id INTO v_company, v_admin FROM company WHERE name = 'NS4E Demo Industries';
    IF v_company IS NULL THEN
        RAISE EXCEPTION 'Chargez d''abord 02_seed_demo1.sql.';
    END IF;
    SELECT id INTO v_zone     FROM location_node WHERE name = 'Zone industrielle Nord';
    SELECT id INTO v_station  FROM location_node WHERE name = 'Station de pompage';
    SELECT id INTO v_pump     FROM equipment     WHERE name = 'Pompe 1';
    SELECT id INTO v_pressure FROM sensor        WHERE external_id = 'station-pression';
    SELECT id INTO v_actuator FROM actuator      WHERE external_id = 'pompe-1-relais';

    -- --- Setup: rows the cases below depend on --------------------------------
    INSERT INTO company (name, admin_id) VALUES ('Entreprise de test', v_admin) RETURNING id INTO v_other;
    INSERT INTO location_node (company_id, node_type, name) VALUES (v_other, 'zone', 'Zone test')
        RETURNING id INTO v_other_zone;
    -- A measurement, so the pressure sensor "has history".
    INSERT INTO sensor_history (sensor_id, value, payload, measured_at)
        VALUES (v_pressure, 2.4, '{"value": 2.4}', now());
    -- An anomaly and a command, so pump 1's actuator "has acted".
    INSERT INTO event (location_node_id, event_type, anomaly_type) VALUES (v_station, 'anomalie', 'energie')
        RETURNING id INTO v_event;
    INSERT INTO system_behavior (event_id, actuator_id, command, mode) VALUES (v_event, v_actuator, 'OFF', 'manuel');
    -- A baseline, for the overlap case.
    INSERT INTO energy_baseline (location_node_id, indicator, reference_value, period, period_start, period_end)
        VALUES (v_station, 'puissance_moyenne', 30, 'jour', '2026-12-01', '2026-12-10');

    -- --- Controls: these MUST be accepted ----------------------------------------
    INSERT INTO location_node (company_id, parent_id, node_type, name)
        VALUES (v_company, v_zone, 'station', 'Station de contrôle');
    -- A monthly target next to the seeded daily one: different period, allowed.
    INSERT INTO energy_objective (location_node_id, indicator, target_value, period, valid_from)
        VALUES (v_station, 'puissance_moyenne', 30, 'mois', '2026-12-15');
    -- A high AND a low warning on the same sensor: allowed.
    INSERT INTO sensor_threshold (sensor_id, operator, threshold_value, severity)
        VALUES (v_pressure, '>', 3, 'warning'), (v_pressure, '<', 2.2, 'warning');
    RAISE NOTICE 'PASS  contrôles : station valide, cible mensuelle, seuils haut et bas acceptés';

    -- --- Cases: each must be REFUSED with its error code -------------------------
    FOR test IN SELECT * FROM (VALUES
        -- Accounts and companies (changes 2, 3)
        ('e-mail en double, seules les majuscules diffèrent',
         $q$INSERT INTO app_user (username, email, password_hash) VALUES ('x', 'ADMIN@ns4e.local', 'h')$q$, '23505'),
        ('deux entreprises du même nom pour un admin',
         format($q$INSERT INTO company (name, admin_id) VALUES ('NS4E Demo Industries', %s)$q$, v_admin), '23505'),

        -- Zones and stations (changes 6 to 9)
        ('station sans zone parente',
         format($q$INSERT INTO location_node (company_id, node_type, name) VALUES (%s, 'station', 'Orpheline')$q$, v_company), '23514'),
        ('zone avec un parent',
         format($q$INSERT INTO location_node (company_id, parent_id, node_type, name) VALUES (%s, %s, 'zone', 'Z')$q$, v_company, v_zone), '23514'),
        ('type de nœud inconnu (Zone)',
         format($q$INSERT INTO location_node (company_id, node_type, name) VALUES (%s, 'Zone', 'Z')$q$, v_company), '23514'),
        ('station dans une station',
         format($q$INSERT INTO location_node (company_id, parent_id, node_type, name) VALUES (%s, %s, 'station', 'S')$q$, v_company, v_station), '23503'),
        ('station dans la zone d''une autre entreprise',
         format($q$INSERT INTO location_node (company_id, parent_id, node_type, name) VALUES (%s, %s, 'station', 'S')$q$, v_company, v_other_zone), '23503'),
        ('deux zones du même nom dans une entreprise',
         format($q$INSERT INTO location_node (company_id, node_type, name) VALUES (%s, 'zone', 'Zone industrielle Nord')$q$, v_company), '23505'),

        -- Requirements (changes 10 to 13)
        ('besoin avec l''opérateur =',
         format($q$INSERT INTO node_requirement (location_node_id, metric, operator, target_value, aggregation) VALUES (%s, 'debit', '=', 80, 'sum')$q$, v_station), '23514'),
        ('besoin sur un indicateur d''énergie (pas une mesure)',
         format($q$INSERT INTO node_requirement (location_node_id, metric, operator, target_value, aggregation) VALUES (%s, 'energie', '<=', 80, 'sum')$q$, v_station), '23503'),
        ('besoin sur une grandeur inconnue',
         format($q$INSERT INTO node_requirement (location_node_id, metric, operator, target_value, aggregation) VALUES (%s, 'humidite', '<=', 80, 'max')$q$, v_station), '23503'),
        ('agrégation inconnue (median)',
         format($q$INSERT INTO node_requirement (location_node_id, metric, operator, target_value, aggregation) VALUES (%s, 'debit', '>=', 80, 'median')$q$, v_station), '23514'),

        -- Equipment (changes 20 to 22)
        ('équipement sans puissance_electrique',
         format($q$INSERT INTO equipment (location_node_id, name, service, operating_parameters) VALUES (%s, 'X', 'pompe', '{"debit": 40}')$q$, v_station), '23514'),
        ('puissance_electrique écrite comme texte',
         format($q$INSERT INTO equipment (location_node_id, name, service, operating_parameters) VALUES (%s, 'X', 'pompe', '{"puissance_electrique": "15"}')$q$, v_station), '23514'),
        ('type d''équipement hors liste (pump)',
         format($q$INSERT INTO equipment (location_node_id, name, service, operating_parameters) VALUES (%s, 'X', 'pump', '{"puissance_electrique": 15}')$q$, v_station), '23514'),
        ('deux Pompe 1 dans la station',
         format($q$INSERT INTO equipment (location_node_id, name, service, operating_parameters) VALUES (%s, 'Pompe 1', 'pompe', '{"puissance_electrique": 15}')$q$, v_station), '23505'),

        -- Energy targets and baselines (changes 15 to 19, 33 to 35)
        ('cible sur un nœud ET une machine',
         format($q$INSERT INTO energy_objective (location_node_id, equipment_id, indicator, target_value, period, valid_from) VALUES (%s, %s, 'energie', 1, 'jour', now())$q$, v_station, v_pump), '23514'),
        ('cible sur une mesure (debit) au lieu d''un indicateur',
         format($q$INSERT INTO energy_objective (location_node_id, indicator, target_value, period, valid_from) VALUES (%s, 'debit', 1, 'jour', now())$q$, v_station), '23503'),
        ('cible qui chevauche la cible journalière de la station',
         format($q$INSERT INTO energy_objective (location_node_id, indicator, target_value, period, valid_from) VALUES (%s, 'puissance_moyenne', 25, 'jour', '2027-01-01')$q$, v_station), '23P01'),
        ('cible qui finit avant de commencer',
         format($q$INSERT INTO energy_objective (location_node_id, indicator, target_value, period, valid_from, valid_until) VALUES (%s, 'energie', 1, 'jour', '2027-01-02', '2027-01-01')$q$, v_station), '23514'),
        ('référence qui chevauche une autre référence',
         format($q$INSERT INTO energy_baseline (location_node_id, indicator, reference_value, period, period_start, period_end) VALUES (%s, 'puissance_moyenne', 31, 'jour', '2026-12-05', '2026-12-12')$q$, v_station), '23P01'),

        -- Sensors and thresholds (changes 23 to 28)
        ('capteur périodique sans intervalle',
         format($q$INSERT INTO sensor (equipment_id, name, external_id, measured_quantity, behavior) VALUES (%s, 'C', 'c-1', 'debit', 'periodique')$q$, v_pump), '23514'),
        ('capteur événementiel avec un intervalle',
         format($q$INSERT INTO sensor (equipment_id, name, external_id, measured_quantity, behavior, sampling_interval_s) VALUES (%s, 'C', 'c-2', 'debit', 'evenementiel', 5)$q$, v_pump), '23514'),
        ('"degrade" n''est plus un comportement',
         format($q$INSERT INTO sensor (equipment_id, name, external_id, measured_quantity, behavior) VALUES (%s, 'C', 'c-3', 'debit', 'degrade')$q$, v_pump), '23514'),
        ('capteur posé à deux endroits',
         format($q$INSERT INTO sensor (location_node_id, equipment_id, name, external_id, measured_quantity, behavior, sampling_interval_s) VALUES (%s, %s, 'C', 'c-4', 'debit', 'periodique', 5)$q$, v_station, v_pump), '23514'),
        ('external_id de capteur en double',
         format($q$INSERT INTO sensor (equipment_id, name, external_id, measured_quantity, behavior, sampling_interval_s) VALUES (%s, 'C', 'pompe-1-debit', 'debit', 'periodique', 5)$q$, v_pump), '23505'),
        ('seuil avec l''opérateur =',
         format($q$INSERT INTO sensor_threshold (sensor_id, operator, threshold_value, severity) VALUES (%s, '=', 2, 'info')$q$, v_pressure), '23514'),
        ('deuxième seuil "critical <" sur le même capteur',
         format($q$INSERT INTO sensor_threshold (sensor_id, operator, threshold_value, severity) VALUES (%s, '<', 1.5, 'critical')$q$, v_pressure), '23505'),

        -- Actuators (changes 30 to 32)
        ('commandes d''actionneur qui ne sont pas une liste',
         format($q$INSERT INTO actuator (equipment_id, name, external_id, configuration) VALUES (%s, 'R', 'r-1', '{"commands": "ON"}')$q$, v_pump), '23514'),
        ('actionneur sans liste de commandes',
         format($q$INSERT INTO actuator (equipment_id, name, external_id, configuration) VALUES (%s, 'R', 'r-2', '{}')$q$, v_pump), '23514'),

        -- Events (changes 38, 39)
        ('alerte de seuil avec un type d''anomalie',
         format($q$INSERT INTO event (location_node_id, event_type, anomaly_type) VALUES (%s, 'alerte_seuil', 'energie')$q$, v_station), '23514'),
        ('événement sur un nœud ET une machine',
         format($q$INSERT INTO event (location_node_id, equipment_id, event_type, anomaly_type) VALUES (%s, %s, 'anomalie', 'energie')$q$, v_station, v_pump), '23514'),

        -- Deletes refused (RESTRICT)
        ('supprimer une entreprise qui a des zones',
         format($q$DELETE FROM company WHERE id = %s$q$, v_company), '23503'),
        ('supprimer une zone qui a des stations',
         format($q$DELETE FROM location_node WHERE id = %s$q$, v_zone), '23503'),
        ('supprimer une station qui a des équipements',
         format($q$DELETE FROM location_node WHERE id = %s$q$, v_station), '23503'),
        ('supprimer un capteur qui a un historique',
         format($q$DELETE FROM sensor WHERE id = %s$q$, v_pressure), '23503'),
        ('supprimer un actionneur qui a déjà agi',
         format($q$DELETE FROM actuator WHERE id = %s$q$, v_actuator), '23503')
    ) AS cases (label, statement, expected) LOOP
        total := total + 1;
        IF NOT pg_temp.expect_error(test.label, test.statement, test.expected) THEN
            failures := failures + 1;
        END IF;
    END LOOP;

    IF failures > 0 THEN
        -- An exception makes psql exit with an error code: usable in CI later.
        RAISE EXCEPTION '% cas en échec sur %.', failures, total;
    END IF;
    RAISE NOTICE 'Tous les cas passent (% cas).', total;
END;
$$;

-- Undo everything this test wrote.
ROLLBACK;
