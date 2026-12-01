# Conception des gates P0 — module Publicité

**Date : 2026-12-01. Statut : conception non implémentée. Aucune activation Ads tant que ces gates ne sont pas démontrés par des tests.**
**Principe directeur : un agent Devin ne doit jamais pouvoir ni dépenser, ni s'auto-approuver, ni lire les secrets publicitaires — même s'il est compromis, bogué ou mal instruit.**

## Pourquoi ces gates existent

Le studio tourne aujourd'hui sous le compte Windows unique du propriétaire. Une mission Devin lancée depuis ce compte hérite de tout : fichiers, variables d'environnement, navigateur connecté au compte Google, base SQLite du studio, API locale. Un worktree et le mode plan ne sont pas des frontières. Les trois gates ci-dessous sont les conditions minimales avant toute connexion au compte Ads — même en lecture seule.

## Gate 1 — Isolation de l'exécution (hôte de confiance)

**Objectif :** le processus de traitement des données Ads ne peut accéder qu'à un répertoire d'entrées assainies et écrire qu'une sortie JSON. Pas de réseau sauf le broker, pas de secrets, pas de base du studio.

**Conception Windows (par ordre de préférence) :**

1. **Compte utilisateur Windows dédié** `studio-ads-worker` (non administrateur, sans profil navigable) :
   - le worker tourne via `runas` ou une tâche planifiée sous cette identité ;
   - ACL NTFS explicites : le répertoire du studio, `clients/`, `storage/`, les fichiers de secrets et le profil utilisateur du propriétaire sont **refusés** en lecture pour ce compte ;
   - seul un répertoire d'échange `exchange/` est accessible : `in/` (entrées écrites par le service, lecture seule pour le worker) et `out/` (sortie JSON, écriture seule pour le worker) ;
   - variables d'environnement réduites à une liste positive (PATH minimal, pas de variables héritées du propriétaire) ;
   - aucune session interactive, aucun navigateur installé/utilisable dans ce profil.
2. **Alternative plus forte si Hyper-V/WSL2 disponible** : le worker dans une VM ou distribution WSL dédiée sans accès réseau par défaut, l'échange passant par un partage contrôlé. À évaluer ; le compte dédié reste le minimum.
3. **Test de preuve obligatoire** : depuis l'identité worker, tenter de lire `storage/marketing-studio.db`, un fichier client et le profil propriétaire doit échouer ; tenter d'écrire hors `out/` doit échouer. Le test est automatisé et son échec est bloquant (voir gate 3).

**Critère de validation :** test d'isolation automatisé vert, exécuté sous l'identité worker réelle, pas une simulation.

## Gate 2 — Autorité humaine authentifiée

**Objectif :** une approbation dans le studio représente un acte humain vérifiable qu'aucun processus de la machine worker — ni aucun agent — ne peut forger.

**Conception :**

1. **Secret d'approbation** généré une fois, stocké dans un fichier lisible uniquement par le compte propriétaire (ACL refusant `studio-ads-worker`), jamais dans Git, jamais dans la base, jamais dans un log.
2. **Jetons d'approbation signés** : chaque validation Ads produit un jeton HMAC(payload canonique + secret) contenant l'identifiant exact du brouillon, sa version, son digest SHA-256, l'horodatage et l'identité de l'approbateur. Le jeton n'est valide que pour ce digest exact — modifier une virgule du brouillon l'invalide.
3. **Surface d'approbation séparée** : l'endpoint de validation Ads exige une authentification (mot de passe local du propriétaire ou Windows Hello selon faisabilité — à trancher à l'implémentation) et n'est jamais appelé par le worker ; les requêtes sans authentification valide sont rejetées même depuis localhost.
4. **Journal d'audit append-only** : chaque approbation/refus est écrit dans un journal dont le fichier est en écriture seule pour le service et inaccessible au worker.
5. **Portée honnête** : même validée, une approbation reste une **marque de relecture** sans effet distant — la création réelle de campagne reste manuelle dans l'interface Google Ads tant qu'aucun chantier d'écriture n'est autorisé.

**Critère de validation :** tests démontrant qu'un jeton forgé sans le secret, un jeton pour un digest modifié, et un appel non authentifié depuis localhost sont tous rejetés.

## Gate 3 — Runner de mission fail-closed

**Objectif :** toute mission Ads refuse de démarrer si les gates 1 et 2 ne sont pas démontrés au moment du lancement — pas de warning, pas de mode dégradé.

**Conception :**

1. Au démarrage de toute mission Ads, le backend exécute le test d'isolation (gate 1) et vérifie la présence du secret d'approbation correctement protégé (gate 2) ; tout échec = refus immédiat avec message explicite.
2. La mission ne reçoit jamais de prompt généraliste ni d'outil arbitraire ; liste positive d'opérations fixes côté serveur, identifiants de projet déterminés côté serveur.
3. Aucune confirmation ACP ne vaut décision financière ; les permissions inconnues, périmées ou d'une autre session font échouer la mission.
4. Le runner existant du studio SEO n'est pas réutilisé : runner dédié, configuration minimale, environnement réduit.

**Critère de validation :** test démontrant que la mission refuse de démarrer dans chacun des cas dégradés (isolation cassée, secret absent, ACL élargie, permission invalide).

## Ce qui reste possible sans les gates (et permis aujourd'hui)

- Travail hors connexion : imports CSV manuels, calculs, brouillons, aperçu UX, persistance locale des brouillons sans aucune route activable.
- Si l'isolation s'avère irréalisable sur ce poste : la trajectoire de repli documentée est l'import manuel CSV et le travail hors connexion — jamais la connexion directe.

## Ordre d'implémentation proposé

1. Gate 1 (compte dédié + ACL + test d'isolation automatisé) — la plus structurante ;
2. Gate 2 (secret, jetons HMAC, endpoint authentifié, journal) — dépend de la frontière créée par gate 1 ;
3. Gate 3 (runner fail-closed) — câble les deux premières ;
4. Seulement ensuite : broker de lecture, puis persistance serveur complète et synergie SEO/Ads.
