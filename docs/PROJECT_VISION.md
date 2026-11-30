# Vision — Marketing Studio

## Mission

Construire un studio SEO intelligent, modulaire, évolutif et piloté par Devin SWE, implémentant
la boucle d'amélioration continue : **ANALYSER → AGIR → MESURER → CORRIGER → RECOMMENCER**.

## Premier projet géré

- **Nom** : Vintalyze — https://vintalyze.fr
- **Activité** : SaaS pour vendeurs Vinted (analyse de boutiques, étude de marché, gestion
  commerciale, synchronisation et publication d'annonces)
- **Marché** : France, langue française
- **Objectif** : visibilité Google accrue → trafic qualifié → utilisateurs/abonnés

## Principes directeurs

1. **Multi-projets par conception** : chaque site a son contexte, ses données, ses identifiants,
   sa stratégie et son historique isolés dans `clients/<nom>/`. Aucune logique codée en dur pour Vintalyze.
2. **Données réelles ou rien** : aucune donnée simulée présentée comme réelle. Toute analyse
   cite ses preuves. Fixtures clairement marquées.
3. **Réutilisation maximale** : composants open source audités et adaptés plutôt que redéveloppement.
4. **Budget externe nul par défaut** : aucune API payante sans autorisation explicite.
5. **Lecture seule par défaut** : aucune publication/modification de Vintalyze sans validation humaine.
6. **Mémoire permanente** : SQLite + documents `docs/` — une nouvelle session Devin doit pouvoir
   reprendre le travail sans la conversation précédente.
7. **Moteur avant interface** : le dashboard (phase 5) expose un moteur fonctionnel, il ne masque
   pas son absence.

## Périmètre MVP

Référencement naturel Google, Google Search Console (lecture seule), mots-clés, intentions de
recherche, analyse concurrentielle, audits techniques, optimisation de pages existantes, articles
SEO, maillage interne, suivi de performances, historique des actions, missions SEO.

## Exclus du MVP

Réseaux sociaux, email marketing, CRM, publicité payante, automatisation marketing généraliste,
facturation, infrastructure SaaS publique, optimisation pour moteurs IA comme objectif indépendant.
