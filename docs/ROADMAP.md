# Feuille de route — Marketing Studio

## Socle validé

- Phase SEO fondations, données GSC réelles, persistance, dashboard, validations et pilotage Devin ACP : validés dans `docs/PROJECT_STATUS.md`.
- Connexion Google Ads et Keyword Planner en lecture seule : validée et conservée.
- Isolation Windows/WFP : **abandonnée comme dépendance runtime** par décision propriétaire ; artefacts archivés, restauration séparée uniquement si un jour explicitement demandée.

## Module Google Ads V1 — état actuel

### Terminé

- Synchronisation lecture seule et historique SQLite sans doublons.
- Dashboard performance avec graphiques, filtres, états vides et actualisation.
- Recherche Keyword Planner persistée avec volumes, concurrence et enchères estimées.
- Jointure honnête SEO/Ads et recommandations dans le système de validations.
- Assistant de préparation Search validé, brouillons versionnés, reprise et relecture humaine locale.
- Chemin de création contrôlée préparé : validation stricte, budget plafonné backend, journal, validate_only/PAUSED prévus, écriture bloquée par politique.
- Suivi de rentabilité différenciant plateforme et faits business, avec checklist de mesure.
- Skills Claude Ads exécutables, analyses non mutatives et intégration au plan quotidien.

### Verrou volontaire actif

Aucune campagne réelle, activation, validate_only distant, modification de budget ou dépense sans décision explicite du propriétaire. `ads_write_policy.write_enabled` reste à 0.

## Prochaines étapes prioritaires

1. **Recette produit V1 par le propriétaire**
   - Parcourir Performance, Recherche, Assistant, Brouillons et Rentabilité.
   - Décider si le groupe unique guidé suffit pour les premières campagnes ou si l'édition multi-groupes doit être priorisée.

2. **Mesure business avant optimisation**
   - Documenter/préparer la configuration conversion Google Ads, consentement, déduplication et réconciliation abonnements payants.
   - Ne modifier ni le site production ni les tags sans validation humaine.
   - Brancher une source vérifiable de paiements/abonnements avant toute conclusion de rentabilité.

3. **Extension interface de préparation**
   - Groupes d'annonces multiples dans l'assistant.
   - Suggestions de titres/descriptions fondées sur preuves, avec contrôle anti-promesses.
   - Reprendre les ciblages géographiques/langues depuis une référence Google validée plutôt qu'une liste courte.

4. **Recette contrôlée de création — uniquement après autorisation explicite**
   - Provisionner hors code l'autorisation d'écriture et sa note d'audit.
   - Tester d'abord `validate_only` sur un brouillon relu.
   - Puis, seulement si le propriétaire confirme, créer en statut PAUSED, vérifier l'état distant et journaliser.
   - L'activation effective resterait une décision séparée.

5. **Optimisation et correction continue**
   - Comparaisons hebdomadaires de snapshots compatibles.
   - Recommandations réversibles avec hypothèses, risques, rollback et validation humaine.
   - Boucle ANALYSER → AGIR → MESURER → CORRIGER intégrée aux missions Devin existantes.

## Hors périmètre volontaire de la V1

- Meta, Microsoft, LinkedIn, TikTok, Shopping, Performance Max, YouTube et formats avancés.
- Automatisation d'enchères ou de budgets.
- Modification automatique du site de production ou des systèmes de consentement/paiement.
- Nouvelle infrastructure d'isolation système Windows.
