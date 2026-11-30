# AUDIT SEO — pianity.fr — 2026-12-01

Methode : 47 controles deterministes par page (page_checks.py), 10 pages echantillonnees
dont la page money, artefacts JSON bruts dans ce dossier. Lecture seule, aucune modification.

## Verdict global

**Base technique SAINE — aucun Critical, aucun High sur 10 pages.** Le site est bien construit
(SSR, hreflang parfait, canonicals, redirections propres). Les problemes sont des manques
de contenu et trois defauts systemiques mineurs. Confirme : le levier de Pianity est le contenu.

## Constats systemiques (presents sur 10/10 pages)

| finding | severite | impact |
|---|---|---|
| missing-lang | Medium | attribut lang absent du <html> — Google s'appuie sur le hreflang (correct) mais les autres moteurs/outils non ; trivial a corriger, un seul endroit du layout Nuxt |
| images-missing-dimensions | Medium | pas de width/height sur certaines images — decalages de layout (CLS), meme defaut que Vintalyze avait |
| wide-dom-node | Low | un element a +60 enfants directs — performance mineure |

## Constats contenu — le cceur du probleme

- **La page money** `/alternative-simply-piano-flowkey-sans-partition` : **767 mots** —
  trop mince pour une requete commerciale competitive. Les pages en position 1-5 sur ce type
  de requete font typiquement 1500-2500 mots avec tableau comparatif, prix, avantages/inconvenients,
  FAQ. C'est tres probablement ce qui la bloque en position ~18 (page 2).
- **Blog quasi vide** : index 67-71 mots, UN seul article par langue (le recit du fondateur,
  1133 mots — correct). thin-content detecte sur 5/10 pages.
- Titles/meta descriptions trop longs sur la moitie des pages (troncation possible dans les SERP).

## Plan d'action priorise

1. **Enrichir la page alternative** (fr d'abord) : tableau comparatif pianity/flowkey/simply piano,
   prix, avantages-inconvenients de chacun, pour qui, FAQ — objectif 1800-2200 mots.
   Puis declinaison dans les 4 autres langues (le hreflang est deja parfait, tout est pret).
2. **Correctifs systemiques rapides** : attribut lang dynamique dans le layout Nuxt,
   dimensions d'images — petit commit, benefice site entier x5 langues.
3. **Raccourcir titles/descriptions** des pages concernees (affleurement SERP).
4. **Programme blog** : 1 article/sem repondant aux requetes informationnelles piano
   (le recit fondateur prouve que le format marche — 1133 mots, bien ecrit).

## Verifie / non verifie

- Verifie (mesure) : tout ce qui precede, artefacts JSON dans ce dossier
- Non verifie : vitesse de chargement reelle (pas de mesure CrUX), backlinks,
  contenu dupliqué entre langues (a controler lors de l'enrichissement)
