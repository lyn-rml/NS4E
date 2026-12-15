# NS4E — Backlog fonctionnel V0

## Epic 1 — Configuration de l'entreprise

| ID | User Story |
|---|---|
| US-01 | En tant qu'administrateur, je veux créer mon entreprise. |
| US-02 | Je veux créer les zones de mon entreprise. |
| US-03 | Je veux ajouter des stations dans une zone. |
| US-04 | Je veux définir la mission d'une zone ou d'une station. |
| US-05 | Je veux définir les besoins opérationnels d'une mission. |
| US-06 | Je veux ajouter et configurer des équipements. |
| US-07 | Je veux ajouter et configurer des capteurs. |
| US-08 | Je veux définir les seuils des capteurs. |
| US-09 | Je veux configurer les actionneurs des équipements. |

## Epic 2 — Management énergétique (ISO)

| ID | User Story |
|---|---|
| US-10 | Je veux consulter la consommation énergétique de mon entreprise. |
| US-11 | Je veux consulter la consommation par zone, station et équipement. |
| US-12 | Je veux définir des indicateurs de performance énergétique (EnPI). |
| US-13 | Je veux établir une référence énergétique (EnB). |
| US-14 | Je veux définir des objectifs énergétiques. |
| US-15 | Je veux comparer la consommation actuelle à la référence et aux objectifs. |
| US-16 | Je veux identifier les équipements qui consomment le plus. |
| US-17 | Je veux consulter l'évolution de la performance énergétique. |

## Epic 3 — Simulation et collecte de données

| ID | User Story |
|---|---|
| US-18 | Je veux démarrer et arrêter une simulation industrielle. |
| US-19 | Je veux simuler le fonctionnement normal des équipements. |
| US-20 | Je veux simuler une panne d'un équipement. |
| US-21 | Je veux simuler un dysfonctionnement d'un capteur. |
| US-22 | Je veux simuler une utilisation excessive des équipements. |
| US-23 | Je veux enregistrer les mesures générées par les capteurs. |

## Epic 4 — Monitoring en temps réel

| ID | User Story |
|---|---|
| US-24 | Je veux visualiser les mesures des capteurs en temps réel. |
| US-25 | Je veux connaître l'état actuel des équipements. |
| US-26 | Je veux consulter l'historique des mesures. |
| US-27 | Je veux savoir si les besoins opérationnels de chaque zone sont respectés. |
| US-28 | Je veux recevoir une alerte lorsqu'un seuil est dépassé. |

## Epic 5 — Diagnostic neuronal

| ID | User Story |
|---|---|
| US-29 | Je veux détecter automatiquement les surconsommations énergétiques. |
| US-30 | Je veux détecter les comportements anormaux des équipements. |
| US-31 | Je veux détecter les anomalies des capteurs. |
| US-32 | Je veux détecter les anomalies qui affectent la mission industrielle. |
| US-33 | Je veux identifier les causes potentielles d'une surconsommation. |
| US-34 | Je veux consulter les anomalies détectées et les mesures associées. |
| US-35 | Je veux identifier les anomalies prioritaires selon leur impact énergétique. |

## Epic 6 — Raisonnement symbolique et optimisation

| ID | User Story |
|---|---|
| US-36 | Je veux connaître les actions possibles pour réduire une surconsommation. |
| US-37 | Je veux vérifier que les actions respectent les besoins opérationnels. |
| US-38 | Je veux identifier la meilleure action pour réduire la consommation. |
| US-39 | Je veux connaître l'économie énergétique estimée pour chaque action. |
| US-40 | Je veux comprendre pourquoi une action est recommandée ou refusée. |

## Epic 7 — Exécution des décisions

| ID | User Story |
|---|---|
| US-41 | Je veux pouvoir valider ou refuser une action recommandée. |
| US-42 | Je veux pouvoir activer un mode d'exécution automatique. |
| US-43 | Je veux connaître l'état d'exécution d'une action. |
| US-44 | Je veux consulter l'historique des actions exécutées. |

## Epic 8 — Supervision et amélioration continue

| ID | User Story |
|---|---|
| US-45 | Je veux comparer la consommation avant et après une action. |
| US-46 | Je veux connaître les économies énergétiques réalisées. |
| US-47 | Je veux vérifier que la mission reste respectée après une action. |
| US-48 | Je veux savoir si une anomalie a été résolue. |
| US-49 | Je veux évaluer l'efficacité des décisions du système. |
| US-50 | Je veux consulter un rapport de performance énergétique. |

## Epic 9 — Méthodologie générique et connaissances (ajoutée depuis la Fiche)

Source : Fiche, Description du sujet, Objectifs et Compétences. Ces stories ne figurent pas dans le backlog V0.

| ID | User Story | Source (Fiche) |
|---|---|---|
| US-51 | Je veux choisir le secteur industriel de mon entreprise, pour démarrer avec un diagnostic type de ce secteur. | Objectifs, puces 2 et 3 |
| US-52 | Je veux classer chaque procédé de ma zone ou station comme continu ou discontinu. | Objectifs, puce 2 |
| US-53 | Je veux que le système regroupe les équipements qui ont une signature de consommation semblable. | Approche (clusterisation) |
| US-54 | Je veux importer des historiques de mesures réelles (compteurs, supervision) à la place du simulateur. | Matériel (données réelles ou simulées), Objectif 5 |
| US-55 | Je veux que les options d'optimisation soient calculées par un solveur sous contraintes de mission, pour pouvoir les vérifier. | Objectifs, puce 4 |
| US-56 | Je veux consulter les règles métier et les contraintes modélisées pour mon entreprise. | Compétences (modélisation de connaissances métier) |
| US-57 | Je veux obtenir un état des lieux énergétique au format de l'audit ISO 50002-1. | Objectifs, puce 1 ; Références (ISO 50002-1) |
