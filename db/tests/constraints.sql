-- Vérifie que les règles de Database.md sont refusées par PostgreSQL.
-- À lancer après schema.sql et seed_demo.sql. Chaque cas doit échouer.
\set ON_ERROR_STOP on

CREATE OR REPLACE FUNCTION pg_temp.must_fail(label text, stmt text) RETURNS void AS $$
BEGIN
    BEGIN
        EXECUTE stmt;
    EXCEPTION WHEN integrity_constraint_violation OR check_violation THEN
        RAISE NOTICE 'ok   %', label;
        RETURN;
    END;
    RAISE EXCEPTION 'FAIL % : accepté alors qu''il devait être refusé', label;
END $$ LANGUAGE plpgsql;

SELECT pg_temp.must_fail('zone avec parent', $$
    INSERT INTO location_node (company_id, parent_id, node_type, name)
    SELECT company_id, id, 'zone', 'x' FROM location_node WHERE node_type = 'zone' LIMIT 1 $$);

SELECT pg_temp.must_fail('station sans parent', $$
    INSERT INTO location_node (company_id, node_type, name)
    SELECT id, 'station', 'x' FROM company LIMIT 1 $$);

SELECT pg_temp.must_fail('station sous une station', $$
    INSERT INTO location_node (company_id, parent_id, node_type, name)
    SELECT company_id, id, 'station', 'x' FROM location_node WHERE node_type = 'station' LIMIT 1 $$);

SELECT pg_temp.must_fail('station sous une zone d''une autre entreprise', $$
    WITH c AS (INSERT INTO company (name, admin_id) SELECT 'Autre', id FROM app_user LIMIT 1 RETURNING id)
    INSERT INTO location_node (company_id, parent_id, node_type, name)
    SELECT c.id, z.id, 'station', 'x' FROM c, location_node z WHERE z.node_type = 'zone' LIMIT 1 $$);

SELECT pg_temp.must_fail('zone avec stations transformée en station', $$
    UPDATE location_node SET node_type = 'station',
        parent_id = (SELECT id FROM location_node WHERE node_type = 'zone' LIMIT 1)
    WHERE node_type = 'zone' $$);

SELECT pg_temp.must_fail('capteur sans support', $$
    INSERT INTO sensor (name, measured_quantity, unit) VALUES ('x', 'debit', 'm³/h') $$);

SELECT pg_temp.must_fail('capteur sur nœud et équipement', $$
    INSERT INTO sensor (location_node_id, equipment_id, name, measured_quantity, unit)
    SELECT e.location_node_id, e.id, 'x', 'debit', 'm³/h' FROM equipment e LIMIT 1 $$);

SELECT pg_temp.must_fail('grandeur inconnue', $$
    INSERT INTO sensor (location_node_id, name, measured_quantity, unit)
    SELECT id, 'x', 'humidite', '%' FROM location_node LIMIT 1 $$);

SELECT pg_temp.must_fail('opérateur inconnu', $$
    INSERT INTO node_requirement (location_node_id, metric, operator, target_value, unit)
    SELECT id, 'debit', '!=', 1, 'm³/h' FROM location_node LIMIT 1 $$);

SELECT pg_temp.must_fail('cible sur deux périmètres', $$
    INSERT INTO energy_objective (location_node_id, equipment_id, indicator, operator, target_value, unit)
    SELECT e.location_node_id, e.id, 'energie', '<=', 1, 'kWh' FROM equipment e LIMIT 1 $$);

SELECT pg_temp.must_fail('cible avec unité incohérente', $$
    INSERT INTO energy_objective (location_node_id, indicator, operator, target_value, unit)
    SELECT id, 'puissance_moyenne', '<=', 1, 'kWh' FROM location_node LIMIT 1 $$);

SELECT pg_temp.must_fail('sévérité inconnue', $$
    INSERT INTO sensor_threshold (sensor_id, operator, threshold_value, severity)
    SELECT id, '>', 1, 'urgent' FROM sensor LIMIT 1 $$);

SELECT pg_temp.must_fail('anomalie inconnue', $$
    INSERT INTO event (location_node_id, event_type, anomaly_type)
    SELECT id, 'x', 'reseau' FROM location_node LIMIT 1 $$);

SELECT pg_temp.must_fail('actionneur sans commande', $$
    INSERT INTO actuator (equipment_id, configuration) SELECT id, '{}' FROM equipment LIMIT 1 $$);

SELECT 'toutes les contraintes tiennent' AS resultat;
