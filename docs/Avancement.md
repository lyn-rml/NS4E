# NS4E — Avancement du projet (au 15 décembre 2026)

Ce document explique ce qui a été construit jusqu'ici. Pour chaque étape, il dit pourquoi on l'a faite, ce qu'elle contient, les décisions prises et comment vérifier que ça marche. Le fil conducteur est la **démo 1, « Une pompe de trop »** ([Demo_1_Une_pompe_de_trop.md](Demo_1_Une_pompe_de_trop.md)) : une station de pompage a 3 pompes alors que 2 suffisent. Les agents doivent détecter la surconsommation, trouver la pompe en trop, vérifier que la mission tient sans elle, puis l'arrêter.

## Vue d'ensemble

| Étape de la démo | Contenu | État |
| --- | --- | --- |
| 0. Cadrage | Fiche, user stories, décisions de projet | ✅ |
| 1. Base de données | Schéma PostgreSQL, données de la démo, tests des règles | ✅ (puis v2) |
| 2. Backend FastAPI | Connexion par code e-mail, configuration, lectures | ✅ |
| 3. Interface Angular | Écrans de la maquette | ⏳ à faire |
| 4. Mosquitto | Broker MQTT sécurisé (Docker), convention de topics | ✅ |
| 5. Simulateur Java | Les 3 pompes, capteurs, commandes, scénario « pompe 3 à 4 min » | ✅ |
| — Base v2 | Les 45 changements de la revue table par table | ✅ |
| 6. Perception | MQTT → `sensor_history`, fenêtre de signal de 30 s | ✅ |
| 7. Référence EnB | Puissance moyenne des 4 premières minutes → 30 kW | ⏳ suivante |
| 8 à 11 | Agents LangGraph, exécution, supervision, répétition | ⏳ |

**Tests automatiques aujourd'hui :**

| Partie | Tests |
| --- | --- |
| Règles de la base (`database/tests/check_rules.sql`) | 37 cas |
| Backend (`cd backend && .venv/bin/pytest -q`) | 66 tests |
| Simulateur (`cd simulator && mvn package`) | 31 tests |
| Broker (`bash mqtt/tests/check_broker.sh`) | 8 cas |

```
 Simulateur Java ──mesures (MQTT)──> Mosquitto ──> Perception ──> PostgreSQL <── API FastAPI <── (Angular, à venir)
        ▲                               │                              │
        └──────commandes / accusés──────┘                     fenêtre de 30 s ──> (agents LangGraph, à venir)
```

---

## 0. Cadrage

**Pourquoi.** La Fiche du sujet est la source de vérité : on la lit avant chaque fonctionnalité. Quelques points devaient être tranchés avant d'écrire du code.

**Décisions de projet** (aussi dans le [README](../README.md)) :

- **Projet individuel** : 1 élève. La Fiche dit à la fois « les deux élèves » et « nombre d'élèves visé : 1 ».
- **Pas de maquette physique.** Le matériel manque (cartes Arduino, capteurs, actionneurs), donc le prototype est un **simulateur virtuel en Java**. C'est un écart au livrable (ii) de la Fiche, décidé par l'élève. L'Objectif 5 accepte des capteurs « simulés ou réels ».
- **Référence énergétique EnB = 30 kW.** Elle est **calculée** sur la phase de référence (ISO 50001), jamais saisie à la main.
- **Outil d'agents : LangGraph** (Python).
- **Durée de la phase de référence : 4 minutes** (au lieu de 10), pour une démo plus courte.
- **User stories.** L'Epic 9 (US-51 à US-57) a été ajoutée à partir de la Fiche : méthodologie générique, clusterisation, solveur, audit ISO 50002-1.

---

## 1. Base de données

**Pourquoi.** Tout le reste lit ou écrit dans la base : l'API, le simulateur (via l'API), la perception et les agents.

**Ce qui a été fait.**

- **Schéma.** PostgreSQL 17 tourne **en local** (port 5432), avec un utilisateur `ns4e` sans droits d'administration. Le schéma est dans `database/init/01_schema.sql`.
- **Données de la démo.** `02_seed_demo1.sql` charge :
  - l'entreprise « NS4E Demo Industries » et la « Zone industrielle Nord » ;
  - la « Station de pompage » : 3 pompes de 15 kW et 40 m3/h, 7 capteurs, 3 relais ;
  - les besoins débit ≥ 80 et pression ≥ 2, et la cible ≤ 30 kW.
- **Règles prouvées.** `database/tests/check_rules.sql` essaie des écritures interdites et vérifie que la base les refuse, chacune avec le bon code d'erreur.

**Décisions.**

- La table `USER` s'appelle `app_user`, car `user` est un mot réservé de SQL.
- Le mot de passe de l'admin de démo n'est jamais écrit dans un fichier : il est haché (bcrypt) à partir du `.env`.
- Le seed refuse de tourner deux fois.

**À retenir.** Une règle n'existe vraiment que si la base l'impose, et un test prouve qu'elle **refuse** ce qui est interdit.

---

## 2. Backend FastAPI

**Pourquoi.** C'est la porte d'entrée unique vers les données : l'interface, le simulateur et, plus tard, les agents passent par elle.

**Ce qui a été fait** (`backend/`) :

- **Connexion en deux étapes,** comme sur les maquettes 1 à 3 : mot de passe, puis code à 6 chiffres envoyé par e-mail. Mailpit, une boîte e-mail de développement, attrape ces e-mails. Le code est valable 10 minutes, avec 5 essais ; seule son empreinte est stockée.
- **CRUD de la configuration** (US-01 à US-09, US-14) : entreprises, zones et stations, besoins, équipements, capteurs, seuils, actionneurs, cibles d'énergie.
- **Lectures :**
  - arbre du bâtiment ;
  - configuration complète d'un nœud ;
  - historique des mesures ;
  - événements.
- **Sécurité :**
  - un administrateur ne voit que ses entreprises (404 sinon) ;
  - un mauvais e-mail et un mauvais mot de passe donnent la même réponse ;
  - les erreurs de la base deviennent des réponses claires (422, 409).

La liste complète des routes est dans [API.md](API.md).

**Décisions.**

- SQLAlchemy décrit les tables, mais **les fichiers SQL restent la seule source du schéma**. Un test vérifie que les deux ne divergent pas.
- Chaque test tourne dans une transaction annulée à la fin : les données de démo ne changent jamais.

**À retenir.**

- L'injection de dépendances (`Depends`) permet de remplacer la base ou l'envoi d'e-mails par des faux dans les tests.
- Ne jamais dire à un attaquant ce qui existe.

---

## 4. Mosquitto (broker MQTT)

**Pourquoi.** Les mesures et les commandes circulent entre le simulateur et le backend par MQTT. C'est le protocole choisi dans la Fiche pour relier le prototype au pipeline.

**Ce qui a été fait.**

- **Docker.** `docker-compose.yml` lance **Mosquitto** et **Mailpit**, accessibles seulement depuis la machine (`127.0.0.1`). PostgreSQL reste local.
- **Comptes et droits.** Les connexions anonymes sont refusées. Il y a deux comptes, avec des droits limités par `mqtt/acl` :
  - `ns4e-simulator` publie les mesures et les accusés, et lit les commandes ;
  - `ns4e-backend` fait l'inverse.

  Les mots de passe sont dans `.env` ; le broker n'en reçoit que les empreintes (`mqtt/create-passwords.sh`).
- **Convention de topics** : `ns4e/{entreprise}/{zone}/{station}/{équipement}/{id}/{data|cmd|ack}`.
  - Les niveaux sont des **identifiants de la base**, jamais des noms.
  - Il y a **toujours 7 niveaux**, avec `_` pour un niveau absent.
  - Les mesures sont en QoS 0 (une mesure perdue est remplacée 5 s plus tard), les commandes en QoS 1.
- **Tests.** `mqtt/tests/check_broker.sh` vérifie 8 cas. Par exemple : le simulateur ne peut pas envoyer de commande, et le backend ne peut pas inventer une mesure.

**À retenir.** Mosquitto 2.0 accepte un abonnement large (`ns4e/#`) mais filtre chaque message selon les droits. On teste donc ce qui **arrive**, pas l'abonnement.

---

## 5. Simulateur Java

**Pourquoi.** Il remplace la maquette Arduino : il fait vivre la station de pompage.

**Ce qui a été fait** (`simulator/`, Java 21, Maven) :

- **Chargement.** Il charge la station depuis l'API avec une **clé de service**, car un programme ne peut pas recevoir de code par e-mail. Cette clé n'ouvre que la lecture de la configuration.
- **Modèles.** Le modèle de chaque machine est choisi d'après son type (`service`) :
  - une pompe en marche donne environ 15 kW et 40 m3/h (±1 % de bruit) ;
  - les autres machines sont des charges ON/OFF ;
  - la pression de la station dépend du débit total : 1,2 bar avec 1 pompe, 2,4 bar avec 2, 2,7 bar avec 3. La 3e pompe coûte 15 kW pour seulement +0,3 bar : c'est le gaspillage que les agents devront trouver.
- **Mesures.** Il publie les 7 capteurs toutes les 5 s.
- **Commandes.** Il exécute `ON` et `OFF` et répond toujours par un accusé : `executed`, ou `rejected` avec une raison.
- **Scénario** (`scenarios/demo1.json`) : les pompes 1 et 2 tournent, la 3 est arrêtée ; **la pompe 3 démarre à t = 4 min**.

**Vérifié en vrai :**

- la pompe 3 est à 0,0 kW à 3 min 55 s, puis à 15,13 kW à 4 min 00 s ;
- un `OFF` envoyé par le compte backend est exécuté ;
- une commande non autorisée est refusée, avec sa raison.

**À retenir.**

- Une interface, plusieurs modèles : ajouter un type de machine ne change pas le moteur.
- On injecte l'horloge et le hasard, donc « 4 minutes plus tard » se teste en quelques millisecondes.

---

## Base v2 : les 45 changements de la revue

**Pourquoi.** La revue table par table a fait approuver 45 changements ([database-changes.md](database-changes.md)). Il fallait les appliquer **avant** la perception, qui écrit dans `sensor_history`.

**Ce qui a changé** (17 tables, détail dans [Database.md](Database.md)) :

- **Unités.** Une table de référence `measured_quantity` porte les grandeurs et leurs unités, en un seul endroit : un « débit en kW » est impossible.
- **Hiérarchie.** Une clé étrangère composite impose qu'une station soit dans une zone de la même entreprise. Elle remplace le trigger de la v1.
- **Besoins.** Ils ont une `aggregation` (`sum`, `min`…). L'opérateur `=` a disparu.
- **Cibles et références.** Elles ont une `period` et ne peuvent pas se chevaucher (contrainte `EXCLUDE`).
- **Capteurs et actionneurs.** Ils ont un `name` et un `external_id`. Les actionneurs ont une **liste** de commandes.
- **Mesures.** `sensor_history` garde la valeur extraite (`value`) et le message brut (`payload`).
- **Suppressions dangereuses.** Elles sont **refusées** : une zone qui a des stations, un capteur qui a un historique…

**Comment.** La v2 a d'abord été testée dans un schéma brouillon, sans toucher aux vraies tables. Ensuite seulement la base a été reconstruite, avec l'accord de l'élève.

**Bugs trouvés par les tests, et corrigés :**

1. **Une règle `CHECK` dont le résultat est NULL passe.** Une pompe **sans** puissance était acceptée. Correction : `IS NOT DISTINCT FROM`.
2. **`NULL = NULL` n'est pas « vrai » en SQL.** La règle « pas de chevauchement » ne voyait pas deux cibles d'une même station. Correction : `coalesce(…, 0)`.
3. **PostgreSQL signale une suppression refusée avec le code `23503`.** L'API répond donc 409.

---

## 6. Perception

**Pourquoi.** Le simulateur publiait, mais personne ne gardait les mesures. Sans historique, pas de référence (étape 7) ni de diagnostic (étape 8).

**Ce qui a été fait** (`backend/app/perception/`, programme à part : `python -m app.perception`) :

- **Écoute.** Elle écoute les mesures MQTT avec le compte `ns4e-backend`.
- **Filtre.** Elle n'écrit que les mesures d'un capteur connu, publiées sur **son** topic. Un topic faux ou usurpé est refusé.
- **Mesures illisibles.** Une mesure illisible est **gardée**, avec `value` à NULL : c'est le signal d'un capteur en défaut (US-31).
- **Écriture.** Elle se fait **par lots**, sur un fil séparé : une transaction par seconde. La réception n'attend jamais la base, et rien n'est perdu si la base décroche un moment.
- **Fenêtre de signal.** Toutes les 30 s, chaque nœud a sa fenêtre : 6 cases de 5 s par capteur. Une case vide reste `None` : un **trou** est une information, il n'est jamais comblé.

**Vérifié en vrai :**

- 84 mesures écrites en 1 minute (7 capteurs × 12), toutes lisibles ;
- les fenêtres affichaient environ 30 kW, 80 m3/h et 2,4 bar, avec 0 trou ;
- une fois le simulateur arrêté : 42 trous (7 × 6).

**À retenir.** Producteur / consommateur : un fil reçoit, un autre écrit. Il faut aussi être strict sur **d'où** vient un message, mais garder **ce qu'il dit**, même cassé.

---

## Comment tout lancer

Le détail est dans le [README](../README.md).

```bash
docker compose up -d                                           # Mosquitto + Mailpit
cd backend && .venv/bin/uvicorn app.main:app --reload          # API : http://localhost:8000/docs
cd backend && .venv/bin/python -m app.perception               # perception
cd simulator && java -jar target/simulator.jar --node 2        # simulateur, démo 1
```

---

## Suite

| Étape | Contenu |
| --- | --- |
| 7. Référence | `POST /nodes/{id}/energy-baselines/compute` : puissance moyenne des 4 premières minutes, à partir de `sensor_history` → `ENERGY_BASELINE` = 30 kW (période `jour`, conditions : mission, pompes en marche) |
| 8. Graphe LangGraph | Diagnostic → raisonnement → optimisation → exécution → supervision, avec des règles simples. Les nœuds reçoivent la fenêtre de signal de la perception et écrivent `EVENT` et `SYSTEM_BEHAVIOR` |
| 9. Exécution | Mode manuel : validation dans l'interface (interruption LangGraph). Mode automatique : la commande part seule. Commande MQTT, puis accusé du simulateur |
| 10. Supervision | Avant / après, mission tenue, anomalie résolue |
| 3. Interface Angular | Écrans de la maquette, en parallèle. La vue 3D demandera d'abord un choix de bibliothèque |
| 11. Répétition | Le scénario de bout en bout, puis le cas refusé (arrêter une pompe quand seules 2 tournent) |

**Note.** Rien n'est encore enregistré dans git depuis le commit `ff019ee`, qui ne contenait que les documents. Un commit regroupant les étapes 1 à 6 est à faire.
