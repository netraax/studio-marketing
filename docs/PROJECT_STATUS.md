# État du projet — Marketing Studio

## Session 2026-12-04 (suite) — blocage « vérifier en production » sur mission de suivi finalisée

- **Constat réel** : sur Pianity, la mission `suivi-impl:4` était bloquée à 8/9 sur l'étape « Déploiement terminé — correction visible en ligne » sans possibilité de validation. La correction était pourtant **réellement en ligne** (vérifié : `https://www.pianity.fr/alternative-simply-piano-flowkey-sans-partition` répond 200, tableau comparatif et FAQ présents, ~3680 mots). Deux causes combinées : (1) la vérification automatique `deploy_verified` est volontairement non concluante pour les `edit_page` (un HTTP 200 ne prouve pas une correction de contenu — contrôle humain requis par conception) ; (2) la mission, créée le 2026-12-02, gardait sa spec figée avec `deploy_wait` non validable manuellement, alors que le template actuel le passe `manual=True` (les missions récentes comme `suivi-impl:10` l'ont bien).
- **Correctif 1 — montée de version des specs** (`engine/workplan.py` `upsert_missions`) : la mise à niveau couvre désormais l'évolution d'attributs sur des étapes existantes (mêmes ids, contenu différent), pas seulement l'ajout d'étapes. Conservateur : aucun remplacement si une étape disparaît du template, et les preuves/validations manuelles (indexées par id d'étape) survivent.
- **Correctif 2 — regeneration du candidat** (`generate_candidates`) : les implémentations finalisées (`production_confirmee`) dont la mission de suivi est encore active régénèrent leur candidat — sinon la mise à niveau de spec ne pouvait jamais les atteindre.
- **Application** : après redémarrage, la mission 4700 (Pianity) est passée en `attente_validation` avec `deploy_wait` validable manuellement — l'utilisateur peut marquer l'étape faite après contrôle visuel. Progression 8/9 et preuves conservées.
- **Vérifications** : 5 tests de régression (`tests/unit/test_workplan_spec_upgrade.py`) ; suite complète **281 passed, 1 skipped**. Aucune validation n'a été faite à la place de l'utilisateur — le contrôle visuel reste une décision humaine horodatée, distinguée des preuves automatiques.

## Session 2026-12-04 — statut « en cours » coincé débloqué (mission terminée sans modification)

- **Constat réel** : l'implémentation #9 (canonical, reco #2) était affichée « en cours » sans aucun bouton d'action alors que sa mission Devin était terminée depuis 10 h (run completed, end_turn) **sans produire la moindre modification** — le travail demandé était déjà présent dans la base (canonical global dans `front/app.vue`). La synchronisation paresseuse ne gérait que deux cas : changements non commités (→ modifications_pretes) ou run échoué (→ bloquee). Un run terminé sans rien produire restait `en_cours` pour toujours, masquant tous les boutons puisque l'interface croit une mission active.
- **Correctif backend** (`dashboard/backend/implementations.py`) : nouveau statut terminal honnête `sans_modification`. La synchro vérifie aussi les commits de la branche (`git rev-list base..HEAD`) pour ne jamais masquer un travail réel malgré la consigne de ne pas committer. Les recommandations liées repassent à `approuvee` avec événement tracé `mission_terminee_sans_modification` — elles redeviennent implémentables au lieu de rester bloquées.
- **Correctif frontend** (`Validations.jsx`) : badge « sans modification », bandeau explicatif (travail probablement déjà en place ou hors de portée, recommandation redevenue implémentable), exclusion de `sans_modification` des implémentations actives qui bloquent le ré-implémentation.
- **Application rétroactive automatique** : au premier rechargement après redémarrage, l'implémentation #9 est passée à `sans_modification` et la reco #2 (« Ajouter canonical sur toutes les pages ») à `approuvee` — vérifié en direct sur l'API.
- **Vérifications** : 4 nouveaux tests de régression (`tests/unit/test_implementation_no_change_sync.py` : sans modification / non commité / commité malgré consigne / run interrompu reste bloquée) ; suite complète **276 passed, 1 skipped** ; build Vite OK ; serveur redémarré et vérifié en direct (impl 9 = sans_modification, reco 2 = approuvee, frontend http 200). Aucun site client, commit, push, PR ni publication modifié.
- **Reste décision humaine** : la reco #2 est à réévaluer — le canonical global existe déjà dans `front/app.vue` ; vérifier s'il couvre bien toutes les pages avant de rejeter (déjà satisfaite) ou relancer avec des consignes plus précises.

## Session 2026-12-03 — blocage PR #8 diagnostiqué, suivi des contrôles corrigé

- **Diagnostic réel** : la PR #8 de l'implémentation #7 était `mergeable` et les contrôles actifs étaient en `success` ; Netlify/Cursor/Devin.ai étaient des check-suites dormantes correctement exclues. Le blocage visible venait d'un ancien échec conservé dans l'interface et de l'absence d'actualisation automatique pendant le build.
- **Correctifs studio** : actualisation automatique du statut PR toutes les 15 s tant que les contrôles sont `pending`, remplacement de l'ancien message d'échec par l'état courant, et messages backend de fusion qui nomment désormais les contrôles réellement en attente ou en échec. Aucune fusion ni publication n'a été effectuée.
- **Vérifications** : 253 tests unitaires passent, 1 skipped ; build frontend Vite OK. Le test `test_project_context.py` a été aligné avec la configuration réelle du compte Ads/Planner Vintalyze `5949376709` introduite précédemment.

## Session 2026-12-03 — inspection d'architecture sur export commité (correction permissions)

- **Constat réel** : la première inspection d'architecture (run `cc7eae27fa90`) est restée bloquée 9 minutes : le mode `plan` demandait une permission pour chaque lecture hors workspace (`C:\Users\Dils\Desktop\Vintalyze_New`), deux demandes simultanées dont une sans réponse possible, et l'analyse portait sur la copie locale non commitée (branche `codee/vinted-favoris-offres` avec travail en cours) au lieu du code dont partira l'implémentation.
- **Correctif** : avant de lancer l'inspection, le backend exporte le code **commité** de la branche principale (`git archive`, sous-arbre `frontend_dir`) vers `storage/architecture-inspection/<projet>/` — dans le workspace du studio. Résultat : aucune permission externe demandée en mode plan, analyse reproductible de l'état commité exact, travail local non commité exclu par construction. Le prompt borne l'exploration (~une dizaine de commandes) et exige des preuves en chemins relatifs projet.
- **Vérifications** : 272 tests unitaires passent (dont export réel sur dépôt git temporaire : fichier non commité bien exclu, réexport idempotent) ; compilation OK. Test manuel sur le vrai dépôt Vintalyze : 668 fichiers exportés depuis `master` en quelques secondes. La mission bloquée sera marquée « interrompue » au redémarrage (récupération existante) et l'inspection pourra être relancée.

## Session 2026-12-03 — architecture éditoriale pré-validée avant intégration

- **Décision produit implémentée** : avant la première intégration d'un article sur un site, une mission Devin d'inspection est lancée en mode `plan`/lecture seule. Elle doit détecter factuellement un blog existant, citer ses preuves, proposer les routes et identifier layout/styles/navigation/sitemap/dépendances à réutiliser. Elle ne doit écrire aucun fichier du site.
- **Validation humaine** : la proposition est persistée par projet dans `editorial_architectures`, puis affichée dans la fiche article. L'utilisateur peut corriger la base éditoriale (`/blog`, `/guides`, etc.), ajouter des consignes visuelles et valider ou relancer l'inspection. L'architecture validée est réutilisable pour les articles suivants du même projet.
- **Garde-fou d'implémentation** : une recommandation `new_article` ne peut plus partir en intégration sans contenu éditorial persisté **et** architecture `approuvee`. Le prompt d'implémentation reçoit le markdown validé, l'architecture corrigée par l'humain, les consignes projet et, pour un article unique, un slug ou des consignes ponctuelles. La correction humaine de la route prime sur la proposition brute dans le prompt.
- **Interface Articles** : nouvelle section « Architecture éditoriale du site » avec état d'inspection, résumé, preuves, rapport brut, slug proposé, risques, validation/correction et relance explicite. Le flux guidé compte désormais six étapes : rédaction → import → relecture → validation → architecture → intégration. Le collage manuel dans l'éditeur reste inchangé.
- **Plan de travail** : le modèle `article` a une étape `editorial_architecture` avant `integration`. Les missions article actives sont mises à niveau sans perdre leurs preuves existantes ; simulation sur copie de la base réelle : `article:7` passe bien de 5 à 6 étapes tout en conservant 2 étapes déjà prouvées.
- **Vérifications** : 270 tests unitaires passent, 1 skipped ; compilation Python ciblée OK ; build Vite OK ; lint frontend sans erreur, avec uniquement les avertissements préexistants de `App.jsx`. Aucun site client, commit, push, PR ni publication n'a été modifié. Le backend local doit encore être redémarré pour charger ces changements.

## Session 2026-12-03 — workflow éditorial article réparé avant la première intégration blog

- **Constat réel** : l'article #7 avait été rédigé dans `content/vintalyze/article-7.md` puis importé en version éditoriale, mais la mission du plan restait à 0/5, l'ouverture guidée n'ouvrait pas la fiche article, l'import ne chargeait pas le contenu dans l'éditeur, et l'implémentation ne transmettait pas le markdown validé à Devin.
- **Correctifs studio** : liaison explicite `article ↔ run Devin` (`recommendations.article_run_id`), détection honnête du fichier de rédaction existant, guidage du plan directement vers la fiche article, affichage de l'étape courante dans l'espace éditorial, chargement automatique de la dernière version pour relecture, validation éditoriale qui horodate aussi l'attestation humaine de relecture, et ouverture automatique de l'article concerné depuis le plan.
- **Intégration site** : le lancement d'une implémentation `new_article` exige désormais une version éditoriale persistée ; le prompt transmet cette version comme donnée source et impose une architecture éditoriale minimale cohérente avec le projet (index `/blog`, route article descriptive, frontmatter non affiché, métadonnées, sitemap si applicable, maillage raisonnable, pas de dépendance injustifiée). Aucun blog, commit, push, PR ni publication n'a été créé.
- **Vérifications** : suite unitaire complète 261 passed / 1 skipped ; compilation Python ciblée OK ; build frontend Vite OK ; lint frontend sans erreur, avec avertissements non bloquants préexistants. Simulation sur copie de la base réelle : la mission `article:7` passe à 2/5 après détection de la rédaction + import, puis à 4/5 après validation éditoriale avec prochaine action « intégrer au site ». Redémarrage du backend local requis pour charger ces correctifs dans le serveur en cours.

## Session 2026-12-02 (apremidi) — branche ads-safe fusionnee, recette reelle passee

- **Fusion** : branche `fix/ads-safe-campaign-creation` + correctifs de recette fusionnes dans `main` (pousse sur GitHub) apres recette hors reseau complete — voir `docs/RECETTE_ADS_SAFE_CAMPAIGN_CREATION_2026-12-02.md`. Travail local preserve dans un commit prealable.
- **Correctif GSC** : le refresh ne collectait que `date` + `query,page` — les ecrans mots-cles/pages restaient vides pour tout nouveau projet. Quatre dimensions desormais collectees, test de regression ajoute, collecte reelle executee : Pianity 276 lignes, Vintalyze 556 lignes.
- **Pianity operationnel** : 6 recommandations de l'audit importees dans le guide (visibles dans le plan du jour), depot clone dans `Desktop\Pianity-v2`, cible Git validee (`netraax/pianity-v2-` / main). Pret pour la premiere mission : enrichissement page alternative FR.
- **Revalidation Git** : les anciennes implementations sans instantane peuvent etre attestees par clic utilisateur (merge-base factuel verifie, jamais de reattribution automatique). L'implementation #3 est candidate — son worktree reel est conforme.
- **Isolation multisite reverifiee** : mots-cles, pages, plans du jour distincts par projet, aucune fuite croisee ; anciennes missions Vintalyze intactes.
- **Reste manuel** : association du compte Google Ads Vintalyze dans Parametres (proprietaire), validation sur compte de test Google Ads, premier cycle de publication Pianity.

Dernière mise à jour : 2026-11-30 (fin de session 1)

## Phase actuelle

**PHASE 1 — terminée avec critères validés** → transition vers PHASE 2.

Critère de validation phase 1 : « Les composants indispensables doivent fonctionner réellement
dans Devin, ou leurs limitations doivent être précisément identifiées avec une solution alternative. »
→ SATISFAIT : seo-audit fonctionne réellement (preuves dans reports/) ; la limitation GSC est
identifiée avec solution documentée (fixtures marquées + phase 3 avec credentials).

## Fonctionnalités terminées et réellement testées

| Fonctionnalité | Preuve |
|---|---|
| Starter kit intégré (5 skills, 3 agents, AGENTS.md) | Détection visible dans available_skills en session |
| Skill seo-audit adapté et EXÉCUTÉ dans Devin | `reports/vintalyze/2026-11-30/AUDIT.md` + 7 JSON preuves |
| 15 scripts claude-seo portés | Exécutions réelles : page_checks (4 pages), parse_html, sitemap_discovery, google_auth, content_quality |
| Audit réel vintalyze.fr (4 pages, lecture seule) | Constats documentés avec evidences : sitemap absent, canonicals manquants, schema.org absent |
| Analyse complète de 5 dépôts upstream | docs/UPSTREAM_SOURCES.md — code inspecté par sous-agents, bugs identifiés avec lignes |
| Dépôt Git initialisé | 2 commits propres, .gitignore correct (pas de secrets, pas d'upstream, pas de venv) |

## Fonctionnalités documentées mais non testées en conditions réelles

| Fonctionnalité | Limite |
|---|---|
| gsc_query.py / gsc_inspect.py | Portés — dégradation gracieuse testée, mais aucune donnée GSC réelle (pas de credentials) |
| pagespeed_check.py / crux_history.py | Portés — nécessitent une clé API Google gratuite non configurée |
| content_verify.py / schema_generate.py | Portés — tests unitaires à écrire en phase 2 |

## Fonctionnalités simulées

AUCUNE. Aucune donnée simulée n'a été produite ni présentée comme réelle.

## Fonctionnalités non vérifiées

- Sous-agents personnalisés `.devin/agents/` (researcher/reviewer/test-runner) : échec de démarrage
  en session (copiés après le début de session). À retester dans une nouvelle session.
  Workaround confirmé : subagent_explore intégré (utilisé avec succès pour 4 analyses).
- MCP : aucun serveur configuré (volontaire).
- Devin CLI headless / ACP : non vérifié (session interactive Desktop).

## Problèmes connus

1. **B1 — Credentials Google absents** : bloque la phase 3 (données GSC réelles).
   Action utilisateur requise : OAuth (`google_auth.py --auth`) ou service account.
   Voir docs/BLOCKERS.md pour la procédure.
2. **B2 — Sous-agents personnalisés non confirmés** : voir ci-dessus.
3. Duplication skills starter kit : présents dans `DEVIN-STARTER-KIT/.devin/` (source) et
   `.devin/` (copie active). Sans impact fonctionnel (contenu identique) — le dossier
   DEVIN-STARTER-KIT peut être supprimé par l'utilisateur s'il le souhaite.
4. Encodage console Windows cp1252 : les accents s'affichent mal dans certains affichages
   console (les fichiers JSON/MD sont corrects en UTF-8). Utiliser PYTHONIOENCODING=utf-8.

## Travaux restants (par phase)

- **Phase 2** : moteur engine/, contrats JSON, connecteur GSC avec fixtures, skills restants
  du SEO Pack, skill maître seo-cycle, tests de chaînage
- **Phase 3** : BLOQUÉE par B1 — nécessite credentials Google
- **Phase 4** : persistance SQLite complète, migrations, reprise inter-sessions
- **Phase 5** : dashboard (INTERDITE avant validation phases précédentes)
- **Phase 6** : stabilisation, tests end-to-end, documentation finale

## Prochaine étape prioritaire

**Phase 2** : construire `engine/` (db, contrats, missions) + connecteur GSC testé avec fixtures
marquées + skill seo-cycle orchestrant le cycle complet en mode dégradé.

---

## PHASE 2 — Moteur SEO (2026-11-30) — EN COURS, noyau fonctionnel

### Réalisé et testé

- **Contrats** (`engine/contracts.py`) : StepEnvelope avec invariant métier — une étape
  avec erreurs ne peut pas porter le statut `completed` (validation à la construction).
  Distinction obligatoire real/fixture/simulated/missing/error/derived.
- **Persistance SQLite** (`engine/db.py`) : 16 tables (projects, keywords, pages,
  gsc_stats avec dimensions, missions, mission_steps, audits, issues, opportunities,
  recommendations, articles, measurements, errors, costs). Migrations versionnées.
  Prévention doublons par contraintes UNIQUE. Isolation multi-projets par project_id.
  Testé : schema version 1 appliqué.
- **Connecteur GSC** (`engine/gsc.py`) : détection tier credentials AVANT tout appel
  (vérifié : tier -1 actuellement, aucune prétention de connexion). Retry/backoff sur
  erreurs transitoires (429/5xx). Mode fixture explicite jamais mélangé aux données
  réelles (data_nature dans la clé unique). Détection cannibalisation (recette mcp-gsc).
- **Scoring opportunités** (`engine/opportunities.py`) : méthodologie documentée —
  45% demande normalisée + 30% atteignabilité + 25% gap CTR (répondéré car GA4 absent,
  documenté). CTR de référence par position explicite comme heuristique. Jamais de
  prédiction présentée comme certitude.
- **Orchestrateur** (`engine/missions.py`) : cycle complet avec états par étape,
  enveloppes persistées en base ET en fichiers, reprise sans doublon (INSERT OR contraintes).

### Preuve de chaînage de bout en bout (mode fixture marqué)

Mission `vintalyze-20261130T141621Z-398f29d3` — statut global `partial` (honnête) :
- init: completed (tier -1 détecté, mode dégradé annoncé)
- gsc_collect: completed — 14 lignes fixture MARQUÉES insérées en base
- audit: completed — 18 findings réels repris des artefacts seo-audit
- opportunities: completed — 13 opportunités scorées, cannibalisation détectée
  ("vendre sur vinted conseils" partagé entre /faq et /)
- competitors/actions: blocked — correctement non maquillées en succès

### Skills créés

- `seo-cycle` : skill maître — orchestration complète ANALYSER→AGIR→MESURER
- `seo-gsc` : consultation GSC lecture seule avec règles d'interprétation
- `seo-report` : rapport structuré avec statuts honnêtes

### Reste à faire (phase 2 non clôturée)

- Test du chaînage complet piloté par /seo-cycle dans Devin (jugement agent : SERP
  concurrentielle, préparation actions, contrôle qualité)
- Données GSC réelles (bloqué : credentials — voir docs/BLOCKERS.md)
- Sous-skills éditoriaux (brief, article, linking interne) — phase 3

---

## PHASE 3 — Données réelles GSC (2026-12-01) — VALIDÉE

- **Mission 1 connexion réelle : OK.** Service account compatible sans modification de code.
  Scope exclusif webmasters.readonly. Clé hors du dépôt (~/.config/claude-seo/), jamais versionnée.
- **Mission 2 cycle réel : OK.** 96 lignes GSC réelles en base (7/28/90j), fixtures isolées.
  Découvertes mesurées : /comparison 139imp/1clk (CTR gap majeur), 'vinted crm' 63imp/0clk pos 6.8,
  duplication réelle /about vs /about-us, 'swot vinted' pos 68 (content gap).
- **Mission 3 plan 30j : produit** — reports/vintalyze/2026-12-01/PLAN-ACTION-30J.md
- **Mission 4 validation : CONFORME** — reports/vintalyze/2026-12-01/VALIDATION-PHASE3.md
  Sous-agent researcher personnalisé : échec au démarrage confirmé (contournement subagent_explore).

---

## PHASE 4 — Persistance et suivi (2026-12-01) — VALIDÉE

- Anti-doublons : bug réel trouvé par le test (clé `date_range` vs `period`) — **corrigé à la racine**
  dans engine/gsc.py, lignes malformées nettoyées, retest conforme (0 réinsertion sur 52).
- Sauvegardes : `storage/backups/marketing-studio-*.db`. Export JSON reproductible dans reports/.
- Comparaisons historiques reproductibles (requêtes stables). Measurements honnêtement en attente
  (0 publication = 0 mesure prétendue).
- Reprise de session : satisfaite par construction — cette session a repris la phase 2 depuis
  docs+SQLite, exécuté phases 3 et 4 complètes.

---

## PHASE 5 — Dashboard (2026-12-01) — EN COURS, noyau prouvé

### Prérequis du cahier : respectés
- **CrawlSEO examiné** (MIT, Next.js + Prisma + Auth.js + Tailwind) : SaaS complet non réutilisable
  directement pour un outil local Python/SQLite — couplage Prisma/Next.js trop fort. Verdict : inspiration
  architecturale uniquement, même conclusion qu'open-seo. Notre choix FastAPI+SQLite+Vite+React+recharts
  est plus léger et cohérent avec le moteur Python existant.
- Interfaces du moteur vérifiées ; endpoints stabilisés et documentés automatiquement (OpenAPI FastAPI).

### Réalisé et prouvé
- **Backend FastAPI** (`dashboard/backend/app.py`) : 9 endpoints, tous testés HTTP 200 avec données réelles.
  Fixtures EXCLUES des vues business (14 lignes fixture isolées, jamais servies).
  Positions pondérées par impressions — jamais moyenne de moyennes. Totaux reproduisant exactement
  les chiffres officiels GSC (114 clics/28j).
- **Dashboard React** (`dashboard/frontend/`) : 7 écrans — Vue d'ensemble (KPIs + graphique 90j réel),
  Mots-clés (74 requêtes réelles, flags cannibalisation), Pages, Opportunités, Validations, Missions, Articles.
  Navigation + sélection de projet fonctionnelles.
- **Gestion des validations interactive prouvée** : clic « approuver » dans le navigateur → POST → écriture
  SQLite vérifiée (recommandation #1 approved avec timestamp, puis remise en pending — aller-retour réel).
  Aucune publication automatique : la validation change uniquement le statut.
- **Honnêteté des données** : écran Articles affiche l'état réel « aucun article rédigé » au lieu de
  contenu fictif ; nature des données exposée dans chaque réponse API.

### Reste à faire (phase 5 non clôturée)
- Build production + démarrage unifié (script lancement backend+frontend)
- Lancement de missions Devin depuis le dashboard (specifié "dans un second temps" par le cahier)
- Vérification finale complète des 7 écrans en navigation réelle

### Phase 5 — clôture (2026-12-01)

- **Service unifié** : `start-dashboard.bat` / `.sh` — une commande sert API + interface sur
  http://127.0.0.1:8765 (FastAPI sert le build React en statique). Vérifié en navigateur.
- **Striking distance réel** : 9 requêtes en positions 4-20 calculées sur données réelles —
  confirme `vinted crm` (pos 7.4, 131 imp, CTR 0% vs 3% attendu) comme priorité n°1.
- **Portage CrawlSEO** : badges position, fraîcheur données, heuristique striking-distance.
- Build production vérifié ; navigation réelle testée (Overview, Mots-clés, Validations, Missions).
- Lancement de missions depuis le dashboard : NON fait — le cahier le prévoit "dans un second temps"
  et exige que l'interface soit d'abord fonctionnelle. Prochaine étape logique.

---

## Intégration Devin ACP dans le dashboard (2026-12-01) — VALIDÉE PAR MISSION RÉELLE

### Étude préalable (exigée)
- Studio UE analysé (`netraax/test-gpt` branche feature/devin-acp-integration) : patterns ACP
  réutilisés (ndjson JSON-RPC, spawn `--process-model in-process`, permissions, modes) —
  réécrits en Python pur car le studio est TypeScript couplé à son daemon. Aucun composant
  copiable tel quel, mais le protocole et les patterns ont été repris fidèlement.

### Capacités testées RÉELLEMENT (pas supposées)
- Handshake initialize : OK — protocolVersion 1
- session/new : OK — modes accept-edits/smart/ask/plan/bypass
- Sélection modèle : 8 modèles réels (swe-2-*, claude-*, gpt-*) + thought_level medium/high/max
- Streaming : agent_message_chunk, agent_thought_chunk, tool_call, usage_update — tous reçus
- Usage réel : tokens comptés (24 889 pour la mission de validation)
- Permissions : demandes forwardées au dashboard, réponses renvoyées — flux complet vérifié
- Annulation : session/cancel implémentée (non testée en mission réelle — documenté)

### Mission de validation end-to-end (run 9942d480d01a)
Mission refresh_gsc lancée depuis l'API dashboard. Preuves :
- Le sous-Devin a INVOQUÉ LE SKILL seo-gsc de lui-même (visible dans les événements)
- 3 permissions outils forwardées et approuvées via l'API (python.exe x2, fd)
- Collecte GSC réelle exécutée (52 lignes) — 0 nouvelle insérée car anti-doublons actif
  (données déjà à jour) — le sous-Devin l'a analysé honnêtement dans son rapport final
- Statut completed, stopReason end_turn, 24 889 tokens réels
- Chaîne complète validée : dashboard → ACP → skill → moteur Python → GSC → SQLite

### Limitations documentées
- session/cancel non encore exercé en conditions réelles
- Reprise de session (session/load) implémentée dans acp.py mais non testée
- Mode bypass INTERDIT côté API (politique studio)
- Les permissions sont par outil — une mission complexe peut en demander plusieurs
  (c'est le contrôle humain voulu, pas un bug)

---

## Keyword Planner — branche feature/keyword-planner-discovery (2026-12-01)

Recette hors connexion avancée dans un worktree séparé, puis branche fusionnée dans `main` après validation utilisateur. La base active n'a pas été modifiée par les tests.

- Dépendance optionnelle épinglée : `google-ads==35.1.0`.
- Validations renforcées côté adaptateur Google Ads et conservation de l'historique de preuves lors d'un changement de marché/langue.
- 32 tests ciblés Keyword Planner passés; suite unitaire complète sur copie SQLite : 49 tests passés.
- Frontend : `npm ci`, lint (exit 0 avec warnings préexistants) et build production réussis.
- API et navigateur vérifiés sur copie avec backend isolé `127.0.0.1:8766` : collecte bloquée proprement sans config, recommandation refusée avant qualification puis créée après qualification, filtre et affichage Opportunités corrects, Pianity non activé par défaut.
- `VITE_API_BASE` ajouté côté frontend uniquement pour isoler les tests de backend; valeur par défaut inchangée (`127.0.0.1:8765`).

Validation live réalisée ensuite avec autorisation utilisateur : projet Google Cloud dédié, accès API Basic obtenu, branding OAuth validé et publié, service account ajouté à Google Ads en lecture seulement, configuration locale hors du dépôt. Deux appels réels `discover vintalyze` ont réussi sur copie : 5 idées reçues, 2 candidats créés puis 0 création et 2 mises à jour au second appel, sans duplication.

Après fusion dans `main`, rebuild frontend et redémarrage du studio, la première collecte réelle dans la base active a été lancée avec autorisation explicite via `POST /api/projects/vintalyze/keyword-discovery` : `status=completed`, 5 idées reçues, 2 candidats créés. La base active contient maintenant `logiciel gestion vinted` et `étude de marché vinted` avec volume mensuel estimé 10, statut `proposed`, score interne 0 signifiant non évalué.

État réel : fonctionnalité fusionnée et active dans le studio local. Aucune campagne, aucun budget et aucune dépense publicitaire n'ont été créés. Les volumes restent des estimations Google Ads, distinctes des preuves GSC.

## Correctif authentification Git non-interactive (2026-12-01)

Incident réel : au lancement de l'implémentation #3, une avalanche de fenêtres Git Credential Manager et un blocage de 25 minutes à l'étape `creation_worktree`.

Diagnostic : deux comptes GitHub stockés dans le gestionnaire d'identifiants Windows (`netraax` et un reste `x-access-token`) — GCM affichait le sélecteur de compte pour les opérations concurrentes. De plus, la popup (petit-fils de git) héritait les pipes stdout/stderr : `subprocess.run` ne revenait jamais malgré le timeout.

Correctifs appliqués :

- Entrée obsolète `git:https://x-access-token@github.com` supprimée du gestionnaire Windows (accord utilisateur) — `git credential fill` redevient silencieux (0,2 s mesuré).
- Nouveau module `engine/git_auth.py` : sorties subprocess vers fichiers temporaires au lieu de pipes (timeout réel même si une popup orpheline survit), récupération du token unique et en cache (single-flight), injection via `http.https://github.com.extraheader` en variables `GIT_CONFIG_*` avec credential helper désactivé — git n'invoque plus jamais GCM pour les opérations du studio, échec rapide et explicite sinon.
- `engine/worktrees.py` et `engine/github_sync.py` adaptés. Le token ne transite ni en ligne de commande ni dans les logs.
- Vérifications : compilation OK, suite unitaire 49/49 sur copie SQLite, `ls-remote`/`fetch`/`rev-parse` réels en moins de 1,1 s chacun, silencieux.

Note runtime : le correctif n'est actif qu'après redémarrage du backend (le processus uvicorn ne recharge pas les modules à chaud). En parallèle, la mission d'implémentation #3 (`logiciel gestion vinted`, édition page d'accueil) s'est terminée avec 492 événements et sans erreur — diff en attente de relecture humaine dans Validations.

## 2026-12-01 (fin de journée) — Fusion PR #3 : fondations Claude Ads (dormant)

- PR #3 fusionnee dans main (merge commit) : module publicitaire offline-only — contrats de brouillon, calculs deterministes, politique locale fermee, migration additive 9 (4 tables ads), apercu UX dev-only (VITE_ADS_PREVIEW=true + mode dev requis, absent en production meme avec le flag).
- **Aucune activation** : runtime_gate bloquant par defaut, aucune route API Ads, aucun acces compte, aucune depense. Gates P0 (isolation OS, autorite humaine authentifiee, runner ACP fail-closed) documentes dans docs/ROADMAP_CLAUDE_ADS.md, non implementes — requis avant toute connexion.
- Correctifs d'integration appliques lors de la recette Windows : renommage adsPreviewChecks.mjs (collision de casse Windows cassant le build) ; renumérotation migration 8→9 (la base active enregistrait deja une version 8 sans rapport — vestige du schema initial).
- Migration 9 appliquee sur la base active : 4 tables ads creees vides, donnees SEO intactes (18 opportunites, 5047 lignes GSC), integrity_check ok. Note : app.py ouvre ses connexions via sqlite3.connect brut — les migrations s'appliquent manuellement (python engine/db.py ou get_connection), comportement preexistant documente ici.
- Validation : 106/106 tests unitaires, 11/11 tests Node, build production OK, lint 0 erreur, test d'integration sur copie de la base reelle.
- Prochaines etapes Ads : recueillir l'avis UX du proprietaire sur l'aperçu (demande roadmap), puis gates P0 avant toute activation.

### Avis UX propriétaire sur l'aperçu Publicité (2026-12-01)

Retour du propriétaire après essai du parcours complet en mode dev : **positif — « très bien, simple et ludique »**. La demande de la roadmap (recueillir l'avis sur la simplicité avant de développer plus) est satisfaite. Les étapes suivantes du module Ads restent conditionnées aux gates P0 (isolation OS, autorité humaine) avant toute connexion ; le développement UX peut continuer sur cette validation (contrats serveur, persistance, intégration Keyword Planner/opportunités — sans activation).

### Phase 2 Ads — conversion des exports réels de l'interface Google Ads (2026-12-01)

- Nouveau module `engine/ads/ui_export.py` : convertit un export CSV réel de l'interface web Google Ads (FR ou EN) vers la projection stricte, puis `normalize_report` reste le validateur final (défense en profondeur).
- Gère : lignes de titre, ligne Total, noms de colonnes localisés, coûts en unités monétaires convertis en micros exacts (Decimal), dates jj/mm/aaaa FR → ISO, délimiteurs `;` (FR) / `,` (EN).
- Philosophie inchangée — rejet plutôt que devinette : symboles monétaires, séparateurs de milliers, décimales incohérentes, canaux non-Search, unicode homoglyphe, UTF-16, largeurs incohérentes, locale non déclarée ou non supportée. 27 tests de robustesse incluant entrées hostiles.
- Limite honnête documentée dans les tests : une inversion jour/mois avec jour ≤ 12 est indétectable syntaxiquement ; la protection réelle est la fenêtre déclarée dans normalize_report qui rejette la date inversée.
- **Chemin utilisateur pour exporter** : interface Google Ads web → rapport Campagnes avec segment Date (jour) → ajouter la colonne **ID de campagne** (non incluse par défaut) + type de campagne, devise, impressions, clics, coût, conversions → Télécharger au format CSV (pas Excel) → déclarer la locale fr ou en à l'import. Le mapping est fixture-verified contre la documentation, PAS live-verified contre un export réel de compte : première utilisation réelle = validation du mapping, toute variante inconnue doit être ajoutée explicitement.
- Aucune persistance, aucune connexion, aucune activation — inchangé.

## Gate 1 Ads — implémentation initiale de l'isolation Windows (2026-12-01)

- Nouveaux artefacts hors runtime Ads : `scripts/ads_isolation/Install-StudioAdsWorker.ps1`, `Test-StudioAdsIsolationStatic.ps1`, `worker_probe.py`, `run_isolation_test.py`, contrat `engine/ads/isolation_contract.py` et documentation `docs/ADS_GATE1_WINDOWS.md`.
- Décision d'architecture : tâche planifiée S4U sans mot de passe stocké ; mot de passe initial du compte généré en mémoire seulement ; échange hors profil/dépôt sous `C:\ProgramData\studio-ads\exchange` ; ACL NTFS, droits de logon, pare-feu sortant et copie hashée de la probe prévus par le script d'installation.
- Vérifications déjà exécutées sans droits admin : `python -m compileall engine/ads scripts/ads_isolation tests/unit/test_ads_isolation_contract.py` OK ; 8/8 tests unitaires `test_ads_isolation_contract.py` OK ; smoke test local de `worker_probe.py` OK ; orchestrateur avant installation correctement fail-closed avec `static_audit_failed` et sortie 2.
- Non encore validé : création réelle du compte, ACL, droits de logon, pare-feu, tâche S4U et probe sous identité worker. Ces étapes exigent un PowerShell administrateur ; procédure exacte dans `docs/ADS_GATE1_WINDOWS.md`. Le gate 1 n'est donc PAS encore déclaré vert.
- Aucune activation Ads, aucune connexion Google Ads, aucune route backend publicitaire et aucune modification de la base active.

## Gate 1 Ads — test dynamique réel et blocage loopback (2026-12-01)

- Installation administrateur finalement réussie : compte `studio-ads-worker` actif non administrateur, ACL exchange/NTFS, droits de logon, règle pare-feu sortante et tâche `MarketingStudioAdsIsolationProbe` en `S4U + Limited`. Windows exige le mot de passe du compte une fois en mémoire pour enregistrer une tâche S4U sous un autre utilisateur ; il n'est ni affiché ni persisté par le Planificateur.
- Corrections après revue indépendante : nettoyage propriétaire sans nom fourni par le worker, listener loopback contrôlé obligatoire, contrat strict de couverture des probes, environnement absent rejeté, Python lancé avec `-I`, audit fail-closed sur l'appartenance Administrateurs, chemins système absolus et écriture d'entrée atomique.
- Test réel `python scripts\ads_isolation\run_isolation_test.py` exécuté sous l'identité worker : rapport local `reports/generated/ads-isolation/ads-isolation-20261201T180957Z-a34a101f84.json`. Résultat : `filesystem_isolation_passed=true`, audit statique critique PASS, identité/SID exacts, lectures base/clients/profil/secrets refusées, écritures hors `out` refusées, écriture `out` autorisée, Internet externe `example.com:80` bloqué.
- Échec unique et bloquant : connexion du worker à un listener loopback contrôlé `127.0.0.1` **autorisée**. La règle Windows Firewall standard ne suffit donc pas à fermer loopback. `full_gate1_passed=false` : le gate 1 complet n'est PAS validé et ne doit autoriser aucune connexion Ads.
- Décision utilisateur : documenter l'échec sans improviser un filtre WFP bas niveau sur le poste réel. Trajectoires légitimes : repli hors connexion/import CSV, ou chantier séparé WFP réversible testé d'abord en VM.
- Vérifications locales après corrections : 12/12 tests unitaires `test_ads_isolation_contract.py`, compilation Python ciblée et parse PowerShell des scripts OK.

## Pivot Ads — connexion Google Ads réelle en lecture seule (2026-12-01)

- Décision propriétaire définitive : abandon des exigences d'isolation système Windows du module Ads. Les artefacts gate 1 sont conservés comme archive/preuve mais ne sont plus une dépendance du runtime Ads. `docs/ADS_GATE1_WINDOWS.md` documente une restauration ciblée future, à valider humainement et non bloquante.
- Nouveau connecteur `engine/ads/google_api.py` : SDK officiel Google Ads, configuration locale hors dépôt, service account, auto-sélection du compte unique accessible, messages d'erreur bornés, lecture seule uniquement. Aucune mutation, activation ni dépense n'est implémentée.
- Nouvelles routes backend existantes : `POST /api/projects/{project_id}/ads/test-connection` et `GET /api/projects/{project_id}/ads/overview?days=N`.
- Nouvel écran frontend `Publicité` visible sans flag développeur : test de connexion réel, compte, dépenses, impressions, clics, CTR, CPC moyen, conversions, coût/conversion, ROAS et tableaux lorsque des lignes existent. Aucune métrique fictive n'est affichée.
- Keyword Planner réutilise désormais l'auto-sélection du compte unique lorsque `MARKETING_STUDIO_ADS_CUSTOMER_ID` est absent ; un identifiant explicitement invalide reste bloquant et la configuration par projet reste prioritaire.
- Preuve réelle sur ce poste : `CustomerService.ListAccessibleCustomers` retourne 1 compte ; compte sélectionné `5949376709`, nom Google Ads `vintalyze`, devise EUR, fuseau Europe/Paris. Requête GAQL campagnes/métriques du 2026-11-02 au 2026-12-01 exécutée avec succès (`completed`, `row_count=0`). Zéro ligne signifie absence de campagne/diffusion mesurée sur la période, pas une erreur simulée.
- Preuve réelle Keyword Planner : requête lecture seule `logiciel gestion vinted` (France/français) exécutée sans Customer ID d'environnement ; résultat réel `completed`, volume mensuel moyen 10.
- Validation navigateur : onglet Publicité affiché avec le compte réel ; clic sur « Tester la connexion Google Ads » → « Connexion réussie en lecture seule ».
- Vérifications locales : 41/41 tests ciblés (`test_ads_google_api.py`, `test_keyword_discovery.py`) passent ; compilation backend/connecteur OK ; `npm run lint` et `npm run build` passent. Le lint conserve des avertissements non bloquants, majoritairement préexistants ; un avertissement React concerne le chargement initial du nouvel écran Publicité.
- Limite actuelle : les données ne sont pas encore persistées localement, il n'y a pas encore de graphique d'évolution riche ni de création contrôlée de campagnes. La prochaine étape fonctionnelle est l'amélioration du dashboard réel et la recherche de mots-clés intégrée, pas une nouvelle architecture.

## Module Google Ads V1 — finalisation fonctionnelle contrôlée (2026-12-02)

### Réalisé et vérifié

- **Synchronisation réelle persistée** : `engine/ads/performance.py` collecte l'API Google Ads en lecture seule puis écrit `ads_performance_daily` par projet/compte/campagne/date avec contrainte anti-doublon. Les relectures Google mettent à jour la ligne existante sans créer de doublon. `ads_sync_runs` conserve les exécutions, erreurs, compte et volumes.
- **Preuve live lecture seule** : après redémarrage uvicorn, `POST /api/projects/vintalyze/ads/sync` a retourné `completed`, `row_count=0`, `upserted_count=0`. Zéro ligne reste une absence de diffusion mesurée sur la période, pas une erreur ni une donnée fictive.
- **Dashboard performance** : graphique quotidien impressions/clics/dépenses, métriques impressions, clics, CTR, CPC moyen, dépenses, conversions, CPA et ROAS, filtres période/campagne, état vide explicite et bouton de synchronisation. La vue `GET /ads/overview` lit strictement SQLite et ne déclenche aucun appel réseau.
- **Recherche publicitaire** : Keyword Planner expose concurrence, indice de concurrence et enchères haut de page basse/haute lorsque disponibles. `ads_keyword_metrics` conserve le dernier état ; `ads_keyword_observations` conserve un historique par empreinte de métriques sans dupliquer une observation inchangée.
- **Preuve live Keyword Planner** : `POST /api/projects/vintalyze/ads/keywords/refresh` a retourné `completed`, 5 idées reçues, 5 métriques créées et 5 observations persistées. Les volumes restent des estimations Google Ads distinctes des preuves GSC.
- **Jointure SEO/Ads** : `GET /ads/keywords` normalise les requêtes et rapproche métriques Keyword Planner, impressions/clics/positions GSC 28 jours et opportunités SEO sans additionner des définitions incompatibles. Des recommandations publicitaires peuvent être créées dans le système de validations existant.
- **Assistant propriétaire réutilisé** : le parcours validé est intégré à l'onglet Publicité. Il prépare une campagne Google Search schema_version=2 : objectif, pays/langue, groupe d'annonces, mots-clés exacts, budget quotidien, dates, landing HTTPS, titres/descriptions responsive Search, état de mesure, hypothèses financières et prévisualisation. La V1 interface crée un groupe principal configurable ; le contrat backend accepte déjà jusqu'à 10 groupes.
- **Brouillons persistés et reprise** : versions immutables, digest, optimistic locking, statuts `pending_local_review`, `reviewed_local`, `revision_requested`, `rejected`. Un brouillon de recette réel a été enregistré dans la base active (`Test local V1 Search`), relu localement puis retrouvé après redémarrage du backend.
- **Garde-fous création** : validation stricte backend, budget quotidien plafonné par `ads_project_policy`, politique d'écriture séparée `ads_write_policy` à 0, journal `ads_operations`, création Google Search implémentée seulement derrière relecture humaine + politique d'écriture + validate_only/statut PAUSED/confirmation. Preuve réelle : l'appel `/create` du brouillon relu est bloqué car le compte est conservé en lecture seule. Aucune campagne réelle ni dépense n'a été créée.
- **Rentabilité** : distinction explicite entre clics/dépenses/conversions rapportées par Google Ads, inscriptions gratuites, abonnements payants, revenus et remboursements business (`ads_conversion_facts`). Checklist de mesure affichée sans modifier le site production. Les entrées manuelles sont marquées `manual_unverified`.
- **Méthodes Claude Ads activées** : 10 skills projet (`ads-google`, `ads-plan`, `ads-create`, `ads-budget`, `ads-math`, `ads-landing`, `ads-monitor`, `ads-report`, `ads-optimize`, `ads-attribution`) transforment les références en procédures exécutables centrées sur les modules réels. `engine/ads/insights.py` produit observations, entrées manquantes et recommandations non mutatives.
- **Plan quotidien** : missions déterministes `ads_mesure` (synchronisation/contrôle hebdomadaire) et `ads_opportunite` (revue d'une recommandation et préparation d'un brouillon) intégrées au workplan anti-doublon existant.
- **Séparation clients** : Vintalyze est explicitement activé avec plafond local 50 €/jour ; Pianity reste désactivé, 0 brouillon, 0 métrique publicitaire et politique d'écriture inactive. Un bug de politique désactivée (plafond technique 0 refusé par CHECK) a été trouvé en recette et corrigé.

### Vérifications exécutées

- Suite unitaire complète : **163/163 tests passés** avant les derniers tests ajoutés ; tests ciblés Ads V1 ensuite **6/6**.
- Tests frontend Node : **11/11** (`adsPreview` 6/6, `adsDesign` 5/5). `npm run build` réussi. `npm run lint` ne signale aucune erreur, avec avertissements non bloquants dont plusieurs préexistants.
- Backend réel redémarré puis routes vérifiées : overview, keywords, drafts, profitability, analysis, sync et refresh Keyword Planner.
- Parcours navigateur automatisé Chromium/Playwright : onglet Publicité, Performance, Recherche, Brouillons, reprise du brouillon et Rentabilité affichés ; aucun `pageerror` JavaScript.
- Persistance après redémarrage : le brouillon Vintalyze et les métriques/requêtes persistées restent disponibles ; Pianity reste isolé.

### Limites honnêtes restantes

- Aucune campagne réelle, activation, `validate_only` distant ou dépense n'a été exécutée : la politique d'écriture reste volontairement inactive.
- La création distante est implémentée mais son chemin non bloqué ne pourra être recetté qu'après autorisation explicite et provisionnement hors code de `ads_write_policy`.
- L'assistant V1 expose un groupe d'annonces configurable ; les groupes multiples sont supportés par le contrat backend mais pas encore par l'interface guidée.
- La réconciliation automatisée paiements/abonnements n'existe pas encore : les faits business peuvent être enregistrés par API, mais leur source doit être vérifiable avant d'être traitée comme réelle.
- Les fichiers Windows d'isolation restent archivés ; aucune infrastructure WFP/isolation nouvelle n'a été réintroduite.

## Correctifs module Influenceurs — analyse linguistique et filtre par recherche (2026-12-05)

- Corrige la cause des recherches Vintalyze marquees `completed` mais avec erreur sur chaque chaine : `detect_language_profile` avait ete extrait dans `engine/language_detect.py` sans etre importe dans `engine/influencer_youtube.py`. L'erreur interrompait l'analyse avant extraction des e-mails ; il s'agissait donc d'un bug applicatif, pas d'une absence certaine de contacts.
- Ajoute un test de non-regression sans reseau qui reproduit le `NameError` initial puis valide la detection francaise du profil. La verification ciblee influenceurs passe : **6/6 tests**.
- Ajoute un filtre backend `GET /api/influencers?search_id=...` fonde sur `influencer_search_results` et verifie par test qu'une recherche d'un autre projet ne fuite pas dans la liste du projet courant.
- Le dashboard affiche maintenant un bouton **Resultats** sur chaque recherche et un filtre actif **recherche / tout voir** dans la table. Le filtre est reinitialise au changement de projet.
- Verification sur la base reelle apres redemarrage local : la recherche `6c12d4bedeee` compte 27 profils lies ; la liste filtree en affiche 26 par defaut car `SunLight` est actuellement au statut `excluded` (visible en choisissant le statut Exclu). Build frontend production reussi ; lint sans erreur, avec avertissements non bloquants majoritairement preexistants.
## Simplification du dashboard Influenceurs (2026-12-05)

- Le formulaire de recherche retire les paramètres avancés demandés par le propriétaire : **abonnés max**, **vues moyennes min**, **score min** et **activité < jours**. Le backend conserve ces capacités pour compatibilité/presets existants, mais l'interface simplifiée envoie explicitement ces critères à `null` afin qu'aucun filtre invisible ne s'applique.
- L'historique des recherches devient compact : titre tronqué, date, statut et compteurs sur une ligne dense, progression affichée seulement pendant une exécution active. Trois recherches sont visibles par défaut ; le bouton **voir tout** déplie l'historique chargé.
- Le bouton **Résultats** et le filtre de table par recherche sont conservés. Aucune logique moteur ni collecte YouTube n'a été modifiée.
- Vérifications : build frontend production réussi, nouvel asset servi par uvicorn, tests unitaires influenceurs **6/6**, lint frontend sans erreur avec avertissements non bloquants préexistants. Vérification visuelle automatisée non exécutée car le navigateur local n'a pas répondu à l'automatisation.

## CRM Influenceurs multimarque et assistant Devin — validation finale (2026-12-05)

- Refonte du module Influenceurs en CRM commercial multimarque : contacts indépendants par marque, statuts, dossier commercial, chronologie, actions recommandées, brouillons, offres mentionnées non validées, paramètres de suivi/IA, templates versionnés et statistiques réelles dans la messagerie.
- Assistant Devin spécialisé intégré par ACP en mode `plan`, workspace isolé sans secrets SMTP/IMAP ni capacité d'envoi. Missions asynchrones persistées avec session, usage réel, annulation, reprise honnête après interruption, limite de deux missions simultanées par marque et réutilisation des résultats valides déjà calculés pour une entrée inchangée.
- Skills ajoutés : `influencer-core`, `influencer-analysis`, `influencer-outreach`, `influencer-reply`, `influencer-followup`, `influencer-negotiation`, `influencer-report`. Sorties JSON validées par `engine/influencer_contracts.py` ; une réponse invalide est rejetée sans être exploitée.
- Backend déterministe : validation d'envoi liée au contenu exact et au destinataire/compte, invalidation après modification, verrou transactionnel contre double envoi, audit, exclusions/désinscriptions/refus clairs, arrêt des relances après réponse ou bounce, synchronisation IMAP ciblée par expéditeurs commerciaux, déduplication, reprise après interruption et mention honnête que la surveillance dépend du PC/studio démarré.
- Preuves Devin réelles sur la copie de validation : analyse Lauve/Vintalyze valide (`9b19041f1aaa49`, 23 500 tokens, 0 caractère de remplacement après correction d'encodage Windows) ; première mission outreach rejetée correctement car JSON structurellement invalide (21 338 tokens) ; seconde mission outreach valide (`b6a848528f9d45`, 18 309 tokens, 2 variantes). Total observé sur ces trois missions : 63 147 tokens. Enregistrement d'une variante en brouillon vérifié avec `generation_method=devin` et destinataire correct ; enregistrement template personnalisé/versionné vérifié.
- Tests exécutés : suite unitaire complète **308 passés, 1 skipped** ; cycle SMTP/IMAP local, threading, déduplication, désinscription, exclusion, double envoi, validation invalidée, isolation multimarque et import de bounce couverts. Suite complète `tests` : **315 passés, 1 skipped, 1 échec préexistant/data-dépendant** (`test_keywords_position_ponderee` attendait >=60 impressions GSC réelles alors que la donnée live vaut 53 ; aucun lien avec le CRM).
- Frontend : build production OK ; lint sans erreur mais avec avertissements préexistants/non bloquants. Captures finales dans `storage/validation-evidence/` (`crm-01-vue-generale.png`, `crm-02-dossier-assistant.png`, `crm-03-validation-envoi.png`). Ces artefacts locaux et les bases SQLite ne sont pas destinés au commit.
- Limites honnêtes : pas de fonctionnement cloud lorsque le studio/PC est arrêté ; l'acceptation SMTP ne prouve pas la remise finale ; les bounces sont importés seulement lorsque le retour mentionne le destinataire commercial connu ; l'automatisation IA reste désactivée par défaut ; aucun envoi réel vers un influenceur n'a été effectué pendant la validation.
