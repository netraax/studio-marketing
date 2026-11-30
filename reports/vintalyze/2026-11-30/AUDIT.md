# AUDIT SEO — vintalyze.fr — 2026-11-30

**Type** : audit technique initial (échantillon 4 pages)
**Méthode** : contrôles déterministes `page_checks.py` (47 contrôles/page, claude-seo porté) + extraction `parse_html.py` + `sitemap_discovery.py`
**Nature des données** : REELLES — mesurées sur le site en production le 2026-11-30, requêtes GET lecture seule.
**Preuves** : JSON bruts dans `reports/vintalyze/2026-11-30/`

## Pages auditées

| Page | HTTP | Mots | Titre (car.) | H1 | Findings |
|---|---|---|---|---|---|
| / (accueil) | 200 | 1618 | 56 | 2 | 5 |
| /features | 200 | 1312 | 27 | 1 | 5 |
| /faq | 200 | 428 | 56 | 1 | 4 |
| /about | 200 | 125 | 56 | 1 | 4 |

## Constats systémiques (présents sur toutes les pages auditées)

### 1. [High] Aucun sitemap XML détectable
Preuve : `sitemap_discovery.json` — robots.txt ne déclare rien, `/sitemap.xml`, `/sitemap_index.xml`, `/sitemap-index.xml`, `/wp-sitemap.xml` retournent tous HTTP 404.
Impact : Google doit découvrir les pages uniquement par liens internes ; pour un petit site c'est tolérable mais cela fragilise l'indexation des nouvelles pages (futurs articles de blog).
Action : générer et exposer un sitemap XML, le déclarer dans robots.txt, le soumettre dans Google Search Console.

### 2. [Medium] Canonical absent sur toutes les pages
Preuve : finding `missing-canonical` dans les 4 page_checks — « no <link rel="canonical"> with an href ».
Impact : Google choisit lui-même l'URL préférée ; risque de dilution si paramètres de query ou variantes www/non-www.
Note : le site redirige vintalyze.fr → www.vintalyze.fr (observé lors du fetch, status final 200 sur www).
Action : ajouter `<link rel="canonical">` auto-référent sur chaque page.

### 3. [Medium] Images sans dimensions width/height (13/19 sur l'accueil)
Preuve : finding `images-missing-dimensions` — 13 of 19 images sur l'accueil, présent sur les 4 pages.
Impact : risque de CLS (décalage de mise en page au chargement) — signal Core Web Vitals.
Action : renseigner width/height ou aspect-ratio CSS sur les images.

### 4. [Medium] Meta descriptions > 160 caractères (3 pages sur 4)
Preuve : finding `meta-description-too-long` — 171 caractères mesurés (accueil, faq, about).
Attention : heuristique d'affichage, PAS une règle Google — « peut être tronqué dans les résultats ».
Action : reformuler autour de 120-160 caractères en conservant la proposition de valeur.

## Constats par page

### Accueil (/)
- [Low] `multiple-h1` : 2 H1 (« Gérez vos ventes » / « Vinted comme un pro »). Jugement : les deux forment une seule phrase visuelle, impact faible — Google ne pénalise pas les H1 multiples. Correction facultative : fusionner en un H1 avec span.
- [Low] `wide-dom-node` : <head> a 78 enfants directs (Nuxt preload/prefetch) — impact faible, typique des apps Nuxt.
- **Aucune donnée structurée schema.org** (preuve : `parse_accueil.json` schema = []). Opportunité majeure : `SoftwareApplication`/`SoftwareService` + `Organization` (voir schema-types.md).
- Contenu substantiel : 1618 mots. Section témoignages présente (« Apprécié par les vendeurs Vinted »).

### /features
- [Medium] `title-too-short` : 27 caractères — sous-exploité pour les mots-clés (« Fonctionnalités » générique ?).
- 1312 mots, structure H2 correcte.

### /faq
- 428 mots seulement — page FAQ potentiellement mince au regard de son potentiel SEO (questions longue traîne). Opportunité éditoriale : enrichir avec de vraies questions de vendeurs Vinted.

### /about
- [Medium] `thin-content` : 125 mots. Jugement : acceptable pour une page « à propos » institutionnelle, mais opportunité E-E-A-T manquée (équipe, expertise, histoire — signaux de confiance pour un SaaS).

## Éléments vérifiés et conformes

- HTTPS actif, redirection www correcte, status 200 partout.
- `lang="fr"` présent, charset UTF-8 cohérent, viewport mobile présent, doctype correct.
- Alt textes : 0 image sans alt (4 avec alt vide — décoratives, acceptable).
- Pas de mixed content, pas de liens sans texte, pas de meta-refresh.
- Hiérarchie de titres : accueil sans saut de niveau dans le contenu principal.
- Open Graph présent sur l'accueil (og:title, og:description, og:type, og:url).

## Non vérifié (limites de cet audit)

- Core Web Vitals RÉELS (CrUX/field data) : nécessite une clé API Google (gratuite, tier 0) — non configurée.
- Données Google Search Console : nécessite OAuth — non configuré.
- Rendu JavaScript complet : audit fait sur HTML servi (Nuxt SSR — le contenu est bien dans le HTML, vérifié par word_count). Pages /app/* non auditées (espace utilisateur, hors périmètre SEO).
- Backlinks, positions Google, concurrents : hors périmètre de cet audit technique.
- /conditions et /cgu : non auditées (pages légales, faible enjeu SEO).

## Plan d'action priorisé

| Priorité | Action | Impact | Effort |
|---|---|---|---|
| 1 | Créer un sitemap XML + le déclarer dans robots.txt + soumission GSC | Indexation fiable | Faible |
| 2 | Ajouter canonicals auto-référents sur toutes les pages | Consolidation signaux | Faible |
| 3 | Implémenter schema.org SoftwareApplication + Organization sur l'accueil | Rich results, compréhension entité | Moyen |
| 4 | Raccourcir les meta descriptions (~150 car.) | CTR potentiel | Faible |
| 5 | Enrichir /faq avec questions réelles longue traîne | Visibilité requêtes informationnelles | Moyen |
| 6 | Dimensions explicites des images | CLS/CWV | Faible |
| 7 | Étoffer /about (E-E-A-T : qui, expertise, parcours) | Confiance | Moyen |
| 8 | Optimiser le titre /features avec mots-clés ciblés | Pertinence requêtes | Faible |

---
*Généré par le skill seo-audit du Marketing Studio — preuves JSON jointes. Aucune donnée simulée.*
