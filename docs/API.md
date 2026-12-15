# API NS4E — référence (état au 15 décembre 2026)

Ce document liste **tout ce qui fonctionne aujourd'hui** dans NS4E :

- l'API HTTP (FastAPI, 52 opérations, toutes couvertes par des tests) ;
- les échanges MQTT entre le simulateur, la perception et, plus tard, les agents.

La documentation interactive est générée automatiquement à partir du code : http://localhost:8000/docs. Elle permet d'essayer chaque route.

---

## 1. Généralités

| Élément | Valeur |
| --- | --- |
| Adresse | `http://localhost:8000/api/v1` (le `v1` permet une future v2 à côté) |
| Format | JSON en entrée et en sortie |
| Authentification | `Authorization: Bearer <jeton>` sur toutes les routes, sauf `/health` et `/auth/*` |
| Décimaux | Envoyés en texte pour rester exacts : `"target_value": "80"` |
| Dates | ISO 8601 avec fuseau : `2026-12-15T10:00:00+01:00` |
| Unités | Jamais envoyées par le client. Chaque réponse porte `unit`, lue dans la table `measured_quantity` (kW, m3/h, bar…) |

**Règles communes**

- **Données des autres.** Un administrateur ne voit que les entreprises qu'il administre. Une ressource d'un autre administrateur répond **404**, comme une ressource qui n'existe pas : l'API ne confirme jamais qu'elle existe.
- **Création (`POST`).** Les champs inconnus sont refusés (422). Une faute de frappe ou un champ supprimé en v2 (`unit`, `operator` d'une cible) ne passe donc pas en silence.
- **Modification (`PATCH`).** Seuls les champs envoyés changent. Un champ envoyé à `null` est vidé (ex. `"mission": null`).
- **Suppression (`DELETE`).** Elle répond 204. Elle est **refusée (409)** si des données en dépendent encore. Par exemple, on ne supprime pas une zone qui a des stations, ni un capteur qui a un historique : il faut d'abord supprimer ce qui en dépend.

**Codes d'erreur**

| Code | Quand | Exemple de réponse |
| --- | --- | --- |
| 401 | Pas de jeton, jeton expiré ou falsifié ; mauvais mot de passe ; mauvais code | `{"detail": "Connexion requise."}` |
| 404 | Introuvable, ou appartient à un autre administrateur | `{"detail": "LocationNode 9 introuvable."}` |
| 409 | Doublon (nom, e-mail, `external_id`), cibles qui se chevauchent, suppression refusée | `{"detail": "Suppression refusée : des éléments en dépendent encore…", "code": "23503"}` |
| 422 | Donnée invalide (champ, valeur hors liste, règle de la base) | `{"detail": "Le parent d'une station doit être une zone."}` |
| 429 | Trop d'essais de code, ou renvoi de code trop tôt | en-tête `Retry-After: 42` |
| 503 | Base injoignable (`/health`), service e-mail indisponible | `{"status": "degraded", "database": "unreachable"}` |

Quand la base refuse une écriture, `code` reprend le code PostgreSQL : `23514` (règle CHECK), `23505` (doublon), `23P01` (chevauchement), `23503` (référence).

---

## 2. Système

| Méthode | Route | Rôle |
| --- | --- | --- |
| GET | `/health` | L'API tourne-t-elle, et la base répond-elle ? `{"status": "ok", "database": "ok"}`, ou 503 |

---

## 3. Connexion (maquettes 1 à 3)

La connexion se fait en deux étapes : mot de passe, puis code à 6 chiffres reçu par e-mail. En développement, les e-mails arrivent dans Mailpit : http://localhost:8025.

| Méthode | Route | Corps | Réponse |
| --- | --- | --- | --- |
| POST | `/auth/register` | `{"company_name", "email", "password"}` (12 caractères minimum) | 201 : `{"user": {...}, "company": {...}}`. Crée le compte et son entreprise (US-01). 409 si l'e-mail existe déjà |
| POST | `/auth/login` | `{"email", "password"}` | 200 : `{"challenge_id", "expires_at", "resend_after_seconds": 60}`. Envoie le code par e-mail |
| POST | `/auth/verify` | `{"challenge_id", "code": "482719"}` | 200 : `{"access_token", "token_type": "bearer", "expires_in": 3600}` |
| POST | `/auth/resend` | `{"challenge_id"}` | 200 : un nouveau `challenge_id`. L'ancien code ne marche plus. 429 avant 60 s |
| GET | `/auth/me` | — | L'utilisateur connecté : `{"id", "username", "email"}` |

Règles :

- **E-mail.** Il est comparé sans tenir compte des majuscules.
- **Pas d'indice.** Un mauvais e-mail et un mauvais mot de passe donnent **la même réponse**, dans le même temps : on ne peut pas deviner qui a un compte.
- **Code.** Valable 10 minutes, 5 essais, une seule utilisation. Seule une empreinte du code est stockée.
- **Jetons.** Celui de l'étape mot de passe (`challenge_id`) n'ouvre rien d'autre que `/auth/verify`. Le jeton d'accès vaut 60 minutes.

Exemple complet :

```bash
curl -s -X POST localhost:8000/api/v1/auth/login -H 'Content-Type: application/json' \
     -d '{"email": "admin@ns4e.local", "password": "<NS4E_ADMIN_PASSWORD du .env>"}'
# -> lire le code dans Mailpit, puis :
curl -s -X POST localhost:8000/api/v1/auth/verify -H 'Content-Type: application/json' \
     -d '{"challenge_id": "<challenge_id>", "code": "<code>"}'
# -> utiliser access_token :
curl -s localhost:8000/api/v1/companies -H "Authorization: Bearer <access_token>"
```

---

## 4. Configuration de l'entreprise (Epic 1)

### Entreprises (US-01)

| Méthode | Route | Corps / rôle |
| --- | --- | --- |
| GET | `/companies` | Mes entreprises |
| POST | `/companies` | `{"name", "address"?}`. 409 si j'ai déjà une entreprise de ce nom |
| GET | `/companies/{id}` | Une entreprise |
| PATCH | `/companies/{id}` | `{"name"?, "address"?}` |
| DELETE | `/companies/{id}` | Refusée (409) tant qu'elle a des zones |
| GET | `/companies/{id}/tree` | Tout le bâtiment en une réponse : zones → stations → équipements (capteurs avec seuils, actionneurs). Écran « Bâtiment » |

### Zones et stations (US-02 à US-04)

| Méthode | Route | Corps / rôle |
| --- | --- | --- |
| GET | `/companies/{id}/nodes` | Zones et stations ; filtre `?node_type=zone` ou `station` |
| POST | `/companies/{id}/nodes` | Zone : `{"node_type": "zone", "name", "mission"?}`. Station : ajouter `"parent_id"` (une zone de la même entreprise) |
| GET | `/nodes/{id}` | Un nœud |
| PATCH | `/nodes/{id}` | `{"name"?, "mission"?, "parent_id"?}` : renommer, poser ou retirer la mission, déplacer une station |
| DELETE | `/nodes/{id}` | Refusée (409) si le nœud a des stations, des équipements ou des capteurs |

Une station dans une station, ou dans la zone d'une autre entreprise, est refusée (422). Deux nœuds frères ne portent pas le même nom (409).

### Besoins opérationnels de la mission (US-05)

| Méthode | Route | Corps / rôle |
| --- | --- | --- |
| GET | `/nodes/{id}/requirements` | Les besoins du nœud, avec leur `unit` |
| POST | `/nodes/{id}/requirements` | `{"metric": "debit", "operator": ">=", "target_value": 80, "aggregation": "sum", "enabled"?}` |
| PATCH | `/requirements/{id}` | Changer, activer ou désactiver (`"enabled": false`) |
| DELETE | `/requirements/{id}` | 204 |

- **`metric`** : `temperature`, `puissance_electrique`, `debit`, `pression`, `occupation` ou `vibration`.
- **`operator`** : `>=`, `<=`, `>` ou `<`. Pas de `=`.
- **`aggregation`** : `sum`, `avg`, `min` ou `max`. Elle dit comment les capteurs du nœud donnent la valeur observée.

### Équipements (US-06)

| Méthode | Route | Corps / rôle |
| --- | --- | --- |
| GET | `/nodes/{id}/equipment` | Les machines du nœud |
| POST | `/nodes/{id}/equipment` | `{"name", "service", "operating_parameters": {"puissance_electrique": 15, "debit": 40}}` |
| GET | `/equipment/{id}` | Une machine, avec ses capteurs (et seuils) et ses actionneurs |
| PATCH | `/equipment/{id}` | `{"name"?, "service"?, "operating_parameters"?}` |
| DELETE | `/equipment/{id}` | Refusée (409) tant qu'elle porte des capteurs ou des actionneurs |

- **`service`** : `pompe`, `moteur`, `serveur`, `lampe` ou `autre`.
- **`operating_parameters`** : les clés sont des codes de grandeur, les valeurs sont des nombres dans leur unité. `puissance_electrique` (kW) est obligatoire.
- **Nom.** Il est unique dans son nœud (409 sinon).

### Capteurs et seuils (US-07, US-08)

| Méthode | Route | Corps / rôle |
| --- | --- | --- |
| GET / POST | `/nodes/{id}/sensors` | Capteurs posés sur la zone ou la station |
| GET / POST | `/equipment/{id}/sensors` | Capteurs posés sur une machine |
| GET | `/sensors/{id}` | Un capteur avec ses seuils |
| PATCH | `/sensors/{id}` | `{"name"?, "external_id"?, "measured_quantity"?, "behavior"?, "sampling_interval_s"?, "degraded"?}` |
| DELETE | `/sensors/{id}` | Refusée (409) s'il a un historique de mesures |
| GET / POST | `/sensors/{id}/thresholds` | `{"operator": ">", "threshold_value": 7.1, "severity": "warning", "enabled"?}` |
| PATCH / DELETE | `/thresholds/{id}` | Changer, faire taire (`"enabled": false`), supprimer |

Corps d'un capteur :

```json
{ "name": "Débit pompe 1", "external_id": "pompe-1-debit", "measured_quantity": "debit",
  "behavior": "periodique", "sampling_interval_s": 5 }
```

- **`external_id`** : le nom que l'appareil connaît. Il est unique (409 sinon).
- **`behavior`** : `periodique`, `evenementiel` ou `interrogation`. `sampling_interval_s` est obligatoire si le capteur est périodique, interdit sinon.
- **Seuils.** Un seul par (capteur, sévérité, opérateur) : un seuil haut et un seuil bas restent possibles. Sévérités : `info`, `warning`, `critical`.

### Actionneurs (US-09)

| Méthode | Route | Corps / rôle |
| --- | --- | --- |
| GET / POST | `/equipment/{id}/actuators` | Les actionneurs de la machine |
| PATCH / DELETE | `/actuators/{id}` | Suppression refusée (409) si l'actionneur a déjà agi |

```json
{ "name": "Relais pompe 1", "external_id": "pompe-1-relais",
  "configuration": { "commands": [ { "command": "ON",  "form": "button" },
                                   { "command": "OFF", "form": "button" } ] } }
```

- **`commands`** : une liste non vide, sans doublon.
- **`form`** : `button` ou `slider`.
- **`payload`** (facultatif) : décrit la valeur acceptée, ex. `{"min": 0, "max": 100}`.

---

## 5. Énergie, ISO 50001 (Epic 2)

| Méthode | Route | Corps / rôle |
| --- | --- | --- |
| GET / POST | `/nodes/{id}/energy-objectives` | Cibles d'une zone ou d'une station (US-14) |
| GET / POST | `/equipment/{id}/energy-objectives` | Cibles d'une machine |
| PATCH | `/energy-objectives/{id}` | `{"target_value"?, "valid_from"?, "valid_until"?}` : une date de fin clôt la cible |
| DELETE | `/energy-objectives/{id}` | 204 |
| GET | `/nodes/{id}/energy-baselines` | Références (EnB) du nœud, la plus récente d'abord (US-13). Lecture seule : elles sont calculées, jamais saisies |

```json
{ "indicator": "puissance_moyenne", "target_value": 30, "period": "jour",
  "valid_from": "2026-12-15T00:00:00+01:00", "valid_until": null }
```

- **Sens de la cible.** Elle se lit toujours « consommation ≤ `target_value` ».
- **`indicator`** : `energie` (kWh) ou `puissance_moyenne` (kW).
- **`period`** : `jour`, `semaine`, `mois` ou `an`.
- **Chevauchement.** Deux cibles identiques sur le même périmètre, avec le même indicateur, la même période et des dates qui se chevauchent, sont refusées (409). Une cible journalière et une cible mensuelle peuvent coexister.

---

## 6. Simulateur, mesures et événements

| Méthode | Route | Rôle |
| --- | --- | --- |
| GET | `/nodes/{id}/config` | Toute la configuration d'un nœud en une réponse : mission, besoins, machines (capteurs avec unité, intervalle et seuils ; actionneurs ; cibles en vigueur et références), capteurs du nœud. Une zone emporte ses stations. C'est ce que charge le simulateur au démarrage et ce que recevront les agents |
| GET | `/sensors/{id}/history` | Mesures d'un capteur, dans l'ordre du temps : `?from=…&to=…&limit=500` (1 à 5 000). Sans bornes : les `limit` plus récentes. Chaque mesure : `value` (nul si illisible), `payload` (message brut), `measured_at` (US-26) |
| GET | `/nodes/{id}/events` | Événements du nœud, de ses stations et de leurs machines, le plus récent d'abord : `?anomaly_type=energie&limit=100` (US-34) |
| GET | `/events/{id}` | Un événement, avec ses mesures-causes et les actions déclenchées (statut, mode, raison, économie estimée, machines visées) |

**Clé de service du simulateur.** Le simulateur ne peut pas recevoir de code par e-mail. Il envoie à la place l'en-tête `X-NS4E-Service-Key: <NS4E_SIMULATOR_API_KEY du .env>`. Cette clé ouvre **seulement** `GET /nodes/{id}/config`, en lecture ; toute autre route répond 401.

---

## 7. Échanges MQTT (broker Mosquitto, port 1883)

Les machines ne passent pas par l'API HTTP : elles parlent MQTT. Les connexions anonymes sont refusées. Chaque rôle a un compte, et des droits limités par `mqtt/acl`.

**Topics.** `ns4e/{entreprise}/{zone}/{station}/{équipement}/{capteur|actionneur}/{data|cmd|ack}`. Ils utilisent toujours les identifiants de la base et ont toujours 7 niveaux ; un niveau absent s'écrit `_`. Exemples : `ns4e/1/1/2/3/5/data` (puissance de la pompe 3), `ns4e/1/1/2/_/7/data` (pression de la station).

| Message | Topic | Qui publie → qui lit | QoS | Contenu |
| --- | --- | --- | --- | --- |
| Mesure | `…/{capteur}/data` | simulateur → perception | 0 | `{"sensor_id": 5, "value": 15.12, "unit": "kW", "ts": "2026-12-15T10:00:05.000Z"}` |
| Commande | `…/{actionneur}/cmd` | backend (agents) → simulateur | 1 | `{"actuator_id": 3, "command": "OFF", "value": null, "behavior_id": 41}` |
| Accusé | `…/{actionneur}/ack` | simulateur → backend | 1 | `{"actuator_id": 3, "command": "OFF", "behavior_id": 41, "status": "executed", "executed_at": "…"}`, ou `"status": "rejected"` avec `"reason"` |

| Compte | Peut publier | Peut lire |
| --- | --- | --- |
| `ns4e-simulator` | `data`, `ack` | `cmd` |
| `ns4e-backend` (perception, agents) | `cmd` | `data`, `ack` |

Ce que font les programmes qui les utilisent aujourd'hui :

- **Simulateur** (`simulator/`). Il publie les 7 capteurs de la démo toutes les 5 s, exécute `ON` et `OFF`, et refuse, avec une raison, une commande inconnue ou envoyée sur le topic d'un autre actionneur.
- **Perception** (`backend/app/perception/`). Elle lit `…/data` et écrit dans `sensor_history` les mesures des capteurs connus, publiées sur leur propre topic. Toutes les 30 s, elle construit la fenêtre de signal de chaque nœud.

---

## 8. Pas encore construit (prévu)

| Route | Étape de la démo |
| --- | --- |
| `POST /nodes/{id}/energy-baselines/compute` : calculer la référence EnB depuis l'historique | 7 |
| `GET /nodes/{id}/energy` : consommation actuelle face à la référence et à la cible (écran Énergie) | 7 |
| `GET /nodes/{id}/recommendations` : décision en attente des agents, avec ses raisons | 8 |
| `POST /behaviors/{id}/approve` et `/reject`, `PUT /nodes/{id}/execution-mode` : valider ou refuser, mode manuel ou automatique | 9 |
| `GET /nodes/{id}/behaviors` : historique des actions | 9 |
| `GET /events/{id}/supervision` : avant / après, mission tenue, anomalie résolue | 10 |
