# Modèle de données NS4E

Cible de persistance : **PostgreSQL**. Le schéma est dans [db/schema.sql](db/schema.sql).

Écarts de nommage dans le schéma : la table `USER` s'appelle `app_user` (`user` est réservé en PostgreSQL). `SENSOR` reçoit `name` et `unit` pour l'affichage dans l'interface et la publication MQTT.

L'exigence 1 couvre la modélisation et la configuration d'une entreprise virtuelle. La génération des mesures, la détection d'anomalies et l'exécution des décisions sont prévues par les exigences suivantes : leurs tables sont dans le diagramme, hors du périmètre de configuration.

## Diagramme entité-association

```mermaid
erDiagram
    USER {
        bigint id PK
        string username
        string email UK
        string password_hash
    }

    COMPANY {
        bigint id PK
        string name
        string address
        bigint admin_id FK
    }

    LOCATION_NODE {
        bigint id PK
        bigint company_id FK
        bigint parent_id FK "nul si zone, zone parente si station"
        string node_type "zone | station"
        string name
        string mission "nullable, texte, zone ou station"
    }

    NODE_REQUIREMENT {
        bigint id PK
        bigint location_node_id FK
        string metric "temperature | puissance_electrique | debit | pression | occupation | vibration"
        string operator ">= | <= | > | < | ="
        decimal target_value
        string unit
        boolean enabled
    }

    ENERGY_OBJECTIVE {
        bigint id PK
        bigint location_node_id FK "zone ou station, exactement une des deux"
        bigint equipment_id FK "exactement une des deux"
        string indicator "energie | puissance_moyenne"
        string operator ">= | <= | > | < | ="
        decimal target_value
        string unit "kWh | kW"
        datetime valid_from
        datetime valid_until "nul si ouverte"
    }

    ENERGY_BASELINE {
        bigint id PK
        bigint location_node_id FK "zone ou station, exactement une des deux"
        bigint equipment_id FK "exactement une des deux"
        string indicator "energie | puissance_moyenne"
        decimal reference_value
        string unit "kWh | kW"
        datetime period_start
        datetime period_end
        json reference_conditions "variables et facteurs statiques"
    }

    EQUIPMENT {
        bigint id PK
        bigint location_node_id FK
        string name
        string service "pompe, moteur, serveur..."
        json operating_parameters "debit nominal, puissance..."
    }

    SENSOR {
        bigint id PK
        bigint location_node_id FK "zone ou station, exactement une des deux"
        bigint equipment_id FK "exactement une des deux"
        string name
        string measured_quantity "temperature | puissance_electrique | debit | pression | occupation | vibration"
        string unit
        string behavior "periodique | evenementiel | interrogation | degrade"
    }

    SENSOR_THRESHOLD {
        bigint id PK
        bigint sensor_id FK
        string operator ">= | <= | > | < | ="
        decimal threshold_value
        string severity "info | warning | critical"
    }

    SENSOR_HISTORY {
        bigint id PK
        bigint sensor_id FK
        json payload_value "donnee envoyee par le capteur"
        datetime measured_at
    }

    ACTUATOR {
        bigint id PK
        bigint equipment_id FK
        json configuration "command, payload, form"
    }

    EVENT {
        bigint id PK
        bigint equipment_id FK "nullable"
        bigint location_node_id FK "nullable"
        string event_type
        string anomaly_type "energie | mission | equipement | capteur"
        datetime detected_at
    }

    EVENT_SENSOR_VALUE {
        bigint id PK
        bigint event_id FK
        bigint sensor_id FK
        json payload_value "donnee envoyee par le capteur"
    }

    SYSTEM_BEHAVIOR {
        bigint id PK
        bigint event_id FK
        bigint actuator_id FK
        string command
        string command_value
        datetime requested_at
        datetime executed_at
    }

    BEHAVIOR_TARGET {
        bigint behavior_id PK, FK
        bigint equipment_id PK, FK
    }

    USER ||--o{ COMPANY : "administers, 1 to 0..*"
    COMPANY ||--o{ LOCATION_NODE : "contains, 1 to 0..*"

    LOCATION_NODE |o--o{ LOCATION_NODE : "parent_of, 0..1 to 0..*"
    LOCATION_NODE ||--o{ EQUIPMENT : "contains, 1 to 0..*"

    LOCATION_NODE ||--o{ NODE_REQUIREMENT : "defines, 1 to 0..*"
    LOCATION_NODE |o--o{ ENERGY_OBJECTIVE : "sets, 0..1 to 0..*"
    EQUIPMENT |o--o{ ENERGY_OBJECTIVE : "sets, 0..1 to 0..*"
    LOCATION_NODE |o--o{ ENERGY_BASELINE : "establishes, 0..1 to 0..*"
    EQUIPMENT |o--o{ ENERGY_BASELINE : "establishes, 0..1 to 0..*"

    LOCATION_NODE |o--o{ SENSOR : "has, 0..1 to 0..*"
    EQUIPMENT |o--o{ SENSOR : "has, 0..1 to 0..*"
    SENSOR ||--o{ SENSOR_THRESHOLD : "defines, 1 to 0..*"
    SENSOR ||--o{ SENSOR_HISTORY : "produces, 1 to 0..*"

    EQUIPMENT ||--o{ ACTUATOR : "owns, 1 to 0..*"

    LOCATION_NODE |o--o{ EVENT : "concerns, 0..1 to 0..*"
    EQUIPMENT |o--o{ EVENT : "concerns, 0..1 to 0..*"

    EVENT ||--o{ EVENT_SENSOR_VALUE : "records, 1 to 0..*"
    SENSOR ||--o{ EVENT_SENSOR_VALUE : "provides, 1 to 0..*"

    EVENT ||--o{ SYSTEM_BEHAVIOR : "triggers, 1 to 0..*"
    ACTUATOR ||--o{ SYSTEM_BEHAVIOR : "executes, 1 to 0..*"
    SYSTEM_BEHAVIOR ||--o{ BEHAVIOR_TARGET : "targets, 1 to 0..*"
    EQUIPMENT ||--o{ BEHAVIOR_TARGET : "targeted_by, 1 to 0..*"
```

## Périmètre

| Table | Rôle | Exigence 1 |
| --- | --- | --- |
| `USER` | Compte, dont l'administrateur d'entreprise | oui |
| `COMPANY` | Entreprise virtuelle | oui |
| `LOCATION_NODE` | Zone ou station, hiérarchie et mission en texte | oui |
| `NODE_REQUIREMENT` | Besoin opérationnel chiffré de la zone ou de la station | oui |
| `ENERGY_OBJECTIVE` | Cible énergétique de l'administrateur, consommation simple | oui |
| `EQUIPMENT` | Équipement, service et paramètres de fonctionnement | oui |
| `SENSOR` | Capteur virtuel, grandeur mesurée et comportement | oui |
| `SENSOR_THRESHOLD` | Seuil d'alerte d'un capteur, plusieurs par capteur | oui |
| `ACTUATOR` | Actionneur porté par un équipement, configuration JSON | oui |
| `ENERGY_BASELINE` | Référence énergétique calculée sur une période | non |
| `SENSOR_HISTORY` | JSON envoyé par le capteur | non |
| `EVENT` | Événement ou anomalie | non |
| `EVENT_SENSOR_VALUE` | JSON de capteur lié à un événement | non |
| `SYSTEM_BEHAVIOR` | Commande demandée puis exécutée | non |
| `BEHAVIOR_TARGET` | Équipements visés par un comportement | non |

## Lecture pour l'exigence 1

Une entreprise a exactement un administrateur (`COMPANY.admin_id`). Un même utilisateur peut administrer plusieurs entreprises.

Une entreprise possède une à plusieurs zones (`COMPANY` vers `LOCATION_NODE`). Une zone a `node_type = zone` et `parent_id` nul. Une zone possède zéro à plusieurs stations. Chaque station a exactement une zone parente, de la même entreprise, et n'a pas d'enfant. `node_type` ne vaut que `zone` ou `station`.

`mission` est un texte nullable. Une zone et une station peuvent chacune en avoir un. Le texte décrit le rôle du nœud. Il ne porte ni seuil ni valeur. `EVENT.anomaly_type` vaut `energie`, `mission`, `equipement` ou `capteur`.

Un besoin opérationnel est une ligne de `NODE_REQUIREMENT`. Exemple : débit `>=` 80 m³/h. `metric` reprend une grandeur mesurée : `temperature`, `puissance_electrique`, `debit`, `pression`, `occupation` ou `vibration`. `operator` vaut `>=`, `<=`, `>`, `<` ou `=`. `enabled` dit si le besoin compte. La valeur observée est calculée par l'application à partir des capteurs du nœud et de ses équipements. Une série de pompes, par exemple, se juge sur les débits de ces capteurs. Le diagramme ne décrit pas la formule.

La cible énergétique suit l'ISO 50001:2018. `ENERGY_OBJECTIVE` est la cible chiffrée (energy target, §3.4.15) : une amélioration mesurable de la performance énergétique. L'indicateur (EnPI, §3.4.4) est une consommation simple, `energie` (kWh sur la période) ou `puissance_moyenne` (kW). `unit` vaut `kWh` ou `kW`. `valid_until` est nul quand la cible reste ouverte. Le périmètre est une zone, une station, ou un équipement. Exactement une des deux clés est renseignée. L'équipement est alors l'usage énergétique visé.

Un équipement appartient à une seule zone ou station. Son type métier (pompe, moteur, serveur, lampe) est le champ `service`. Ses paramètres de fonctionnement sont le JSON `operating_parameters` :

```json
{ "debit_nominal": 80, "puissance": 15 }
```

Un capteur est posé soit sur une zone ou une station (`location_node_id`), soit sur un équipement (`equipment_id`). Exactement une des deux clés est renseignée. `measured_quantity` vaut `temperature`, `puissance_electrique`, `debit`, `pression`, `occupation` ou `vibration`. `behavior` vaut `periodique`, `evenementiel`, `interrogation` ou `degrade`.

Un seuil est une ligne de `SENSOR_THRESHOLD`. Un capteur en a plusieurs. Le seuil dépend de la grandeur du capteur. `severity` vaut `info`, `warning` ou `critical`. Le seuil déclenche l'alerte. Le besoin juge la mission opérationnelle. Les deux peuvent reprendre le même chiffre, par exemple 80, chacun de son côté.

Un actionneur est porté par un seul équipement (`ACTUATOR.equipment_id`). Sa configuration JSON décrit la commande, le payload et la forme :

```json
{ "command": "ON", "payload": {}, "form": "" }
```

Un comportement peut viser plusieurs équipements, y compris d'autres que l'équipement porteur. Ces cibles sont les lignes de `BEHAVIOR_TARGET`. L'entreprise d'un événement se déduit du nœud, ou de l'équipement puis de son nœud. `SENSOR_HISTORY.payload_value` et `EVENT_SENSOR_VALUE.payload_value` sont le JSON envoyé par le capteur. `SYSTEM_BEHAVIOR.command_value` est le paramètre de la commande.

Avant d'exécuter une commande, l'application la refuse si elle rendrait faux un `NODE_REQUIREMENT` activé du nœud de chaque équipement visé. Aucune table ne stocke cette vérification.

## Énergie et historique

`ENERGY_BASELINE` est la référence énergétique (EnB, ISO 50001:2018 §3.4.7) : la consommation du même `indicator` sur une période donnée. `indicator` est le même texte que sur la cible (`energie` ou `puissance_moyenne`). Il n'y a pas de clé étrangère entre les deux tables. Une référence peut exister avant qu'une cible porte le même indicateur.

`reference_value` est calculé depuis `SENSOR_HISTORY` entre `period_start` et `period_end`, puis la ligne est enregistrée. Les capteurs de `puissance_electrique` du nœud ou de l'équipement alimentent ce calcul. `reference_conditions` garde les variables et les facteurs statiques de la période, dont la mission et les équipements installés :

```json
{ "mission": "pompage", "debit_moyen": 80, "equipements": ["pompe-1", "pompe-2"] }
```

Quand la mission ou les équipements changent, une nouvelle ligne de référence est enregistrée pour la nouvelle période. Les lignes précédentes restent.

La performance énergétique compare la consommation courante à `reference_value`, et à `target_value` quand une cible a le même `indicator` sur le même périmètre. Au-dessus de la référence, ou au-dessus de la cible, la consommation est excessive pour les conditions enregistrées.

## Agent neuronal

L'agent reçoit un nœud, puis les signaux. Le schéma est le même pour une pompe, un moteur ou un serveur : le type de machine est la valeur `EQUIPMENT.service`, les grandeurs et les seuils sont ceux des capteurs. Aucune table ne dépend d'un type de machine.

Premier envoi, la configuration du nœud :

| Donnée envoyée | Lecture |
| --- | --- |
| Mission | `LOCATION_NODE.mission` |
| Besoins | `NODE_REQUIREMENT` activés du nœud |
| Niveau d'énergie de la mission | consommation courante des capteurs `puissance_electrique`, plus `ENERGY_OBJECTIVE` et `ENERGY_BASELINE` du même `indicator` sur ce nœud |
| Machines | `EQUIPMENT` du nœud, avec `service` et `operating_parameters` |
| Capteurs | `SENSOR` du nœud et de ses équipements, avec `SENSOR_THRESHOLD` |
| Actions possibles | `ACTUATOR.configuration` de chaque équipement |

Une zone emporte aussi ses stations : missions, besoins, équipements, capteurs et actionneurs. Le niveau d'énergie d'un équipement part avec la machine quand une cible ou une référence est posée sur cet équipement. C'est ce qui désigne la machine en surconsommation.

Deuxième envoi, les signaux : `SENSOR_HISTORY.payload_value` et `measured_at` de ces capteurs.

L'agent classe chaque anomalie dans `EVENT.anomaly_type` :

- `energie` : la consommation du nœud ou d'une machine dépasse sa référence ou sa cible.
- `mission` : un besoin activé est faux.
- `equipement` : le comportement d'une machine s'écarte du fonctionnement attendu.
- `capteur` : la mesure est incohérente, manquante, ou le capteur est `degrade`.

La cause est le capteur, et l'équipement quand le capteur est posé sur une machine.

Le retour s'écrit dans les tables déjà prévues. `EVENT` porte le nœud ou l'équipement, `event_type` et `anomaly_type`. `EVENT_SENSOR_VALUE` garde les signaux retenus comme cause. Si une action est possible sans rendre un besoin activé faux, `SYSTEM_BEHAVIOR` enregistre la commande de l'`ACTUATOR`, et `BEHAVIOR_TARGET` les équipements visés. Éteindre est une commande présente dans `ACTUATOR.configuration`, par exemple `OFF`.

## Contraintes

Ces règles sont décidées. Le diagramme ne les impose pas à lui seul ; PostgreSQL les portera dans le schéma.

- **Capteur.** Exactement une des deux clés : `(location_node_id IS NULL) <> (equipment_id IS NULL)`. Le nœud, s'il est renseigné, est une zone ou une station.
- **Hiérarchie.** Une zone a `parent_id` nul. Une station a pour parent une zone de la même entreprise. Une station n'a pas d'enfant. `node_type` vaut `zone` ou `station`.
- **Mission.** Texte nullable. Une zone et une station peuvent chacune en porter un.
- **Besoin.** `metric` est une grandeur mesurée. `operator` vaut `>=`, `<=`, `>`, `<` ou `=`. Le calcul de la valeur observée est hors du schéma.
- **Énergie.** Sur `ENERGY_OBJECTIVE` et sur `ENERGY_BASELINE`, exactement une des deux clés : `(location_node_id IS NULL) <> (equipment_id IS NULL)`. `indicator` vaut `energie` ou `puissance_moyenne`. La cible et la référence se comparent quand ce texte et le périmètre coïncident.
- **Seuil.** `severity` vaut `info`, `warning` ou `critical`. `operator` vaut `>=`, `<=`, `>`, `<` ou `=`.
- **Anomalie.** `anomaly_type` vaut `energie`, `mission`, `equipement` ou `capteur`.
