# Plan d'action SEO Vintalyze — 30 jours (2026-12-01 → 2026-12-31)

**Fondé exclusivement sur données réelles** : GSC 7/28/90j collectées le 2026-12-01
(preuves : `gsc_*.json` dans ce dossier) + audit technique réel du 2026-11-30.

## État des lieux mesuré (réel)

| Période | Clics | Impressions | CTR | Position moy. |
|---|---|---|---|---|
| 7 jours | 30 | 234 | 12,8 % | 6,3 |
| 28 jours | 114 | 1 061 | 10,7 % | 6,8 |
| 90 jours | 329 | 3 037 | 10,8 % | 7,1 |

Tendance : stable ~4 clics/jour, légère hausse récente des impressions.
CTR global élevé car la requête de marque « vintalyze » (CTR ~15 %, pos 1) domine —
le CTR hors marque est très inférieur.

---

## PRIORITÉ 1 — Le plus gros levier mesuré : page `/comparison`

**Preuve** : 139 impressions / 1 clic en 28j (CTR 0,7 %) — la 2ᵉ page du site en
impressions, derrière l'accueil. Les requêtes associées sont des requêtes concurrent
(`bleam tarif` pos 7, `vinteer` pos 8, `vinty saas` pos 5 — 60+ impressions cumulées, 0 clic).
**Diagnostic** : la page est visible sur les requêtes comparatives mais n'incite pas au
clic — titre/meta probablement génériques ou inadaptés à l'intention « comparer avant d'acheter ».
- **Impact potentiel** : élevé — à CTR 5 % (référence prudente pour pos 5-8), ~7 clics/28j
  supplémentaires sur des requêtes à très forte intention commerciale
- **Difficulté** : faible (édition titre/meta + restructuration Hn d'une page existante)
- **Modifications** : title orienté comparaison (« Vintalyze vs … : comparatif vendeurs Vinted »),
  meta description 150-155c avec proposition de valeur, tableau comparatif visible, schema.org
- **Mesure** : CTR de `/comparison` sur 28j glissants dans GSC — cible > 3 % à J+30

## PRIORITÉ 2 — Requête `vinted crm` : 63 impressions, 0 clic, position 6,8

**Preuve** : 1ʳᵉ requête hors marque en impressions, aucune conversion. Position 6,8 =
page 1, visible mais non cliquée.
- **Diagnostic à confirmer** : quelle page ranke ? Vérifier si le titre contient « CRM »
  (intention exacte) ou un terme différent — décalage d'intention probable
- **Impact potentiel** : élevé — requête commerciale pure, volume croissant
- **Difficulté** : faible-moyenne (ajustement titre/meta de la page concernée ou page dédiée CRM)
- **Modifications** : aligner title/H1 sur le vocabulaire exact « CRM Vinted » ; si aucune
  page dédiée, étoffer `/features` avec section CRM (éviter de créer une page concurrente)
- **Mesure** : clics sur requête `vinted crm` + position — cible ≥ 3 clics/28j

## PRIORITÉ 3 — Correctifs techniques mesurés (audit réel)

Sans eux, les priorités 1-2 sont plafonnées. **Preuves** : audit du 2026-11-30.
1. **Sitemap.xml absent** — créer, référencer dans robots.txt, soumettre dans GSC. *Difficulté faible. Mesure : rapport de couverture GSC.*
2. **Canonical absents sur toutes les pages testées** — d'autant plus critique qu'il existe
   `/about` ET `/about-us` (duplication réelle confirmée par GSC : les deux reçoivent des impressions).
   *Difficulté faible. Mesure : une seule page about dans GSC à J+30.*
3. **Rediriger ou consolider `/about` ↔ `/about-us`** (choisir l'URL canonique, 301 l'autre).
4. **Schema.org absent partout** — implémenter `SoftwareApplication` (accueil) + `FAQPage` (/faq).
   *Difficulté moyenne. Mesure : rapport d'enrichissement GSC.*
5. **Images sans dimensions** (13/19 accueil) — impact CLS. *Difficulté faible.*
6. **Évaluer noindex sur `/app/connexion`** — 28 impressions sans valeur SEO ni commerciale.

## PRIORITÉ 4 — Contenu : capter l'intention informationnelle (gap SERP confirmé)

**Preuves** : `swot vinted` 22 impressions pos 68 (aucune page adaptée — gap de contenu) ;
SERP « vendre plus sur vinted » dominée par l'éditorial sans aucun SaaS (analyse 2026-11-30).
- **Article 1 (semaine 2)** : « Analyse SWOT de votre boutique Vinted » — cible directe
  de la requête existante pos 68 → potentiel page 1-2 avec un contenu dédié
- **Article 2 (semaine 3)** : guide pilier « Comment vendre plus sur Vinted » — angle
  différenciant : données réelles de vendeurs pro vs listicles généralistes
- **Article 3 (semaine 4)** : « Vintalyze vs Bleam (et alternatives) » — capte `bleam tarif`
  pos 7 et alimente `/comparison` en linking interne
- **Difficulté** : moyenne — **Impact** : moyen-élevé à 60-90 jours (délai de maturation SEO)
- **Mesure** : impressions/clics des URLs articles + positions des requêtes cibles

## PRIORITÉ 5 — Maillage interne et consolidation

**Preuve** : cannibalisation structurelle de la marque (9 URLs rankent sur « vintalyze »,
dont `/cgu`, `/conditions` — dilution). Les pages utilitaires captent des impressions sans valeur.
- Rediriger l'autorité vers `/` et `/features` : liens internes depuis les articles vers
  `/features` et `/comparison` avec ancres descriptives
- **Mesure** : répartition des impressions par page à J+30

---

## Calendrier proposé

| Semaine | Actions |
|---|---|
| S1 | Correctifs techniques P3 (sitemap, canonical, consolidation about) + titres/meta `/comparison` et page rankant sur `vinted crm` |
| S2 | Article SWOT + schema.org + noindex connexion |
| S3 | Guide pilier « vendre plus » + maillage interne |
| S4 | Article comparatif Bleam + mesure intermédiaire + ajustements |

## Indicateurs de mesure à J+30 (comparaison 28j glissants, homogène)

- CTR `/comparison` : cible > 3 % (actuel 0,7 %)
- Clics `vinted crm` : cible ≥ 3/28j (actuel 0)
- Clics totaux hors marque : cible +30 % (baseline à extraire — requêtes ≠ vintalyze/vendalyze/vintlyze)
- Couverture d'index : sitemap soumis, pages valides sans duplication about
- Positions `swot vinted` : cible < 30 (actuel 68) après publication article

## Précautions de mesure

Comparer des périodes homogènes complètes uniquement ; les données GSC ont ~3 jours de retard ;
ne pas attribuer automatiquement une variation à une action (saisonnalité possible en décembre) ;
les positions sont des moyennes. Anomalie documentée impressions/CTR du 2025-05-13 au 2026-04-27 —
les clics restent la métrique la plus fiable.
