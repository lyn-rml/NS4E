# Modèle de données NS4E (v2)

Cible de persistance : **PostgreSQL 17**. Le schéma physique est dans `database/init/01_schema.sql`. La version 2 applique les 45 changements approuvés de la revue table par table ([database-changes.md](database-changes.md)). Les numéros entre parenthèses (« ch. 8 ») renvoient à cette revue.

17 tables : les 15 tables métier, la table de référence `measured_quantity` (ch. 11) et `login_code` (connexion par code e-mail). La table `USER` s'appelle `app_user`, car `user` est un mot réservé de PostgreSQL (ch. 1).

L'exigence 1 couvre la modélisation et la configuration d'une entreprise virtuelle. La génération des mesures, la détection d'anomalies et l'exécution des décisions sont prévues par les exigences suivantes : leurs tables sont dans le diagramme, hors du périmètre de configuration.

## Diagramme entité-association

```mermaid
erDiagram
    MEASURED_QUANTITY {
        string code PK "debit, pression, energie..."
        string unit "m3/h, bar, kWh..."
        string category "mesure | indicateur_energie"
    }

    USER {
        bigint id PK
        string username "nom affiché"
        string email UK "unique sans tenir compte des majuscules"
        string password_hash
    }

    COMPANY {
        bigint id PK
        string name "unique par admin"
        string address "nullable"
        bigint admin_id FK "obligatoire"
    }

    LOCATION_NODE {
        bigint id PK
        bigint company_id FK
        bigint parent_id FK "nul si zone, zone parente de la même entreprise si station"
        string node_type "zone | station"
        string name "unique parmi ses frères"
        string mission "nullable, texte"
    }

    NODE_REQUIREMENT {
        bigint id PK
        bigint location_node_id FK
        string metric FK "grandeur de catégorie mesure"
        string operator ">= | <= | > | <"
        decimal target_value "dans l'unité de la grandeur"
        string aggregation "sum | avg | min | max"
        boolean enabled
    }

    ENERGY_OBJECTIVE {
        bigint id PK
        bigint location_node_id FK "exactement une des deux"
        bigint equipment_id FK "exactement une des deux"
        string indicator FK "energie | puissance_moyenne"
        decimal target_value "consommation <= cible"
        string period "jour | semaine | mois | an"
        datetime valid_from
        datetime valid_until "nul si ouverte"
    }

    ENERGY_BASELINE {
        bigint id PK
        bigint location_node_id FK "exactement une des deux"
        bigint equipment_id FK "exactement une des deux"
        string indicator FK
        decimal reference_value
        string period "jour | semaine | mois | an"
        datetime period_start
        datetime period_end
        json reference_conditions
    }

    EQUIPMENT {
        bigint id PK
        bigint location_node_id FK
        string name "unique dans son nœud"
        string service "pompe | moteur | serveur | lampe | autre"
        json operating_parameters "clés = grandeurs, puissance_electrique obligatoire"
    }

    SENSOR {
        bigint id PK
        bigint location_node_id FK "exactement une des deux"
        bigint equipment_id FK "exactement une des deux"
        string name
        string external_id UK "nom connu de l'appareil"
        string measured_quantity FK "grandeur de catégorie mesure"
        string behavior "periodique | evenementiel | interrogation"
        boolean degraded
        int sampling_interval_s "obligatoire si periodique"
    }

    SENSOR_THRESHOLD {
        bigint id PK
        bigint sensor_id FK
        string operator ">= | <= | > | <"
        decimal threshold_value
        string severity "info | warning | critical"
        boolean enabled
    }

    SENSOR_HISTORY {
        bigint id PK
        bigint sensor_id FK
        decimal value "nul si message illisible"
        json payload "message brut du capteur"
        datetime measured_at
    }

    ACTUATOR {
        bigint id PK
        bigint equipment_id FK
        string name
        string external_id UK
        json configuration "liste de commandes"
    }

    EVENT {
        bigint id PK
        bigint equipment_id FK "exactement une des deux"
        bigint location_node_id FK "exactement une des deux"
        string event_type "alerte_seuil | anomalie"
        string anomaly_type "energie | mission | equipement | capteur"
        bigint threshold_id FK "seuil franchi, si alerte"
        datetime detected_at
        datetime resolved_at "nul si ouvert"
        decimal estimated_impact_kwh
        string description
    }

    EVENT_SENSOR_VALUE {
        bigint event_id PK, FK
        bigint sensor_history_id PK, FK
    }

    SYSTEM_BEHAVIOR {
        bigint id PK
        bigint event_id FK
        bigint actuator_id FK
        string command
        json command_value
        string status "proposee | validee | refusee | executee | echec"
        string mode "manuel | automatique"
        string reason
        decimal estimated_saving_kwh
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
    MEASURED_QUANTITY ||--o{ NODE_REQUIREMENT : "measures, 1 to 0..*"
    LOCATION_NODE |o--o{ ENERGY_OBJECTIVE : "sets, 0..1 to 0..*"
    EQUIPMENT |o--o{ ENERGY_OBJECTIVE : "sets, 0..1 to 0..*"
    MEASURED_QUANTITY ||--o{ ENERGY_OBJECTIVE : "indicator, 1 to 0..*"
    LOCATION_NODE |o--o{ ENERGY_BASELINE : "establishes, 0..1 to 0..*"
    EQUIPMENT |o--o{ ENERGY_BASELINE : "establishes, 0..1 to 0..*"
    MEASURED_QUANTITY ||--o{ ENERGY_BASELINE : "indicator, 1 to 0..*"

    LOCATION_NODE |o--o{ SENSOR : "has, 0..1 to 0..*"
    EQUIPMENT |o--o{ SENSOR : "has, 0..1 to 0..*"
    MEASURED_QUANTITY ||--o{ SENSOR : "measures, 1 to 0..*"
    SENSOR ||--o{ SENSOR_THRESHOLD : "defines, 1 to 0..*"
    SENSOR ||--o{ SENSOR_HISTORY : "produces, 1 to 0..*"

    EQUIPMENT ||--o{ ACTUATOR : "owns, 1 to 0..*"

    LOCATION_NODE |o--o{ EVENT : "concerns, 0..1 to 0..*"
    EQUIPMENT |o--o{ EVENT : "concerns, 0..1 to 0..*"
    SENSOR_THRESHOLD |o--o{ EVENT : "crossed_by, 0..1 to 0..*"

    EVENT ||--o{ EVENT_SENSOR_VALUE : "caused_by, 1 to 0..*"
    SENSOR_HISTORY ||--o{ EVENT_SENSOR_VALUE : "explains, 1 to 0..*"

    EVENT ||--o{ SYSTEM_BEHAVIOR : "triggers, 1 to 0..*"
    ACTUATOR ||--o{ SYSTEM_BEHAVIOR : "executes, 1 to 0..*"
    SYSTEM_BEHAVIOR ||--o{ BEHAVIOR_TARGET : "targets, 1 to 0..*"
    EQUIPMENT ||--o{ BEHAVIOR_TARGET : "targeted_by, 1 to 0..*"
```

`LOGIN_CODE` (code de connexion par e-mail) ne fait pas partie du modèle métier et n'apparaît pas dans le diagramme : un code à 6 chiffres, valable 10 minutes, 5 essais, dont seule une empreinte HMAC est stockée.

## Périmètre

| Table | Rôle | Exigence 1 |
| --- | --- | --- |
| `MEASURED_QUANTITY` | Grandeurs et leurs unités, en un seul endroit | oui |
| `USER` (`app_user`) | Compte, dont l'administrateur d'entreprise | oui |
| `COMPANY` | Entreprise virtuelle | oui |
| `LOCATION_NODE` | Zone ou station, hiérarchie et mission en texte | oui |
| `NODE_REQUIREMENT` | Besoin opérationnel chiffré de la zone ou de la station | oui |
| `ENERGY_OBJECTIVE` | Cible énergétique, consommation simple par période | oui |
| `EQUIPMENT` | Équipement, type et paramètres de fonctionnement | oui |
| `SENSOR` | Capteur virtuel, grandeur, mode d'envoi, état | oui |
| `SENSOR_THRESHOLD` | Seuil d'alerte d'un capteur | oui |
| `ACTUATOR` | Actionneur porté par un équipement, liste de commandes | oui |
| `ENERGY_BASELINE` | Référence énergétique calculée sur une période | non |
| `SENSOR_HISTORY` | Mesures : valeur extraite et message brut | non |
| `EVENT` | Alerte de seuil ou anomalie | non |
| `EVENT_SENSOR_VALUE` | Lien entre un événement et les mesures qui l'expliquent | non |
| `SYSTEM_BEHAVIOR` | Action proposée, validée ou refusée, puis exécutée | non |
| `BEHAVIOR_TARGET` | Équipements visés par une action | non |
| `LOGIN_CODE` | Code de connexion envoyé par e-mail | non |

## Lecture pour l'exigence 1

Une entreprise a exactement un administrateur (`COMPANY.admin_id`, obligatoire). Un même utilisateur peut administrer plusieurs entreprises, mais pas deux du même nom. On se connecte avec l'e-mail ; il est unique sans tenir compte des majuscules.

Une entreprise possède **zéro à plusieurs** zones : elle est créée (US-01) avant ses zones (US-02). Une zone a `node_type = zone` et `parent_id` nul. Une zone possède zéro à plusieurs stations. Chaque station a exactement une zone parente, de la même entreprise, et n'a pas d'enfant. Deux nœuds frères ne portent pas le même nom.

`mission` est un texte nullable. Il décrit le rôle du nœud et ne porte ni seuil ni valeur : ce sont les besoins qui portent les chiffres.

**Unités.** Une grandeur (`MEASURED_QUANTITY`) a un code, une unité et une catégorie. Aucune autre table n'a de colonne d'unité : un besoin sur `debit` est en m3/h, une cible sur `energie` en kWh. Les mesures (`mesure`) et les indicateurs d'énergie (`indicateur_energie`) ne se mélangent pas : une clé étrangère composite vérifie le code et sa catégorie.

| code | unité | catégorie |
| --- | --- | --- |
| `temperature` | °C | mesure |
| `puissance_electrique` | kW | mesure |
| `debit` | m3/h | mesure |
| `pression` | bar | mesure |
| `occupation` | personnes | mesure |
| `vibration` | mm/s | mesure |
| `energie` | kWh | indicateur_energie |
| `puissance_moyenne` | kW | indicateur_energie |

Un besoin opérationnel est une ligne de `NODE_REQUIREMENT`. Exemple : débit `>=` 80 (m3/h). `operator` vaut `>=`, `<=`, `>` ou `<` : pas de `=`, une mesure décimale n'est presque jamais exactement égale (ch. 12). `aggregation` dit comment les capteurs du nœud et de ses équipements donnent la valeur observée (ch. 13) : `sum` pour le débit de plusieurs pompes, `min` pour une pression qu'aucun point ne doit perdre. `enabled` dit si le besoin compte.

La cible énergétique suit l'ISO 50001:2018. `ENERGY_OBJECTIVE` est la cible chiffrée (§3.4.15) : la consommation réelle doit rester **inférieure ou égale** à `target_value` (ch. 17), mesurée sur une `period` (jour, semaine, mois, an, ch. 18), pendant la validité (`valid_from`, `valid_until` nul si ouverte). L'indicateur (EnPI, §3.4.4) est `energie` (kWh) ou `puissance_moyenne` (kW). Le périmètre est un nœud ou un équipement. Deux cibles identiques sur tous les points (périmètre, indicateur, période) ne se chevauchent pas dans le temps (ch. 19) : pour changer une cible, on clôt l'ancienne et on crée la nouvelle.

Un équipement appartient à une seule zone ou station. Son type (`service`) vient d'une liste fixe : `pompe`, `moteur`, `serveur`, `lampe`, `autre` (ch. 21 ; `autre` est la machine « type libre » de la maquette 5). Ses paramètres de fonctionnement sont un objet JSON dont les clés sont des codes de grandeur, dans leur unité ; `puissance_electrique` est obligatoire (ch. 22) :

```json
{ "puissance_electrique": 15, "debit": 40, "pression": 2.5 }
```

Un capteur est posé soit sur un nœud, soit sur un équipement. Il a un `name` lisible et un `external_id` unique : le nom que l'appareil (simulateur, carte) connaît (ch. 24). Les topics MQTT, eux, utilisent les identifiants de la base. `behavior` dit comment il envoie : `periodique`, `evenementiel` ou `interrogation` ; `degraded` dit s'il fonctionne (ch. 25). Un capteur périodique a un `sampling_interval_s`, les autres non (ch. 26).

Un seuil est une ligne de `SENSOR_THRESHOLD`, dans l'unité de la grandeur du capteur. Un capteur a au plus un seuil par couple (`severity`, `operator`) : un seuil haut et un seuil bas restent possibles (ch. 28). `enabled` permet de le faire taire sans le supprimer. Le seuil déclenche l'alerte ; le besoin juge la mission. Les deux peuvent reprendre le même chiffre, chacun de son côté.

Un actionneur est porté par un seul équipement. Il a un `name` et un `external_id` unique, comme un capteur. Sa configuration est une **liste** de commandes (ch. 32) ; `form` est le contrôle affiché (`button` ou `slider`), `payload` décrit la valeur acceptée :

```json
{ "commands": [
    { "command": "ON",  "form": "button" },
    { "command": "OFF", "form": "button" },
    { "command": "SET_SPEED", "form": "slider", "payload": { "min": 0, "max": 100, "unit": "%" } }
] }
```

**Règles de l'application** (non portées par le schéma) : `SYSTEM_BEHAVIOR.command` est une des commandes de l'actionneur et sa valeur respecte son `payload` ; un seuil `critical` est plus loin que le `warning` ; l'équipement qui porte l'actionneur fait toujours partie des cibles (`BEHAVIOR_TARGET`), pour que les besoins de son nœud soient vérifiés. Avant d'exécuter une commande, l'application la refuse si elle rendrait faux un `NODE_REQUIREMENT` activé du nœud de chaque équipement visé.

## Énergie et historique

`ENERGY_BASELINE` est la référence énergétique (EnB, §3.4.7) : la consommation du même `indicator`, exprimée par la même `period` que la cible, sur une période passée **fermée** (`period_start`, `period_end`, ch. 33-34). Une référence peut exister avant qu'une cible porte le même indicateur. Deux références identiques ne se chevauchent pas (ch. 35) ; la référence courante est celle dont `period_end` est la plus récente.

`reference_value` est calculé depuis `SENSOR_HISTORY.value` entre `period_start` et `period_end`. Les capteurs de `puissance_electrique` du nœud ou de l'équipement alimentent ce calcul. `reference_conditions` garde les facteurs statiques de la période, dont la mission et les équipements en marche :

```json
{ "mission": "pompage d'eau", "debit_moyen": 80, "equipements": ["Pompe 1", "Pompe 2"] }
```

Quand la mission ou les équipements changent, une nouvelle référence est enregistrée pour la nouvelle période. Les lignes précédentes restent.

`SENSOR_HISTORY` garde chaque message : `value` est le nombre extrait (nul si le message est illisible, signe d'une anomalie capteur), `payload` le message brut (ch. 37). L'index (`sensor_id`, `measured_at`) sert la requête « ce capteur entre deux dates » (ch. 36).

La performance énergétique compare la consommation courante à `reference_value`, et à `target_value` quand une cible a le même `indicator`, la même `period` et le même périmètre.

## Agent neuronal

L'agent reçoit un nœud, puis les signaux. Le schéma est le même pour une pompe, un moteur ou un serveur : le type de machine est la valeur `EQUIPMENT.service`, les grandeurs et les seuils sont ceux des capteurs.

Premier envoi, la configuration du nœud (`GET /api/v1/nodes/{id}/config`) :

| Donnée envoyée | Lecture |
| --- | --- |
| Mission | `LOCATION_NODE.mission` |
| Besoins | `NODE_REQUIREMENT` du nœud, avec unité et agrégation |
| Niveau d'énergie | `ENERGY_OBJECTIVE` en vigueur et `ENERGY_BASELINE` du nœud |
| Machines | `EQUIPMENT` du nœud, avec `service`, `operating_parameters`, et leurs cibles et références |
| Capteurs | `SENSOR` du nœud et de ses équipements, avec unité, intervalle et `SENSOR_THRESHOLD` |
| Actions possibles | `ACTUATOR.configuration` de chaque équipement |

Une zone emporte aussi ses stations. Le niveau d'énergie d'un équipement part avec la machine quand une cible ou une référence est posée sur lui : c'est ce qui désigne la machine en surconsommation.

Deuxième envoi, les signaux : `SENSOR_HISTORY.value` et `measured_at` de ces capteurs.

L'agent écrit un `EVENT` de type `anomalie` et classe l'anomalie dans `anomaly_type` :

- `energie` : la consommation du nœud ou d'une machine dépasse sa référence ou sa cible.
- `mission` : un besoin activé est faux.
- `equipement` : le comportement d'une machine s'écarte du fonctionnement attendu.
- `capteur` : la mesure est incohérente, manquante, ou le capteur est `degraded`.

Il y ajoute `estimated_impact_kwh` (pour prioriser, US-35) et `description` (l'explication, US-33, US-40). Une alerte de seuil est un `EVENT` de type `alerte_seuil`, avec le seuil franchi (`threshold_id`). `resolved_at` est rempli quand l'anomalie est résolue (US-48).

`EVENT_SENSOR_VALUE` relie l'événement aux mesures retenues comme cause, sans les recopier (ch. 41). Si une action est possible sans rendre un besoin activé faux, `SYSTEM_BEHAVIOR` enregistre la commande de l'`ACTUATOR`, avec son `status` (`proposee`, puis `validee` ou `refusee`, puis `executee` ou `echec`), son `mode` (`manuel` ou `automatique`), sa raison et l'économie estimée ; `BEHAVIOR_TARGET` liste les équipements visés.

## Contraintes

Toutes ces règles sont dans le schéma ; `database/tests/check_rules.sql` prouve qu'il refuse chaque violation.

- **Communes.** Dates en `timestamptz`, JSON en `jsonb` (objet), clés étrangères indexées. « Exactement une des deux clés » s'écrit `num_nonnulls(location_node_id, equipment_id) = 1` (capteur, cible, référence, événement).
- **Hiérarchie.** `node_type` vaut `zone` ou `station`. Une zone n'a pas de parent, une station en a un. Une clé étrangère composite (`parent_id`, `company_id`, `parent_type`) impose que le parent soit une zone de la même entreprise (ch. 8). Noms uniques entre frères (`NULLS NOT DISTINCT`).
- **Grandeurs.** `metric`, `measured_quantity` et `indicator` pointent vers `measured_quantity`, avec la bonne catégorie.
- **Besoins et seuils.** Opérateurs sans `=`. Agrégation `sum`, `avg`, `min` ou `max`. Un seuil par (capteur, sévérité, opérateur).
- **Équipement.** `service` dans la liste ; `puissance_electrique` présente et numérique ; nom unique dans son nœud.
- **Capteur.** `external_id` unique ; intervalle obligatoire si périodique, interdit sinon.
- **Actionneur.** `external_id` unique ; `configuration.commands` est une liste.
- **Énergie.** `valid_until > valid_from`, `period_end > period_start` ; pas de chevauchement (contrainte `EXCLUDE`, extension `btree_gist`). Comme `NULL = NULL` n'est pas « vrai » en SQL, la clé de périmètre non utilisée est comparée via `coalesce(..., 0)`.
- **Événement.** `alerte_seuil` sans type d'anomalie ; `anomalie` avec un type et sans seuil ; `resolved_at >= detected_at`.
- **Suppressions.** Refusées (`ON DELETE RESTRICT`) quand on perdrait des données d'un clic : entreprise qui a des zones, zone qui a des stations, nœud qui a des équipements ou des capteurs, équipement qui a des capteurs ou des actionneurs, capteur qui a un historique, actionneur qui a déjà agi, mesure qui explique un événement. En cascade pour ce qui n'a pas de sens sans son parent : besoins, cibles, références, seuils, causes et actions d'un événement, cibles d'une action. PostgreSQL signale un refus par le code `23503` ; l'API répond 409.
