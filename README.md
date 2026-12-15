# NS4E

Neuro-Symbolic for Energy Efficiency. Projet ENSTA Bretagne, 2026-2027.

NS4E est une plateforme de diagnostic et d'optimisation énergétique. Elle surveille une entreprise industrielle virtuelle, détecte les surconsommations et les pannes, et propose des actions qui baissent la consommation sans rompre la mission de la zone ou de la station.

Les mesures deviennent des décisions explicables. Une détection neuronale signale l'écart. Des règles et des contraintes disent si une action est autorisée.

## Ce que le système fait

L'administrateur décrit son entreprise : zones, stations, équipements, capteurs, actionneurs, mission, besoins et cibles d'énergie.

Un simulateur produit les mesures. Il peut aussi injecter un fonctionnement anormal ou dégradé.

Les agents relèvent quatre sortes d'écarts :

- **Énergie.** La consommation dépasse la référence ou la cible.
- **Mission.** Un besoin opérationnel n'est plus tenu.
- **Équipement.** Le comportement s'écarte du fonctionnement attendu, signe possible d'une panne.
- **Capteur.** La mesure est incohérente, manquante ou dégradée.

Une commande part vers un actionneur seulement si les besoins de la mission restent tenus. La supervision compare ensuite le résultat à la référence.

Le cycle est celui du management de l'énergie : définir la cible et la référence, appliquer une action, mesurer, corriger. Il s'inspire de l'ISO 50001 et de l'ISO 50002-1.

## Scénario de démonstration

Une zone industrielle contient une station de pompage. Sa mission est le pompage d'eau. Trois pompes ont chacune une puissance, un débit, une pression et un actionneur marche / arrêt. Les besoins sont un débit minimal et une pression minimale.

Si les trois pompes tournent alors que deux suffisent, le système propose d'arrêter la troisième, puis vérifie que le débit et la pression tiennent toujours.

Ce scénario valide la chaîne de bout en bout. La même chaîne vaut pour d'autres équipements. Le type de machine est une donnée de configuration (`service`), pas un cas à part dans le code.

## Architecture

| Composant | Rôle |
| --- | --- |
| Angular | Configuration, visualisation, simulation |
| FastAPI | API et règles métier |
| PostgreSQL | Configurations, mesures, décisions |
| Simulateur Java | Mesures virtuelles et anomalies injectées |
| MQTT | Mesures et commandes entre le simulateur et les agents |

Six agents se suivent : perception, diagnostic neuronal, raisonnement symbolique, optimisation, exécution, supervision. La supervision renvoie vers la perception.

MQTT porte les mesures des capteurs et les commandes des actionneurs. Kafka et LangGraph restent des pistes ouvertes.

## Données

Le modèle est dans [Database.md](Database.md). Quinze tables.

Une entreprise a un administrateur. Une zone contient des stations. Chaque zone ou station peut avoir une mission. Les équipements, les capteurs, les besoins et les cibles d'énergie s'y rattachent. Un capteur est posé sur une zone, une station ou un équipement. Un actionneur est porté par un équipement.

| Concept | Rôle | Exemple |
| --- | --- | --- |
| `NODE_REQUIREMENT` | Besoin de la mission | débit >= 80 m³/h |
| `SENSOR_THRESHOLD` | Seuil d'alerte d'un capteur | température > 85 °C |
| `ENERGY_OBJECTIVE` | Cible de consommation | puissance moyenne <= 30 kW |
| `ENERGY_BASELINE` | Référence sur une période | 42 kW |

La cible et la référence sont une consommation simple : énergie en kWh, ou puissance moyenne en kW. Le même indicateur est écrit des deux côtés.

## État

Les objectifs de la fiche sujet sont recadrés autour du simulateur virtuel dans [OBJECTIFS.md](OBJECTIFS.md). Il remplace la maquette Arduino prévue à l'origine.

Étape 1 faite : le schéma PostgreSQL est dans [db/schema.sql](db/schema.sql), avec le jeu de démonstration de la station de pompage ([db/seed_demo.sql](db/seed_demo.sql)) et des tests de contraintes. Lancer `db/tests/run.sh` (PostgreSQL 14 ou plus, variables `PG*` pour la connexion).

Suite : configuration web (FastAPI + Angular), puis le simulateur Java et l'agent de perception. Les données accumulées serviront ensuite au diagnostic.
