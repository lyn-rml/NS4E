-- NS4E : entreprise virtuelle du scénario de démonstration (README).
-- Une zone, une station de pompage, trois pompes de 15 kW / 40 m³/h.
-- Deux pompes suffisent pour tenir débit >= 80 m³/h et pression >= 2 bar.

BEGIN;

WITH admin AS (
    INSERT INTO app_user (username, email, password_hash)
    VALUES ('admin.demo', 'admin@ns4e.local', 'a-remplacer')
    RETURNING id
), co AS (
    INSERT INTO company (name, address, admin_id)
    SELECT 'NS4E Demo Industries', 'Site virtuel', id FROM admin
    RETURNING id
), zone AS (
    INSERT INTO location_node (company_id, node_type, name, mission)
    SELECT id, 'zone', 'Zone industrielle Nord', 'Production et utilités' FROM co
    RETURNING id, company_id
)
INSERT INTO location_node (company_id, parent_id, node_type, name, mission)
SELECT company_id, id, 'station', 'Station de pompage', 'Pompage d''eau' FROM zone;

-- Besoins de la mission
INSERT INTO node_requirement (location_node_id, metric, operator, target_value, unit)
SELECT id, m, '>=', v, u
FROM location_node,
     (VALUES ('debit', 80, 'm³/h'), ('pression', 2, 'bar')) AS r(m, v, u)
WHERE name = 'Station de pompage';

-- Cible énergétique de la station
INSERT INTO energy_objective (location_node_id, indicator, operator, target_value, unit)
SELECT id, 'puissance_moyenne', '<=', 30, 'kW'
FROM location_node WHERE name = 'Station de pompage';

-- Trois pompes
INSERT INTO equipment (location_node_id, name, service, operating_parameters)
SELECT n.id, 'pompe-' || i, 'pompe',
       '{"puissance_nominale_kw": 15, "debit_nominal_m3h": 40, "pression_nominale_bar": 2.5}'::jsonb
FROM location_node n, generate_series(1, 3) AS i
WHERE n.name = 'Station de pompage';

-- Capteurs : puissance, débit, pression sur chaque pompe
INSERT INTO sensor (equipment_id, name, measured_quantity, unit)
SELECT e.id, e.name || '-' || s.q, s.q, s.u
FROM equipment e,
     (VALUES ('puissance_electrique', 'kW'), ('debit', 'm³/h'), ('pression', 'bar')) AS s(q, u)
WHERE e.service = 'pompe';

-- Capteur d'ambiance posé sur la station
INSERT INTO sensor (location_node_id, name, measured_quantity, unit)
SELECT id, 'station-temperature', 'temperature', '°C'
FROM location_node WHERE name = 'Station de pompage';

-- Seuils d'alerte
INSERT INTO sensor_threshold (sensor_id, operator, threshold_value, severity)
SELECT id, '>', 18, 'warning' FROM sensor WHERE measured_quantity = 'puissance_electrique'
UNION ALL
SELECT id, '<', 1.5, 'critical' FROM sensor WHERE measured_quantity = 'pression'
UNION ALL
SELECT id, '>', 40, 'warning' FROM sensor WHERE measured_quantity = 'temperature';

-- Actionneurs marche / arrêt
INSERT INTO actuator (equipment_id, configuration)
SELECT e.id, jsonb_build_object('command', c, 'payload', '{}'::jsonb, 'form', 'switch')
FROM equipment e, (VALUES ('ON'), ('OFF')) AS a(c)
WHERE e.service = 'pompe';

COMMIT;
