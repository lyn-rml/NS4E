#!/usr/bin/env bash
# Crée une base jetable, charge le schéma et la démo, lance les tests.
# Usage : db/tests/run.sh   (variables PG* standard pour la connexion)
set -euo pipefail
cd "$(dirname "$0")/.."
DB="${NS4E_TEST_DB:-ns4e_test}"
dropdb --if-exists "$DB"
createdb "$DB"
psql -q -v ON_ERROR_STOP=1 -d "$DB" -f schema.sql
psql -q -v ON_ERROR_STOP=1 -d "$DB" -f seed_demo.sql
psql -q -v ON_ERROR_STOP=1 -d "$DB" -c "
  SELECT n.name AS noeud, count(DISTINCT e.id) AS equipements, count(s.id) AS capteurs
  FROM location_node n
  LEFT JOIN equipment e ON e.location_node_id = n.id
  LEFT JOIN sensor s ON s.equipment_id = e.id OR s.location_node_id = n.id
  GROUP BY n.name ORDER BY n.name;"
psql -q -v ON_ERROR_STOP=1 -d "$DB" -f tests/constraints.sql
