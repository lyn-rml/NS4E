# NS4E — Objectifs recadrés : simulateur virtuel

La fiche sujet UV 6.1 (2026-2027) prévoit une maquette physique à base de cartes Arduino. Le projet la remplace par un **simulateur virtuel** : une interface où l'on décrit une entreprise (zones, stations, machines, capteurs, actionneurs) et un moteur qui produit les mesures de ces capteurs virtuels. Le reste de la fiche ne change pas : méthodologie générique, architecture neuro-symbolique, démonstration de bout en bout.

## Ce qui change, ce qui reste

| Fiche d'origine | Version virtuelle |
| --- | --- |
| Maquette multi-procédés en cartes Arduino (Uno/Mega/ESP32) | Entreprise virtuelle décrite dans l'interface web, stockée en base |
| Capteurs physiques : courant, température, débit | Capteurs virtuels : mêmes grandeurs, comportement configurable (périodique, événementiel, interrogation, dégradé) |
| Actionneurs physiques : relais, moteurs | Actionneurs virtuels : commandes (`ON`, `OFF`, consigne) reçues par le simulateur |
| Firmware C++ / Arduino IDE | Simulateur Java (modèle de chaque machine, bruit, dérive, pannes injectées) |
| Liaison carte-PC : série, MQTT ou Node-RED | MQTT entre simulateur et agents, sans changement côté agents |
| Une maquette = une installation figée | Plusieurs entreprises et secteurs configurables : la généricité se démontre en changeant la configuration, pas le code |
| Pannes difficiles à provoquer sur du matériel | Pannes, capteurs dégradés et surconsommations injectés à la demande, avec vérité terrain pour évaluer le diagnostic |

Le simulateur renforce l'objectif de généricité de la fiche : on instancie un secteur, puis une entreprise, par simple configuration, et on rejoue les mêmes scénarios autant de fois que nécessaire pour entraîner et évaluer les modèles.

## Objectifs

1. **État de l'art.** IA neuro-symbolique ; diagnostic énergétique industriel (ISO 50001, ISO 50002-1) ; simulateurs et jumeaux numériques pour l'énergie. *Inchangé, avec un volet simulation ajouté.*
2. **Typologie des secteurs.** Procédés continus ou discontinus, postes de consommation types, indicateurs de performance. Chaque famille devient un **gabarit de configuration** du simulateur (par exemple : station de pompage, chambre froide, ligne de production, salle serveurs).
3. **Méthodologie générique de diagnostic.** Indépendante du secteur et du pays : référence (EnB), indicateurs (EnPI), cibles, détection des écarts, plan d'action, mesure, correction. Elle s'applique à toute entreprise décrite dans le simulateur.
4. **Architecture neuro-symbolique.** Six agents : perception, diagnostic neuronal, raisonnement symbolique, optimisation (solveurs sous contraintes), exécution, supervision. Une action n'est exécutée que si les besoins de la mission restent tenus, et chaque décision est expliquée.
5. **Simulateur virtuel de démonstration** *(remplace le prototype Arduino).*
   - Interface entreprise : créer zones, stations, machines, capteurs, seuils, actionneurs, missions, besoins et cibles d'énergie.
   - Moteur de simulation : mesures réalistes par machine, réponse aux commandes des actionneurs, injection de pannes, de capteurs dégradés et de surconsommations.
   - Supervision en temps réel : mesures, état des machines, respect des besoins, alertes.
   - Chaîne complète appliquée de bout en bout : perception, diagnostic, décision, action, vérification.

## Livrables

1. **Rapport** : méthodologie générique de diagnostic énergétique, adaptable à un secteur puis à une entreprise.
2. **Plateforme NS4E** : interface de configuration et de supervision, simulateur virtuel, pipeline neuro-symbolique démontré sur le scénario de la station de pompage (README), puis sur au moins un second secteur pour prouver la généricité.

## Étapes

| # | Étape | Contenu | User stories |
| --- | --- | --- | --- |
| 1 | **Schéma de données** | Schéma PostgreSQL figé, contraintes, jeu de démonstration | US-01 à US-09 (données) |
| 2 | Configuration web | API FastAPI + écrans Angular pour décrire l'entreprise | US-01 à US-09 |
| 3 | Simulateur | Moteur Java, publication MQTT, scénarios normal / panne / dégradé / excès | US-18 à US-23 |
| 4 | Perception et supervision | Agent de perception, historique, tableau de bord temps réel, alertes | US-24 à US-28 |
| 5 | Management de l'énergie | Référence, cibles, EnPI, comparaison, classement des machines | US-10 à US-17 |
| 6 | Diagnostic neuronal | Détection des quatre types d'anomalies sur les données simulées | US-29 à US-35 |
| 7 | Raisonnement et optimisation | Règles, vérification des besoins, solveur, explications | US-36 à US-40 |
| 8 | Exécution et boucle | Validation ou mode automatique, mesure avant / après, rapport | US-41 à US-50 |

L'étape 1 est faite : voir [db/](db/).

## Matériel et logiciel

- **Matériel** : un poste avec GPU pour l'entraînement ; plus de cartes Arduino ni de capteurs physiques.
- **Logiciel** : Angular, FastAPI, PostgreSQL, Java (simulateur), broker MQTT (Mosquitto) ; Python (scikit-learn, PyTorch) pour le neuronal ; Clingo, Z3, OR-Tools CP-SAT pour le symbolique et l'optimisation ; Git.
