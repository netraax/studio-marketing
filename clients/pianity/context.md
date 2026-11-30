# Contexte métier — Pianity

## Activité

Application d'apprentissage du piano **sans partition (solfège)**, basée sur la méthode
visuelle type Synthesia/YouTube — l'utilisateur apprend en suivant les notes qui tombent
à l'écran. Positionnement observé sur l'accueil (audit 2026-12-01) :
« Apprendre le piano sans partition grâce à YouTube Synthesia » —
« Pianity n'est pas une application de piano comme les autres ».

Site **multilingue** : FR (défaut), EN, ES, DE, IT — hreflang impeccable, blog présent
dans chaque langue. Stack : Nuxt SSR (front/) + backend Node indépendant (back/, hors périmètre).

## Proposition de valeur

Alternative aux applications de piano établies (Flowkey, Simply Piano) — probablement
différenciée par l'approche sans solfège et/ou le prix. La demande d'alternatives est
prouvée dans les données GSC réelles (cluster « flowkey alternative » etc.).

## Marché et audience

- Débutants piano grand public, rebutés par le solfège traditionnel — international (5 langues)
- Concurrents directs : Flowkey, Simply Piano (les deux dominent les requêtes comparatives),
  Skoove, Yousician

## Données GSC au démarrage (90 j, relevé 2026-12-01)

- 64 clics / 1,11k impressions / CTR 5,8 % — petit volume, bon CTR
- Trafic quasi exclusivement de marque (« pianity » pos 2,7)
- Cluster stratégique identifié : requêtes alternatives/comparatifs concurrents,
  positions 11-35 — cible prioritaire de contenu

## État technique au démarrage (audit lecture seule 2026-12-01)

Base excellente : SSR, canonicals, hreflang 6 blocs par page, redirections convergent
toutes vers https://www.pianity.fr/. Manques identifiés : attribut lang du <html> absent,
robots.txt vide (pas de directive sitemap), aucune donnée structurée JSON-LD.
Levier principal : contenu, pas technique.
