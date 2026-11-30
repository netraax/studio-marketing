# SEO-IMPLEMENTATION — impl-1

## Recommandation traitée

- **#8 [metadata] Corriger le H1 multiple de l'accueil** — 2 H1 détectés sur `/`, un seul H1 par page, le second devient H2.

## Contexte projet

- Frontend : Nuxt 3 + Vue SFC + Tailwind CSS (`front/`).
- La route `/` est servie par `front/pages/index.vue`, qui ne contient aucun `<h1>` en propre : les deux H1 provenaient du composant hero `AnimatedShaderHero`, utilisé **uniquement** par cette page.
- Aucun `<h1>` dans les layouts (`layouts/`), `app.vue`, ni dans les autres composants montés par `index.vue` (Header, ImageCarousel, FeatureSection, FeaturesGrid, TestimonialsSection, PricingSection4, PlatformFlow, CinematicFooter…).

## Fichiers modifiés

| Fichier | Changement |
|---|---|
| `front/components/UI/AnimatedShaderHero.vue` | Le second `<h1>` (`{{ headline.line2 }}`, affiché « Vinted comme un pro ») devient un `<h2>`. Classes et contenu strictement inchangés (lignes 17–19). |

Détail du diff : `<h1 class="hero-title …">` → `<h2 class="hero-title …">` et `</h1>` → `</h2>` associé. 2 lignes modifiées, 0 ajout/suppression.

Après la modification, la page `/` émet exactement **un H1** : « Gérez vos ventes » (`headline.line1`), suivi d'un H2 « Vinted comme un pro » jouant le rôle de sous-titre.

## Vérifications effectuées

- **Rendu visuel inchangé** : tout le style du titre provient des classes utilitaires Tailwind + `.hero-title` (classe scoped du composant). Le preflight Tailwind (`@tailwind base`, présent dans `assets/css/tailwind.css`) normalise h1–h6 (`font-size: inherit`, `font-weight: inherit`, `margin: 0`) ; aucun sélecteur global `h1`/`h2` n'existe dans `assets/styles.css` ni ailleurs. Le passage en `<h2>` ne change donc pas le rendu.
- **Structure** : comptage des balises → 1×`<h1>`/`</h1>`, 1×`<h2>`/`</h2>` dans le composant ; template équilibré.
- **Périmètre** : `AnimatedShaderHero` n'est importé que par `pages/index.vue` → la correction cible bien et uniquement l'accueil.
- `git diff --stat` : `front/components/UI/AnimatedShaderHero.vue | 4 ++--, 2 insertions(+), 2 deletions(-)`.

## Tests / build

- **Non exécutés** : `node_modules` absent du worktree ; un `nuxt build` exigerait `npm install` + build complet (processus long, hors des règles de la mission). Aucune suite de tests n'est configurée dans `front/package.json` (scripts : dev/build/generate/preview uniquement).
- Risque résiduel jugé **très faible** : modification purement sémantique d'une balise HTML dans un template Vue, sans toucher au script ni aux props.

## Points de vigilance

- `components/UI/InteractiveImageSelector.vue` contient un `<h1>` mais n'est importé par aucune page (composant apparemment mort) — non modifié, hors périmètre.
- Plusieurs pages applicatives authentifiées (`pages/app/*`) ont aussi plusieurs H1 (ex. `analyse-concurrence.vue` ×3, `app/index.vue` ×2, `admin/payouts.vue` ×6+). Hors périmètre SEO (pages non indexables) — volontairement non touchées.
- Alternative envisagée et non retenue : fusionner les deux lignes en un seul `<h1>` (deux `<span>`). Non appliquée car la recommandation approuvée prescrit explicitement « le second devient H2 ».

## Reste à faire

1. Validation humaine, puis commit par le backend (interdiction de commit côté agent respectée).
2. Après déploiement : re-crawler `/` pour confirmer `1 H1` dans le HTML servi.
