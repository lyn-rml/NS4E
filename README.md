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

La démo 1, « Une pompe de trop », est détaillée dans [Demo_1_Une_pompe_de_trop.md](docs/Demo_1_Une_pompe_de_trop.md).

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
| LangGraph | Orchestration des agents : graphe d'états qui enchaîne les étapes (Python) |

Six agents se suivent : perception, diagnostic neuronal, raisonnement symbolique, optimisation, exécution, supervision. La supervision renvoie vers la perception.

MQTT porte les mesures des capteurs et les commandes des actionneurs. Kafka reste une piste ouverte.

## Données

Le modèle est dans [Database.md](docs/Database.md) (version 2) : 17 tables, soit les 15 tables métier, la table de référence `measured_quantity` (grandeurs et unités, en un seul endroit) et `login_code` (connexion par code e-mail). Les 45 changements de la revue table par table sont dans [database-changes.md](docs/database-changes.md).

Une entreprise a un administrateur. Une zone contient des stations. Chaque zone ou station peut avoir une mission. Les équipements, les capteurs, les besoins et les cibles d'énergie s'y rattachent. Un capteur est posé sur une zone, une station ou un équipement. Un actionneur est porté par un équipement.

| Concept | Rôle | Exemple |
| --- | --- | --- |
| `NODE_REQUIREMENT` | Besoin de la mission | débit >= 80 m3/h, somme des pompes |
| `SENSOR_THRESHOLD` | Seuil d'alerte d'un capteur | température > 85 °C |
| `ENERGY_OBJECTIVE` | Cible de consommation | puissance moyenne <= 30 kW, par jour |
| `ENERGY_BASELINE` | Référence sur une période | 30 kW |

La cible et la référence sont une consommation simple : énergie en kWh, ou puissance moyenne en kW, par période (jour, semaine, mois, an). Elles se comparent quand l'indicateur, la période et le périmètre sont les mêmes.

## État

Le modèle conceptuel est écrit dans `docs/Database.md`. Le schéma PostgreSQL et les données de la démo 1 sont en place (`database/`). L'API FastAPI (`backend/`) gère la connexion par code e-mail, la configuration (US-01 à US-09, US-14) et la lecture des mesures et des événements. Le simulateur Java (`simulator/`) et le service de perception (`backend/app/perception/`) font tourner la démo 1 jusqu'à la fenêtre de signal.

- [docs/Avancement.md](docs/Avancement.md) : les étapes réalisées, pourquoi et comment, et la suite.
- [docs/API.md](docs/API.md) : toutes les routes de l'API et les échanges MQTT qui fonctionnent aujourd'hui.

Ordre retenu : figer le schéma PostgreSQL, construire la configuration web, puis le simulateur Java et l'agent de perception. Les données accumulées serviront ensuite au diagnostic.

## Décisions de projet

- **Projet individuel** : 1 élève.
- **Pas de maquette physique.** Faute de matériel (cartes Arduino, capteurs, actionneurs), le prototype est un simulateur virtuel en Java. C'est un écart au livrable (ii) de la Fiche, décidé par l'élève. Les capteurs sont simulés, ce que l'Objectif 5 de la Fiche permet (« simulés ou réels »).
- **Référence énergétique (EnB) : 30 kW.** Elle est calculée sur la phase de référence de la démo, comme ISO 50001 le demande (période et conditions définies), et non saisie à la main.
- **Outil d'agents : LangGraph** (Python).

## Lancer la base

PostgreSQL 17 tourne en local, sur le port 5432.

**1. Réglages.** Copier le modèle, puis choisir les mots de passe :

```bash
cp .env.example .env      # .env n'est jamais commité
```

**2. Utilisateur et base** (une seule fois, avec le compte administrateur `postgres`) :

```bash
set -a; . ./.env; set +a
sudo -u postgres psql -v pw="$PGPASSWORD" <<'SQL'
CREATE ROLE ns4e LOGIN PASSWORD :'pw';
CREATE DATABASE ns4e OWNER ns4e;
SQL
```

**3. Schéma (17 tables), puis données de la démo 1** :

```bash
set -a; . ./.env; set +a
psql -v ON_ERROR_STOP=1 -f database/init/01_schema.sql
psql -v ON_ERROR_STOP=1 -v admin_password="$NS4E_ADMIN_PASSWORD" -f database/init/02_seed_demo1.sql
```

Le schéma active l'extension `btree_gist` (fournie avec PostgreSQL, « trusted » : le propriétaire de la base peut l'activer). Elle sert aux contraintes « pas de chevauchement » des cibles et des références.

Le seed refuse de tourner deux fois. Le compte de démo est `admin@ns4e.local`, avec le mot de passe `NS4E_ADMIN_PASSWORD` du `.env`.

**4. Tests des règles** : chaque cas essaie une écriture interdite et doit afficher `PASS`. Le script finit par `ROLLBACK`, la base reste inchangée.

```bash
psql -v ON_ERROR_STOP=1 -f database/tests/check_rules.sql
```

**Repartir de zéro.** Ces commandes effacent toutes les données de la base `ns4e` (l'utilisateur `ns4e` est gardé). Ne les lancer que volontairement, puis reprendre à l'étape 3 :

```bash
sudo -u postgres psql -c "DROP DATABASE ns4e;" -c "CREATE DATABASE ns4e OWNER ns4e;"
```

## Lancer les services Docker (MQTT et e-mail)

Mosquitto (broker MQTT, port 1883) et Mailpit (boîte e-mail de développement, http://localhost:8025) tournent en Docker. Tous les ports sont ouverts sur `127.0.0.1` seulement.

```bash
bash mqtt/create-passwords.sh   # une fois, puis après chaque changement de mot de passe MQTT dans .env
docker compose up -d            # démarre Mosquitto et Mailpit
docker compose ps               # mosquitto doit être "healthy"
bash mqtt/tests/check_broker.sh # droits du broker : chaque ligne doit afficher PASS
```

Le script de mots de passe lit les comptes MQTT du `.env` et écrit leurs empreintes dans `mqtt/passwd` (jamais commité). Les règles des topics et des comptes sont dans [la démo 1](docs/Demo_1_Une_pompe_de_trop.md#mqtt).

## Lancer l'API

Python 3.13. Installation, une seule fois :

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Avec les services Docker démarrés (pour Mailpit) :

```bash
cd backend && .venv/bin/uvicorn app.main:app --reload   # API : http://localhost:8000/docs
```

Connexion : `POST /api/v1/auth/login` avec l'e-mail et le mot de passe. Le code à 6 chiffres arrive dans Mailpit. `POST /api/v1/auth/verify` donne le jeton, à envoyer ensuite dans l'en-tête `Authorization: Bearer <jeton>`. Sur `/docs`, le bouton **Authorize** accepte ce jeton.

Tests (base locale nécessaire ; chaque test est annulé à la fin, les données de démo ne changent pas) :

```bash
cd backend && .venv/bin/pytest -q
```

## Lancer la perception

La perception écoute les mesures MQTT (compte `ns4e-backend`), les écrit dans `sensor_history`, et construit toutes les 30 s la fenêtre de signal de chaque nœud. C'est un programme à part, à côté de l'API. Il faut que les services Docker tournent :

```bash
cd backend && .venv/bin/python -m app.perception    # Ctrl+C pour arrêter (les dernières mesures sont écrites)
```

Une ligne par fenêtre, par exemple :

```
Fenêtre 10:00:00 → 10:00:30 | Station de pompage : debit 80.12 m3/h, pression 2.41 bar, puissance_electrique 30.05 kW, 0 trou
```

Les « trous » comptent les cases de 5 s sans mesure : un capteur qui se tait se voit tout de suite. Une ligne de bilan par minute donne le nombre de mesures écrites, refusées et perdues.

## Lancer le simulateur

Java 21 et Maven. Le simulateur remplace la maquette physique : il charge la station depuis l'API (avec la clé de service `NS4E_SIMULATOR_API_KEY` du `.env`), publie les 7 capteurs toutes les 5 s sur MQTT, et obéit aux commandes ON / OFF.

```bash
cd simulator
mvn package                                         # tests JUnit, puis target/simulator.jar
java -jar target/simulator.jar --node 2 --summary   # vérifie ce qui sera simulé
java -jar target/simulator.jar --node 2             # démo 1 ; Ctrl+C pour arrêter
```

Il faut l'API et les services Docker démarrés. `--node` est l'id de la station (2 pour la démo). Options : `--seed 42` rejoue exactement les mêmes valeurs ; `--scenario fichier.json` remplace le scénario par défaut.

Scénario de la démo 1 (`simulator/src/main/resources/scenarios/demo1.json`) : pompes 1 et 2 en marche, pompe 3 à l'arrêt, puis la pompe 3 démarre à **t = 4 min**. Les 4 premières minutes servent de phase de référence (EnB = 30 kW).

Voir les mesures passer (compte MQTT du backend) :

```bash
set -a; . ./.env; set +a
# "-e U -e P" passes the values by name: the password never appears on a command line.
U="$MQTT_BACKEND_USER" P="$MQTT_BACKEND_PASSWORD" docker compose exec -e U -e P mosquitto \
  sh -c 'mosquitto_sub -u "$U" -P "$P" -t "ns4e/+/+/+/+/+/data" -t "ns4e/+/+/+/+/+/ack" -v'
```
