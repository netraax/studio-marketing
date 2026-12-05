---
name: influencer-analysis
description: Analyse commerciale structurée d'un influenceur pour une marque, sans inventer les données manquantes.
triggers:
  - model
---

# Analyse commerciale d'influenceur

Applique d'abord les principes `influencer-core`.

## Étapes

1. Résumer le profil à partir des données réellement collectées : thématiques,
   formats, ancienneté apparente, volume, langue, pays si disponible.
2. Évaluer la pertinence pour la marque : recoupement audience/produit, contenu,
   langue, angle naturel, signaux de maturité commerciale.
3. Identifier les fonctionnalités réellement documentées du SaaS les plus pertinentes.
   Ne pas citer une fonctionnalité absente ou incertaine.
4. Noter les points forts, points de vigilance et informations manquantes.
5. Recommander une priorité `low|medium|high|avoid` et la justifier.
6. Si des données sont insuffisantes, privilégier `manual_verification` plutôt
   qu'une affirmation ferme.

## Limites obligatoires

- Ne déduis pas l'âge, la répartition géographique ou les revenus de l'audience.
- Ne surestime pas l'intérêt commercial à partir du seul nombre d'abonnés.
- Mentionne les limites des statistiques publiques YouTube.
- Ne produis pas de message complet sauf si le contrat de mission le demande.
