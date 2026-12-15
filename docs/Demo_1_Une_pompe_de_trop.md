# Démo 1 — Une pompe de trop

Station de pompage, 3 pompes. Première démo de bout en bout de NS4E. Une pompe de trop est allumée, les agents détectent la surconsommation, trouvent la pompe en cause, vérifient que la mission tient sans elle, puis l'arrêtent.

La base de données reste celle de [Database.md](Database.md). Aucune table n'est ajoutée pour cette démo.

## Contexte

- Projet individuel, 1 élève.
- Pas de maquette physique : la démo tourne sur un simulateur virtuel en Java, qui remplace les cartes Arduino du livrable (ii) de la Fiche. Les capteurs sont donc simulés, ce que l'Objectif 5 de la Fiche permet (« simulés ou réels »).
- Outil d'orchestration des agents : LangGraph (Python).

## User story

> En tant qu'administrateur de la station de pompage, je veux que le système détecte qu'une pompe inutile tourne et l'arrête sans casser la mission, afin de rester sous ma cible énergétique et de savoir pourquoi la décision a été prise.

### Critères d'acceptation

1. La station a 3 pompes de 15 kW et 40 m³/h chacune. La mission demande un débit ≥ 80 m³/h et une pression ≥ 2 bar.
2. En fonctionnement normal, 2 pompes tournent : 30 kW, 80 m³/h. La référence énergétique (EnB) vaut 30 kW : elle est calculée sur la phase de référence (ISO 50001), pas saisie à la main. La cible (≤ 30 kW) est enregistrée.
3. Quand la pompe 3 démarre, la puissance passe à 45 kW. Un `EVENT` de type `energie` est créé en moins de 30 s, avec la pompe 3 comme cause.
4. Le système propose `OFF` sur la pompe 3. Il montre pourquoi : débit restant 80 m³/h ≥ 80, pression tenue, gain estimé 15 kW.
5. Une action qui ferait tomber le débit sous 80 m³/h est refusée, avec la raison affichée.
6. En mode manuel, l'administrateur valide ou refuse. En mode automatique, la commande part seule.
7. Après l'action, la supervision confirme : puissance revenue à 30 kW, débit et pression tenus, anomalie résolue.

### Scénario pas à pas

| Temps | Ce qui se passe | Où ça se voit |
| --- | --- | --- |
| t = 0 | Simulation démarrée, pompes 1 et 2 ON | Monitoring : 30 kW, 80 m³/h |
| 0 à 4 min | Phase de référence : les mesures s'accumulent | `SENSOR_HISTORY`, puis `ENERGY_BASELINE` = 30 kW |
| t = 4 min | Le scénario allume la pompe 3 | 45 kW, 120 m³/h, puissance en rouge |
| t + 5 s | Perception : fenêtre au-dessus de la référence | Le graphe d'agents démarre |
| t + 10 s | Diagnostic : anomalie `energie`, cause pompe 3 | `EVENT`, `EVENT_SENSOR_VALUE` |
| t + 10 s | Raisonnement et optimisation : OFF pompe 3 autorisé, meilleur gain | Carte de recommandation |
| t + 15 s | Validation (ou mode auto), commande MQTT | `SYSTEM_BEHAVIOR`, pompe 3 OFF |
| t + 1 min | Supervision : 30 kW, mission tenue | Anomalie résolue, avant / après |

## Architecture

```mermaid
flowchart LR
    UI[Angular] -->|REST| API[FastAPI]
    API --> DB[(PostgreSQL)]
    SIM[Simulateur Java] -->|mesures| MQ[[Mosquitto]]
    MQ -->|commandes| SIM
    MQ --> PER[Service perception]
    PER --> DB
    PER -->|fenêtre de signal| LG[Graphe LangGraph]
    LG --> DB
    LG -->|commande actionneur| MQ
    API -->|config au démarrage| SIM
```

| Composant | Langage | Rôle dans la démo |
| --- | --- | --- |
| Angular | TypeScript | Configuration, monitoring, recommandations, validation |
| FastAPI | Python | CRUD de la configuration, lecture des mesures et des événements, validation des actions |
| PostgreSQL | SQL | Schéma de `Database.md`, inchangé |
| Mosquitto | Broker MQTT | Mesures des capteurs et commandes des actionneurs |
| Simulateur | Java | Modèle des 3 pompes, scénario, capteurs virtuels |
| Agents | Python, LangGraph | Diagnostic, raisonnement, optimisation, exécution, supervision, enchaînés par un graphe d'états |

Le serveur est en Python : FastAPI et LangGraph tournent dans le même langage et partagent les modèles de données (SQLAlchemy, Pydantic). Mosquitto suffit pour la démo : il est léger et fait du MQTT nativement. Kafka ne sert que pour de très gros volumes, et RabbitMQ n'apporte rien ici.

## MQTT

| Topic | Sens | Exemple de payload |
| --- | --- | --- |
| `ns4e/{company}/{zone}/{station}/{equipment}/{sensor}/data` | Simulateur → perception | `{"sensor_id": 12, "value": 15.2, "unit": "kW", "ts": "2026-12-15T10:00:05Z"}` |
| `ns4e/{company}/{zone}/{station}/{equipment}/{actuator}/cmd` | Agents → simulateur | `{"actuator_id": 3, "command": "OFF", "value": null, "behavior_id": 41}` |
| `ns4e/{company}/{zone}/{station}/{equipment}/{actuator}/ack` | Simulateur → agents | `{"actuator_id": 3, "command": "OFF", "behavior_id": 41, "status": "executed", "executed_at": "2026-12-15T10:10:20Z"}` |

Un accusé dit toujours si la commande a été exécutée : `"status": "executed"`, ou `"status": "rejected"` avec une raison (`"reason"`). Une commande est refusée si l'actionneur est inconnu, si la commande n'est pas dans `ACTUATOR.configuration.commands`, ou si l'`actuator_id` du message diffère de celui du topic.

Règles des topics :

- **Des identifiants, pas des noms.** Chaque niveau est l'`id` de la base. Les noms ont des espaces et des accents, et ils changent. Exemple : `ns4e/1/1/2/3/5/data`.
- **Toujours 7 niveaux.** Un niveau absent s'écrit `_`. Capteur de pression posé sur la station : `ns4e/1/1/2/_/7/data`. Capteur posé sur une zone : `ns4e/1/1/_/_/9/data`. Avec une profondeur fixe, le joker `+` (un niveau) suffit pour s'abonner et pour écrire les droits.
- **QoS 0 pour les mesures, QoS 1 pour les commandes et les accusés.** Une mesure perdue est remplacée 5 s plus tard. Une commande perdue laisserait la pompe allumée : QoS 1 la renvoie jusqu'à réception.

Le broker est Mosquitto 2.0 en Docker (`docker-compose.yml`, configuration dans `mqtt/`). Les connexions anonymes sont refusées. Deux comptes, avec des droits limités par `mqtt/acl` :

| Compte | Publie | S'abonne à |
| --- | --- | --- |
| `ns4e-simulator` | `data`, `ack` | `cmd` |
| `ns4e-backend` (perception, agents) | `cmd` | `data`, `ack` |

Le simulateur ne peut donc jamais envoyer de commande, et le backend ne peut pas inventer une mesure. `mqtt/tests/check_broker.sh` le vérifie.

Capteurs de la démo, tous dans les grandeurs déjà prévues par `SENSOR.measured_quantity` : par pompe, une puissance (`puissance_electrique`, périodique, 5 s) et un débit (`debit`, périodique, 5 s). Pour la station, une pression (`pression`, périodique, 5 s). L'état ON/OFF d'une pompe se lit dans sa puissance et dans l'accusé de l'actionneur. Pour tester le comportement `evenementiel`, la puissance d'une pompe peut aussi publier seulement quand elle varie de plus de 2 %.

Dans le seed (`database/init/02_seed_demo1.sql`, schéma v2) :

- **Pompes.** `{"puissance_electrique": 15, "debit": 40, "pression": 2.5}` : les clés sont des grandeurs, les valeurs sont dans leur unité (kW, m3/h, bar).
- **Capteurs.** Un nom lisible et un `external_id`, le nom que le simulateur connaît : `pompe-1-puissance`, `pompe-1-debit`, …, `station-pression`. Ils ont tous `sampling_interval_s = 5`.
- **Relais.** `Relais pompe N` (`pompe-N-relais`), avec `{"commands": [{"command": "ON", "form": "button"}, {"command": "OFF", "form": "button"}]}`.
- **Besoins.** `debit >= 80` avec l'agrégation `sum` : les débits des pompes s'additionnent. `pression >= 2` avec `min` : la plus basse décide.
- **Cible.** `puissance_moyenne <= 30` kW, période `jour`.

## Les agents avec LangGraph

LangGraph est une bibliothèque Python qui décrit les agents comme un graphe : chaque nœud est une étape, et un état partagé circule de l'une à l'autre.

La perception n'est pas un nœud du graphe. C'est un service qui écoute Mosquitto en continu, enregistre chaque mesure dans `SENSOR_HISTORY` et construit le signal. Le graphe est appelé quand une fenêtre de signal est prête (toutes les 30 s) ou quand un capteur événementiel publie.

Le service (`backend/app/perception/`, lancé par `python -m app.perception`) fonctionne ainsi :

- **Mesures refusées.** Il n'écrit que les mesures d'un capteur connu, publiées sur **son** topic. Un topic mal formé ou usurpé est refusé.
- **Mesures illisibles.** Une mesure illisible est gardée, avec `value` à NULL (US-31).
- **Écriture.** L'écriture se fait par lots : une transaction par seconde.
- **Fenêtre.** Elle couvre les 30 dernières secondes de chaque nœud, sur une grille fixe de 5 s, donc 6 cases par capteur : `{sensor_id: [v1, …, v6]}`. Une case sans mesure reste `None` : un trou est une information, il n'est jamais comblé.

```mermaid
flowchart LR
    S([Fenêtre de signal]) --> D[Diagnostic]
    D -->|aucun écart| E([Fin])
    D -->|écart| R[Raisonnement]
    R --> O[Optimisation]
    O -->|aucune action autorisée| A[Alerte]
    O -->|action choisie| X[Exécution]
    X --> V[Supervision]
    V -->|résolu| E
    V -->|non résolu| R
    A --> E
```

### État partagé du graphe

```python
class NS4EState(TypedDict):
    node_id: int                    # station de pompage
    config: dict                    # mission, besoins, équipements, capteurs, actionneurs, cible, référence
    window: dict                    # signal : {sensor_id: [valeurs]} sur un pas fixe de 5 s
    anomalies: list[dict]           # [{type: "energie", equipment_id: 3, ecart_kw: 15}]
    candidates: list[dict]          # actions possibles, avec leur effet prévu
    decision: dict | None           # action retenue + explication
    mode: Literal["manuel", "auto"]
    resolved: bool
```

### Rôle de chaque nœud

| Nœud | Entrée | Logique pour la démo | Sortie, tables |
| --- | --- | --- | --- |
| Diagnostic | Fenêtre de signal, référence, cible | Puissance moyenne > référence ou > cible → `energie`. La cause est l'équipement dont la puissance a changé. Démo 1 : règle. Plus tard : modèle neuronal. | `anomalies`, `EVENT`, `EVENT_SENSOR_VALUE` |
| Raisonnement | Anomalie, actionneurs, besoins | Liste des commandes des `ACTUATOR` du nœud. Pour chacune, prévoit le débit et la pression après l'action, et rejette celles qui rendent un `NODE_REQUIREMENT` faux. | `candidates`, avec raison de refus |
| Optimisation | Actions autorisées | Choisit le plus grand gain d'énergie. Démo 1 : tri simple. Plus tard : OR-Tools ou Z3. | `decision` |
| Exécution | Décision, mode | Manuel : attend la validation dans l'interface (interruption LangGraph). Auto : publie la commande. | `SYSTEM_BEHAVIOR`, `BEHAVIOR_TARGET`, message `cmd` |
| Supervision | Mesures après l'action | Compare à la référence et vérifie les besoins une minute après. | `resolved` |

La validation manuelle utilise l'interruption de LangGraph (`interrupt`) avec un checkpointer. FastAPI reprend le graphe quand l'administrateur clique sur Valider ou Refuser.

## Étapes pour la première démo

Chaque étape se termine par quelque chose qu'on peut montrer.

- [x] **1. Base de données.** Créer le schéma PostgreSQL de `Database.md` et un script de seed : l'entreprise, une zone, la station, 3 pompes, 7 capteurs, 3 actionneurs, les 2 besoins, la cible ≤ 30 kW.
- [x] **2. Backend FastAPI.** CRUD de la configuration (US-01 à US-09), et lecture des mesures et des événements.
- [ ] **3. Interface Angular.** Écrans de la maquette : station, monitoring, recommandation, avant / après.
- [x] **4. Mosquitto.** Lancer le broker (Docker), fixer les topics ci-dessus.
- [x] **5. Simulateur Java.** Charger la config par l'API, modéliser les 3 pompes, publier les capteurs, écouter les commandes, rejouer le scénario « pompe 3 ON à t = 4 min » (`simulator/`).
- [x] **6. Service de perception.** S'abonner aux mesures, écrire `SENSOR_HISTORY`, construire la fenêtre de signal de 30 s (`backend/app/perception/`).
- [ ] **7. Référence.** Calculer la puissance moyenne des 4 premières minutes et écrire `ENERGY_BASELINE` = 30 kW.
- [ ] **8. Graphe LangGraph.** Les 5 nœuds avec des règles simples, état partagé, écriture dans `EVENT` et `SYSTEM_BEHAVIOR`.
- [ ] **9. Exécution et validation.** Interruption pour le mode manuel, publication de la commande, accusé du simulateur.
- [ ] **10. Supervision.** Comparaison avant / après, affichage dans l'interface.
- [ ] **11. Répétition de la démo.** Rejouer le scénario de bout en bout, puis le cas refusé (arrêter une pompe quand seules 2 tournent).

Ordre conseillé : 1, 2, 4 et 5 d'abord, pour voir des mesures arriver. Ensuite 6 et 7, puis 8 à 10. L'interface (3) avance en parallèle.

## Hors démo 1

Pannes d'équipement, capteurs dégradés, modèle neuronal, solveur de contraintes, Kafka. La chaîne est la même : seuls changent le scénario injecté et le contenu des nœuds Diagnostic et Optimisation.
