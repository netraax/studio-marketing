"""Moteur de plan de travail quotidien — generation et verification DETERMINISTES.

Aucun token IA : le planning est calcule depuis les donnees reelles SQLite
(recommandations, implementations, runs Devin, articles, mesures GSC).

Principes :
- chaque mission a une cle fonctionnelle stable (anti-doublon, survive aux jours)
- chaque etape a un critere de verification evaluable sur l'etat reel
- la reconciliation recalcule les etats a chaque lecture — une action faite
  depuis un autre onglet est detectee automatiquement
- jamais de mission terminee sur simple arret d'un processus : il faut la preuve
- certaines etapes sont humaines par nature (relire un diff) — marquees 'manuel'
  et distinguees dans l'UI
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

MAX_MISSIONS_PER_DAY = 3
CYCLE_INTERVAL_DAYS = 6  # un cycle SEO par semaine maximum

DONE_REC_STATES = ("production_confirmee", "mesure_en_cours", "terminee")
ACTIVE_IMPL_STATES = ("en_cours", "modifications_pretes", "commit_effectue", "push_effectue", "creation_worktree")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def today_str() -> str:
    return date.today().isoformat()


def week_key(d: date | None = None) -> str:
    d = d or date.today()
    iso = d.isocalendar()
    return f"{iso[0]}W{iso[1]:02d}"


def _rows(conn, q, params=()):
    conn.row_factory = sqlite3.Row
    return [dict(r) for r in conn.execute(q, params).fetchall()]


# ---------------------------------------------------------------------------
# Collecte de l'etat reel du projet
# ---------------------------------------------------------------------------

def project_state(conn: sqlite3.Connection, project_id: str) -> dict:
    recs = _rows(conn, """
        SELECT id, action_type, title, detail, priority, lifecycle, validation_status, scheduled_date
        FROM recommendations WHERE project_id=? AND lifecycle NOT IN ('fusionnee','rejetee','terminee')
    """, (project_id,))
    impls = _rows(conn, """
        SELECT i.id, i.status, i.run_id, i.branch, i.created_at,
               GROUP_CONCAT(ir.recommendation_id) AS rec_ids
        FROM implementations i LEFT JOIN implementation_recs ir ON ir.implementation_id = i.id
        WHERE i.project_id=? GROUP BY i.id ORDER BY i.id DESC
    """, (project_id,))
    runs = _rows(conn, """
        SELECT run_id, mission_type, status, started_at, ended_at FROM devin_runs
        WHERE project_id=? ORDER BY started_at DESC LIMIT 30
    """, (project_id,))
    articles_versions = _rows(conn, """
        SELECT recommendation_id, COUNT(*) AS n FROM article_versions GROUP BY recommendation_id
    """)
    opp_count = conn.execute(
        "SELECT COUNT(*) FROM opportunities WHERE project_id=? AND status='proposed' AND (score>=70 OR type='keyword_discovery')",
        (project_id,)).fetchone()[0]
    last_engine = conn.execute(
        "SELECT MAX(started_at) FROM missions WHERE project_id=? AND status IN ('completed','partial')",
        (project_id,)).fetchone()[0]
    published = _rows(conn, """
        SELECT id, title, validated_at FROM recommendations
        WHERE project_id=? AND validation_status='published'
    """, (project_id,))
    measurements = _rows(conn, """
        SELECT recommendation_id, measured_at FROM measurements WHERE project_id=?
    """, (project_id,)) if _has_table(conn, "measurements") else []
    ads_sync = conn.execute(
        "SELECT MAX(ended_at) FROM ads_sync_runs WHERE project_id=? AND status='completed'",
        (project_id,)).fetchone()[0] if _has_table(conn, "ads_sync_runs") else None
    ads_drafts = conn.execute(
        "SELECT COUNT(*) FROM ads_campaigns WHERE project_id=?", (project_id,)).fetchone()[0] if _has_table(conn, "ads_campaigns") else 0
    active_types = set()
    active_keys = {}
    if _has_table(conn, "workplan_missions"):
        rows_t = conn.execute(
            "SELECT mission_type, mission_key FROM workplan_missions WHERE project_id=? AND status NOT IN ('terminee','ignoree','echouee')",
            (project_id,)).fetchall()
        active_types = {r[0] for r in rows_t}
        for mission_type, mission_key in rows_t:
            active_keys.setdefault(mission_type, set()).add(mission_key)
    # Signaux issus exclusivement des dernières fenêtres GSC réelles.
    signals = {}
    if _has_table(conn, "gsc_stats"):
        daily = _rows(conn, """
            SELECT dimension_keys AS day, clicks, impressions, collected_at
            FROM gsc_stats WHERE project_id=? AND dimensions='date' AND data_nature='real'
            ORDER BY collected_at, id
        """, (project_id,))
        by_day = {r["day"]: r for r in daily}
        signals["gsc_latest"] = max(by_day, default=None)
        signals["gsc_collected"] = max((r["collected_at"] for r in daily), default=None)
        window = conn.execute("""
            SELECT start_date, end_date FROM gsc_stats
            WHERE project_id=? AND dimensions='query,page' AND data_nature='real'
            ORDER BY end_date DESC, collected_at DESC, id DESC LIMIT 1
        """, (project_id,)).fetchone()
        if window:
            qp = _rows(conn, """
                SELECT dimension_keys, impressions, clicks, position FROM gsc_stats
                WHERE project_id=? AND dimensions='query,page' AND data_nature='real'
                  AND start_date=? AND end_date=?
            """, (project_id, window[0], window[1]))
            signals["query_window_end"] = window[1]
            signals["query_rows"] = len(qp)
            signals["query_impressions"] = sum(r["impressions"] or 0 for r in qp)
            signals["query_clicks"] = sum(r["clicks"] or 0 for r in qp)
            signals["near_top"] = sum(1 for r in qp if r["position"] is not None and 4 <= r["position"] <= 20 and (r["impressions"] or 0) >= 20)
        # Comparaison de deux fenêtres de 14 jours, uniquement si toutes les dates existent.
        if by_day:
            try:
                end = date.fromisoformat(max(by_day))
                days = [(end - timedelta(days=i)).isoformat() for i in range(28)]
                if all(d in by_day for d in days):
                    signals["recent_clicks"] = sum(by_day[d]["clicks"] or 0 for d in days[:14])
                    signals["previous_clicks"] = sum(by_day[d]["clicks"] or 0 for d in days[14:])
            except ValueError:
                pass
    signals["ads_spend_without_conversion"] = []
    if _has_table(conn, "ads_performance_daily") and ads_sync:
        signals["ads_spend_without_conversion"] = _rows(conn, """
            SELECT campaign_id, MAX(campaign_name) AS name, SUM(clicks) AS clicks,
                   SUM(cost_micros) AS cost_micros
            FROM ads_performance_daily
            WHERE project_id=? AND data_nature='real' AND date>=? AND date<=?
            GROUP BY customer_id, campaign_id
            HAVING SUM(clicks)>=20 AND SUM(cost_micros)>0 AND SUM(conversions)=0
            ORDER BY SUM(cost_micros) DESC LIMIT 3
        """, (project_id, (date.today()-timedelta(days=30)).isoformat(),
              (date.today()-timedelta(days=7)).isoformat()))
    return {
        "signals": signals,
        "recs": recs, "impls": impls, "runs": runs,
        "versions": {v["recommendation_id"]: v["n"] for v in articles_versions},
        "hot_opportunities": opp_count, "last_engine_cycle": last_engine,
        "published": published, "measurements": measurements,
        "active_mission_types": active_types, "active_mission_keys": active_keys,
        "latest_ads_sync": ads_sync, "ads_draft_count": ads_drafts,
    }


def _has_table(conn, name) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


# ---------------------------------------------------------------------------
# Templates de missions — chaque generateur produit 0 ou 1 mission candidate
# ---------------------------------------------------------------------------

def step(sid, label, vtype, manual=False, **kw):
    s = {"id": sid, "label": label, "type": vtype, "manual": manual}
    s.update(kw)
    return s


def tmpl_suivi_implementation(impl: dict) -> dict:
    """Mission dynamique de suivi — existe tant qu'une implementation n'est pas finalisee."""
    rid_list = [int(x) for x in (impl.get("rec_ids") or "").split(",") if x.strip().isdigit()]
    return {
        "mission_key": f"suivi-impl:{impl['id']}",
        "mission_type": "suivi_implementation",
        "priority": "haute",
        "theme": "suivre la réalisation en cours",
        "title": f"Finaliser la mise en œuvre #{impl['id']}",
        "estimated_minutes": 20,
        "reason": "une mise en œuvre est en cours — elle ne produit de la valeur que lorsqu'elle est publiée et mesurée",
        "links": {"implementation_id": impl["id"], "rec_ids": rid_list, "run_id": impl.get("run_id")},
        "instructions": [
            "Vérifiez ce que Devin a modifié (diff dans Validations).",
            "Autorisez le commit puis envoyez la branche sur GitHub.",
            "Créez la Pull Request depuis le studio, vérifiez conflits et contrôles.",
            "Autorisez la fusion dans la branche principale — votre décision, irréversible.",
            "Attendez le déploiement : la fusion n'est PAS le déploiement.",
            "Vérifiez la correction réellement visible en ligne, puis confirmez la publication.",
        ],
        "verify": {"steps": [
            step("devin_done", "Mission Devin terminée", "run_done"),
            step("diff", "Modifications de Devin vérifiées", "manual", manual=True),
            step("commit", "Commit effectué", "impl_status", states=["commit_effectue", "push_effectue", "production_confirmee"]),
            step("push", "Branche envoyée sur GitHub", "impl_status", states=["push_effectue", "production_confirmee"]),
            step("pr_created", "Pull Request créée", "pr_created"),
            step("pr_checks", "Conflits et contrôles GitHub vérifiés", "manual", manual=True),
            step("pr_merged", "Fusion dans la branche principale effectuée", "pr_merged"),
            step("deploy_wait", "Déploiement terminé — correction visible en ligne", "deploy_verified", manual=True),
            step("production", "Publication confirmée — suivi SEO démarré", "impl_status", states=["production_confirmee"]),
        ]},
        "completion_mode": "mixte",
    }


def tmpl_corrections_techniques(recs: list[dict]) -> dict:
    ids = [r["id"] for r in recs]
    titles = " + ".join(r["title"].split("(")[0].strip()[:40] for r in recs[:3])
    return {
        "mission_key": "tech:" + ",".join(str(i) for i in sorted(ids)),
        "mission_type": "corrections_techniques",
        "priority": "haute",
        "theme": "fondations techniques",
        "title": f"Corrections techniques groupées ({len(recs)})",
        "estimated_minutes": 15,
        "reason": f"ces corrections de fondation sont compatibles — une seule mission groupée économise des tokens : {titles}",
        "links": {"rec_ids": ids},
        "instructions": [
            f"Dans Validations, approuvez les {len(recs)} recommandations (cochez-les).",
            "Cliquez « mettre en œuvre en une seule mission » — modèle swe-2-flash-medium suffit.",
            "Répondez aux permissions dans Pilotage si demandé.",
            "Ensuite une mission « Finaliser la mise en œuvre » prendra le relais automatiquement pour toute la publication — vous serez guidé comme la fois précédente.",
        ],
        "verify": {"steps": [
            step("approve", "Recommandations approuvées", "recs_lifecycle",
                 rec_ids=ids, states=["approuvee", "en_cours", "modifications_pretes", "commit_effectue",
                                      "push_effectue", "production_confirmee", "mesure_en_cours", "terminee"]),
            step("implement", "Mise en œuvre lancée — la publication suit dans la mission de finalisation", "impl_exists", rec_ids=ids),
        ]},
        "completion_mode": "mixte",
    }


def tmpl_optimisation_page(rec: dict) -> dict:
    return {
        "mission_key": f"page:{rec['id']}",
        "mission_type": "optimisation_page",
        "priority": "haute" if rec["priority"] == "haute" else "moyenne",
        "theme": "optimisation des pages",
        "title": rec["title"].split("(")[0].strip()[:60],
        "estimated_minutes": 15,
        "reason": (rec.get("detail") or "opportunité mesurée dans vos données GSC")[:200],
        "links": {"rec_ids": [rec["id"]]},
        "instructions": [
            "Relisez les preuves de la recommandation dans Validations (bouton détails).",
            "Approuvez puis cliquez « Mettre en œuvre » — modèle par défaut (travail de contenu).",
            "Suivez la mission, vérifiez le diff attentivement : c'est du contenu visible par vos visiteurs.",
            "Publiez (commit, push, PR, fusion) puis confirmez la production en ligne.",
        ],
        "verify": {"steps": [
            step("approve", "Recommandation approuvée", "recs_lifecycle", rec_ids=[rec["id"]],
                 states=["approuvee", "en_cours", "modifications_pretes", "commit_effectue",
                         "push_effectue", "production_confirmee", "mesure_en_cours", "terminee"]),
            step("implement", "Mise en œuvre lancée — la publication suit dans la mission de finalisation", "impl_exists", rec_ids=[rec["id"]]),
        ]},
        "completion_mode": "mixte",
    }


def tmpl_article(rec: dict, versions: int) -> dict:
    steps_list = [
        step("redaction", "Rédaction Devin disponible", "run_for_article", rec_id=rec["id"]),
        step("import", "Rédaction importée dans l'éditeur", "article_versions", rec_id=rec["id"], minimum=1),
        step("relecture", "Relecture et corrections personnelles", "manual", manual=True),
        step("validation", "Contenu validé", "recs_lifecycle", rec_ids=[rec["id"]],
             states=["approuvee", "en_cours", "modifications_pretes", "commit_effectue",
                     "push_effectue", "production_confirmee"]),
        step("architecture", "Architecture éditoriale validée pour ce site", "editorial_architecture"),
        step("integration", "Intégration au site lancée — la publication suit dans la mission de finalisation", "impl_exists", rec_ids=[rec["id"]]),
    ]
    return {
        "mission_key": f"article:{rec['id']}",
        "mission_type": "article",
        "priority": "moyenne",
        "theme": "contenu éditorial",
        "title": rec["title"].split("(")[0].strip()[:60],
        "estimated_minutes": 50,
        "reason": "un article pilier attire du trafic durable sur les requêtes cibles — relecture humaine obligatoire",
        "links": {"rec_ids": [rec["id"]], "article_rec_id": rec["id"]},
        "instructions": [
            "Ouvrez l'espace éditorial de l'article dans l'onglet Articles — le guidage vous y amène directement.",
            "Cliquez « rédiger avec Devin » si aucune rédaction n'existe encore ; la mission est liée automatiquement au plan.",
            "Quand Devin a terminé, cliquez « importer la rédaction Devin » : cela copie le fichier dans l'éditeur, sans publier quoi que ce soit.",
            "Relisez en entier et éditez — chaque sauvegarde crée une version.",
            "Validez le contenu, puis faites inspecter et valider l'architecture éditoriale du site une première fois.",
            "Cliquez ensuite « intégrer au site » depuis l'article ; la mission de finalisation prend le relais pour commit, push, PR et production.",
        ],
        "verify": {"steps": steps_list},
        "completion_mode": "mixte",
    }


def tmpl_cycle_hebdo() -> dict:
    return {
        "mission_key": f"cycle:{week_key()}",
        "mission_type": "cycle_hebdo",
        "priority": "haute",
        "theme": "analyse de la semaine",
        "title": "Cycle SEO hebdomadaire",
        "estimated_minutes": 25,
        "reason": "la photographie hebdomadaire actualise données, audit et opportunités — une fois par semaine suffit",
        "links": {},
        "instructions": [
            "Lancez « Cycle SEO complet » depuis Pilotage Devin.",
            "Répondez aux permissions — la mission travaille seule ensuite.",
            "Quand elle est terminée, parcourez les nouvelles opportunités et recommandations.",
        ],
        "verify": {"steps": [
            step("cycle_done", "Cycle terminé cette semaine", "engine_cycle_recent", days=7),
            step("review", "Nouvelles opportunités examinées", "manual", manual=True),
        ]},
        "completion_mode": "mixte",
    }


def tmpl_revue_opportunites(count: int) -> dict:
    return {
        "mission_key": f"opps:{week_key()}",
        "mission_type": "revue_opportunites",
        "priority": "moyenne",
        "theme": "veille des opportunités",
        "title": "Examiner les opportunités chaudes",
        "estimated_minutes": 15,
        "reason": f"{count} opportunité(s) prioritaires ou nouvelles demandes Keyword Planner attendent une décision",
        "links": {},
        "instructions": [
            "Ouvrez l'onglet Opportunités, triez par score.",
            "Pour chaque score ≥ 70 ou candidat Keyword Planner : lire les preuves. Qualifier les nouveaux mots-clés avec Devin avant de générer une recommandation, ou ignorer.",
            "Ne transformez que ce qui correspond à votre business.",
        ],
        "verify": {"steps": [
            step("review", "Opportunités examinées et triées", "manual", manual=True),
        ]},
        "completion_mode": "manuel",
    }


def tmpl_ads_sync() -> dict:
    return {
        "mission_key": f"ads-sync:{week_key()}",
        "mission_type": "ads_mesure",
        "priority": "moyenne",
        "theme": "mesure publicitaire",
        "title": "Synchroniser et contrôler les performances publicitaires",
        "estimated_minutes": 10,
        "reason": "la boucle analyser → mesurer exige des données publicitaires persistées et datées — aucune dépense n'est déclenchée",
        "links": {},
        "instructions": [
            "Ouvrez Publicité → Performance.",
            "Cliquez « Synchroniser Google Ads » puis vérifiez la date et le nombre de lignes persistées.",
            "Si aucune ligne n'existe, lisez l'état vide comme une absence de diffusion mesurée — pas comme une erreur à masquer.",
        ],
        "verify": {"steps": [
            step("sync", "Synchronisation Google Ads réussie cette semaine", "ads_sync_recent", days=7),
            step("review", "Métriques et états vides examinés", "manual", manual=True),
        ]},
        "completion_mode": "mixte",
    }


def tmpl_ads_recommendation(rec: dict) -> dict:
    return {
        "mission_key": f"ads-rec:{rec['id']}",
        "mission_type": "ads_opportunite",
        "priority": "haute" if rec["priority"] == "haute" else "moyenne",
        "theme": "opportunités publicitaires",
        "title": rec["title"].split("(")[0].strip()[:70],
        "estimated_minutes": 25,
        "reason": "une opportunité publicitaire fondée sur Keyword Planner/SEO attend une décision humaine",
        "links": {"rec_ids": [rec["id"]]},
        "instructions": [
            "Ouvrez Publicité → Recherche et relisez les volumes, concurrence, enchères et preuves SEO sans les confondre.",
            "Approuvez ou rejetez la recommandation dans Validations.",
            "Si l'opportunité est pertinente, préparez un brouillon Search dans l'assistant puis enregistrez-le.",
            "Relisez le brouillon dans l'onglet Brouillons. Aucune création ou activation réelle n'est autorisée.",
        ],
        "verify": {"steps": [
            step("decision", "Recommandation publicitaire approuvée ou rejetée", "manual", manual=True),
            step("draft", "Brouillon publicitaire persisté si l'opportunité est retenue", "ads_draft_exists"),
        ]},
        "completion_mode": "mixte",
    }


def tmpl_mesures(published: list[dict]) -> dict | None:
    if not published:
        return None
    return {
        "mission_key": f"mesures:{week_key()}",
        "mission_type": "mesures",
        "priority": "moyenne",
        "theme": "mesure des résultats",
        "title": "Vérifier les mesures avant/après",
        "estimated_minutes": 10,
        "reason": f"{len(published)} modification(s) publiée(s) — les mesures J+7/14/28/60/90 arrivent progressivement",
        "links": {},
        "instructions": [
            "Ouvrez la Vue d'ensemble, tableau « Actions SEO et mesures avant/après ».",
            "Lisez les mesures disponibles — « en attente » signifie simplement délai non atteint.",
            "Ne concluez rien avant J+28 minimum.",
        ],
        "verify": {"steps": [
            step("check", "Mesures consultées dans la Vue d'ensemble", "manual", manual=True),
        ]},
        "completion_mode": "manuel",
    }


# ---------------------------------------------------------------------------
# Generation du plan — deterministe, anti-doublon, jamais de remplissage artificiel
# ---------------------------------------------------------------------------

def _age_days(value) -> int | None:
    if not value:
        return None
    try:
        return (date.today() - date.fromisoformat(str(value)[:10])).days
    except (ValueError, TypeError):
        return None


def _analysis_due(state, kind, interval=14):
    if "guided_" + kind in state.get("active_mission_types", set()):
        return False
    for run in state.get("runs", []):
        if run.get("mission_type") != kind:
            continue
        if run.get("status") in ("starting", "running", "awaiting_permission", "queued"):
            return False
        age = _age_days(run.get("ended_at") or run.get("started_at"))
        if run.get("status") in ("completed", "done") and age is not None and age < interval:
            return False
    return True


def tmpl_guided_analysis(kind, title, reason, priority="moyenne"):
    return {
        "mission_key": f"guided:{kind}:{week_key()}",
        "mission_type": "guided_" + kind,
        "priority": priority, "theme": "analyse ciblée",
        "title": title, "reason": reason, "estimated_minutes": 5,
        "links": {"devin_mission_type": kind},
        "instructions": ["Lancez l'analyse proposée avec Devin, puis consultez le rapport et ses preuves.",
                         "Validez la relecture seulement si le livrable répond à la mission. Aucune publication automatique."],
        "verify": {"steps": [
            step("guided_run", "Analyse Devin exécutée", "run_done"),
            step("guided_review", "Rapport et preuves examinés", "manual", manual=True),
        ]}, "completion_mode": "mixte",
    }


def targeted_candidates(state):
    """Au plus une analyse SEO ciblée et un contrôle Ads, sans signal inventé."""
    sig = state.get("signals", {})
    active = state.get("active_mission_types", set())
    out = []
    # L'absence de données appelle une collecte, pas une conclusion SEO.
    age = _age_days(sig.get("gsc_latest"))
    collected_age = _age_days(sig.get("gsc_collected"))
    if "gsc_latest" in sig and (age is None or age > 7) and (collected_age is None or collected_age >= 2):
        if "guided_gsc" not in active:
            out.append({
                "mission_key": f"gsc-refresh:{week_key()}",
                "mission_type": "guided_gsc", "priority": "haute", "theme": "données SEO",
                "title": "Actualiser les statistiques Search Console",
                "reason": "Aucune donnée journalière réelle disponible ou dernière date disponible trop ancienne.",
                "estimated_minutes": 5, "links": {},
                "instructions": ["Ouvrez les résultats, cliquez Actualiser Google Search Console et vérifiez le retour réel."],
                "verify": {"steps": [step("gsc_refresh", "Collecte Search Console réussie", "gsc_fresh", days=7)]},
                "completion_mode": "auto",
            })
    elif age is not None and 0 <= age <= 7:
        window_age = _age_days(sig.get("query_window_end"))
        fresh_queries = window_age is not None and 0 <= window_age <= 7
        previous = sig.get("previous_clicks")
        recent = sig.get("recent_clicks")
        if previous is not None and previous >= 20 and recent is not None and recent <= 0.7 * previous and _analysis_due(state, "analyse_concurrentielle"):
            out.append(tmpl_guided_analysis("analyse_concurrentielle", "Comprendre la baisse de visibilité",
                f"Clics GSC : {previous:g} puis {recent:g} sur deux fenêtres complètes de 14 jours. Examiner les concurrents et les autres causes possibles.", "haute"))
        elif fresh_queries and sig.get("query_rows", 0) > 0 and sig.get("query_impressions", 0) < 500 and _analysis_due(state, "decouverte_mots_cles", 28):
            out.append(tmpl_guided_analysis("decouverte_mots_cles", "Explorer de nouveaux mots-clés",
                f"Seulement {sig['query_impressions']:g} impressions observées dans les lignes requête/page de la dernière collecte. Explorer la demande sans présumer de volumes non mesurés."))
        elif fresh_queries and sig.get("near_top", 0) >= 1 and not state.get("hot_opportunities") and _analysis_due(state, "opportunites"):
            out.append(tmpl_guided_analysis("opportunites", "Rechercher les opportunités SEO prioritaires",
                f"{sig['near_top']} couple(s) requête/page entre les positions 4 et 20 avec au moins 20 impressions. Recalculer les opportunités avant de proposer des modifications."))
        # Ne pas réanalyser une publication avant d'avoir au moins 28 jours de recul.
        elif state.get("published") and _analysis_due(state, "analyse_impact", 28):
            latest = date.fromisoformat(sig["gsc_latest"])
            mature = []
            for pub in state["published"]:
                try:
                    if (latest - date.fromisoformat(str(pub["validated_at"])[:10])).days >= 28:
                        mature.append(pub)
                except (ValueError, TypeError):
                    continue
            if mature:
                out.append(tmpl_guided_analysis("analyse_impact", "Évaluer les modifications SEO publiées",
                    f"{len(mature)} publication(s) avec au moins 28 jours depuis la date de validation. Vérifier la couverture des périodes avant/après avant toute conclusion."))
    ads = sig.get("ads_spend_without_conversion", [])
    sync_age = _age_days(state.get("latest_ads_sync"))
    if ads and sync_age is not None and 0 <= sync_age <= 7 and "guided_ads_analysis" not in active:
        out.append({
            "mission_key": f"ads-analysis:{week_key()}",
            "mission_type": "guided_ads_analysis", "priority": "haute", "theme": "analyse publicitaire",
            "title": "Contrôler les campagnes sans conversion rapportée",
            "reason": f"{len(ads)} campagne(s) avec au moins 20 clics, dépenses positives et aucune conversion Google rapportée entre J-30 et J-7 : " + ", ".join((str(a.get("name") or a["campaign_id"]) + f" ({a['clicks']:g} clics)") for a in ads) + ". Vérifier attribution et délais, pas conclure à une perte.",
            "estimated_minutes": 10, "links": {},
            "instructions": ["Ouvrez Publicité, sélectionnez une campagne concernée et cliquez Analyser cette campagne. Vérifiez les conversions et le suivi, puis enregistrez les recommandations pertinentes."],
            "verify": {"steps": [step("ads_analysis_review", "Analyse et recommandations relues", "manual", manual=True)]},
            "completion_mode": "manuel",
        })
    return out


def generate_candidates(state: dict) -> list[dict]:
    cands = []
    # 1. implementations en vol — toujours prioritaires, jamais recreees si terminees
    suivi_active_keys = state.get("active_mission_keys", {}).get("suivi_implementation", set())
    for impl in state["impls"]:
        if impl["status"] in ACTIVE_IMPL_STATES:
            cands.append(tmpl_suivi_implementation(impl))
        elif impl["status"] in FINAL_IMPL_STATES and f"suivi-impl:{impl['id']}" in suivi_active_keys:
            # implementation finalisee mais mission de suivi encore active (ex. etape
            # deploy_wait non validee) : regenerer le candidat permet a la mise a niveau
            # de spec d'atteindre ces missions — sinon leur spec reste figee a jamais
            cands.append(tmpl_suivi_implementation(impl))
    # 2. corrections techniques groupables (haute+moyenne, en attente ou approuvee sans implementation)
    impl_rec_ids = set()
    for impl in state["impls"]:
        for x in (impl.get("rec_ids") or "").split(","):
            if x.strip().isdigit():
                impl_rec_ids.add(int(x))
    tech = [r for r in state["recs"] if r["action_type"] == "technical_fix"
            and r["id"] not in impl_rec_ids
            and (r.get("lifecycle") or "en_attente") in ("en_attente", "approuvee", "correction_demandee")]
    # jamais deux groupes techniques en parallele — les nouvelles recs attendent le prochain groupe
    if tech and "corrections_techniques" not in state.get("active_mission_types", set()):
        cands.append(tmpl_corrections_techniques(tech))
    # 3. optimisation de pages (metadata/edit_page, une a la fois — la plus prioritaire)
    pages = [r for r in state["recs"] if r["action_type"] in ("metadata", "edit_page")
             and r["id"] not in impl_rec_ids
             and (r.get("lifecycle") or "en_attente") in ("en_attente", "approuvee", "correction_demandee")]
    prio_rank = {"haute": 0, "moyenne": 1, "basse": 2}
    pages.sort(key=lambda r: (prio_rank.get(r["priority"], 3), r["id"]))
    if pages and "optimisation_page" not in state.get("active_mission_types", set()):
        cands.append(tmpl_optimisation_page(pages[0]))
    # 4. article suivant dans le pipeline
    articles = [r for r in state["recs"] if r["action_type"] == "new_article"
                and r["id"] not in impl_rec_ids
                and (r.get("lifecycle") or "en_attente") not in DONE_REC_STATES]
    articles.sort(key=lambda r: (prio_rank.get(r["priority"], 3), r["id"]))
    if articles:
        a = articles[0]
        article_key = f"article:{a['id']}"
        active_article_keys = state.get("active_mission_keys", {}).get("article", set())
        if "article" not in state.get("active_mission_types", set()) or article_key in active_article_keys:
            cands.append(tmpl_article(a, state["versions"].get(a["id"], 0)))
    # 5. opportunités publicitaires — préparation contrôlée, jamais création automatique
    ads_recs = [r for r in state["recs"] if r["action_type"] in ("ads_campaign", "ads_optimization")
                and (r.get("lifecycle") or "en_attente") in ("en_attente", "approuvee", "correction_demandee")]
    ads_recs.sort(key=lambda r: (prio_rank.get(r["priority"], 3), r["id"]))
    if ads_recs and "ads_opportunite" not in state.get("active_mission_types", set()):
        cands.append(tmpl_ads_recommendation(ads_recs[0]))
    last_ads = state.get("latest_ads_sync")
    ads_due = True
    if last_ads:
        try:
            ads_dt = datetime.fromisoformat(str(last_ads).replace("Z", "+00:00"))
            ads_due = (datetime.now(timezone.utc) - ads_dt).days >= CYCLE_INTERVAL_DAYS
        except (ValueError, TypeError):
            ads_due = True
    if ads_due and "ads_mesure" not in state.get("active_mission_types", set()):
        cands.append(tmpl_ads_sync())
    # 6. cycle hebdo si aucun cycle recent
    last = state.get("last_engine_cycle")
    due = True
    if last:
        try:
            last_dt = datetime.fromisoformat(last.replace("Z", "+00:00"))
            due = (datetime.now(timezone.utc) - last_dt).days >= CYCLE_INTERVAL_DAYS
        except (ValueError, TypeError):
            due = True
    if due:
        cands.append(tmpl_cycle_hebdo())
    # 6. revue opportunites si scores chauds non traites
    if state["hot_opportunities"] > 0:
        cands.append(tmpl_revue_opportunites(state["hot_opportunities"]))
    # 7. mesures si publications existent
    m = tmpl_mesures(state["published"])
    if m:
        cands.append(m)
    # Le cycle global est prioritaire : ne pas empiler une analyse SEO ciblée en plus
    # lorsqu'il doit être lancé, sauf collecte GSC ou contrôle publicitaire.
    for candidate in targeted_candidates(state):
        if due and candidate["mission_type"] not in ("guided_gsc", "guided_ads_analysis"):
            continue
        cands.append(candidate)
    return cands


def upsert_missions(conn: sqlite3.Connection, project_id: str, candidates: list[dict]) -> None:
    """INSERT OR IGNORE — la cle unique empeche les doublons meme apres redemarrage."""
    now = now_iso()
    today = today_str()
    for c in candidates:
        # mise a niveau : si la mission existe mais n'a pas commence (aucune preuve),
        # sa spec suit la version actuelle du template — les ameliorations profitent a tous
        existing = conn.execute(
            "SELECT id, evidence_json, completed_steps, verify_spec_json, status FROM workplan_missions WHERE project_id=? AND mission_key=?",
            (project_id, c["mission_key"])).fetchone()
        if existing:
            ev = json.loads(existing[1] or "{}")
            try:
                old_spec = json.loads(existing[3] or "{}")
            except (TypeError, json.JSONDecodeError):
                old_spec = {}
            old_ids = {s.get("id") for s in old_spec.get("steps", [])}
            new_ids = {s.get("id") for s in c["verify"]["steps"]}
            empty_not_started = existing[2] == 0 and not [k for k in ev if k != "_cache"]
            missing_new_steps = bool(new_ids - old_ids)
            # evolution d'attributs sur des etapes existantes (ex. manual passe a True) :
            # sans cette mise a niveau, une mission creee avant l'amelioration garde
            # l'ancienne spec figee et peut devenir impossible a terminer. Les preuves
            # et validations manuelles sont indexees par id d'etape — elles survivent
            # au remplacement tant qu'aucune etape n'est supprimee.
            same_steps_changed = (not missing_new_steps and new_ids == old_ids
                                  and json.dumps(old_spec.get("steps", []), sort_keys=True)
                                      != json.dumps(c["verify"]["steps"], sort_keys=True))
            active_mission = existing[4] not in ("terminee", "ignoree", "echouee")
            if active_mission and (empty_not_started or missing_new_steps or same_steps_changed):
                conn.execute("UPDATE workplan_missions SET verify_spec_json=?, total_steps=?, instructions_json=?, estimated_minutes=? WHERE id=?",
                             (json.dumps(c["verify"], ensure_ascii=False), len(c["verify"]["steps"]),
                              json.dumps(c.get("instructions", []), ensure_ascii=False), c["estimated_minutes"], existing[0]))
        conn.execute("""
            INSERT OR IGNORE INTO workplan_missions
            (project_id, mission_key, plan_date, theme, title, mission_type, priority, status,
             estimated_minutes, reason, instructions_json, verify_spec_json, links_json,
             evidence_json, completion_mode, total_steps, created_at, updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (project_id, c["mission_key"], today, c.get("theme"), c["title"], c["mission_type"],
              c["priority"], "a_faire", c["estimated_minutes"], c.get("reason"),
              json.dumps(c.get("instructions", []), ensure_ascii=False),
              json.dumps(c["verify"], ensure_ascii=False),
              json.dumps(c.get("links", {}), ensure_ascii=False),
              json.dumps({}, ensure_ascii=False),
              c.get("completion_mode", "auto"), len(c["verify"]["steps"]), now, now))
    conn.commit()


# ---------------------------------------------------------------------------
# Reconciliation — le coeur de la validation automatique intelligente
# ---------------------------------------------------------------------------

def _cache_get(mission: dict, key: str, ttl_seconds: int) -> dict | None:
    ev = json.loads(mission.get("evidence_json") or "{}")
    cache = ev.get("_cache", {}).get(key)
    if not cache:
        return None
    try:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(cache["at"])).total_seconds()
        if age < ttl_seconds:
            return cache["value"]
    except Exception:
        pass
    return None


def _cache_set(mission: dict, key: str, value: dict) -> None:
    """Cache en memoire sur l'objet mission — persiste via evidence_json a la reconciliation."""
    ev = json.loads(mission.get("evidence_json") or "{}")
    cache = ev.get("_cache", {})
    cache[key] = {"at": datetime.now(timezone.utc).isoformat(), "value": value}
    ev["_cache"] = cache
    mission["evidence_json"] = json.dumps(ev, ensure_ascii=False)


def eval_step(conn: sqlite3.Connection, project_id: str, mission: dict, st: dict) -> tuple[bool, str | None]:
    """Evalue un critere sur l'etat reel. Retourne (fait, preuve). Jamais de speculation."""
    t = st["type"]
    if t == "manual":
        return (mission["id"], st["id"]) in mission.get("_manual_done", set()), None
    # une etape auto attestable manuellement (ex: deploiement verifie visuellement)
    # est validee si l'utilisateur l'a attestee — l'auto-verification reste prioritaire
    # quand elle peut trancher objectivement
    if st.get("manual") and (mission["id"], st["id"]) in mission.get("_manual_done", set()):
        return True, "verification visuelle atteste par l'utilisateur"

    if t == "recs_lifecycle":
        ids = st.get("rec_ids", [])
        if not ids:
            return False, None
        rows = _rows(conn, f"SELECT id, lifecycle FROM recommendations WHERE id IN ({','.join('?' * len(ids))})", ids)
        ok = all((r.get("lifecycle") or "en_attente") in st["states"] for r in rows) and len(rows) == len(ids)
        return ok, f"statuts: {', '.join('#' + str(r['id']) + '=' + (r.get('lifecycle') or '?') for r in rows)}" if ok else None

    if t == "impl_exists":
        ids = st.get("rec_ids", [])
        if not ids:
            return False, None
        row = conn.execute(
            f"""SELECT DISTINCT implementation_id FROM implementation_recs
                WHERE recommendation_id IN ({','.join('?' * len(ids))}) LIMIT 1""", ids).fetchone()
        return (row is not None), f"implémentation #{row[0]}" if row else None

    if t in ("impl_status", "impl_status_for_recs"):
        links = json.loads(mission["links_json"] or "{}")
        impl_id = links.get("implementation_id")
        if t == "impl_status_for_recs":
            ids = st.get("rec_ids", [])
            row = conn.execute(
                f"""SELECT i.id, i.status FROM implementations i
                    JOIN implementation_recs ir ON ir.implementation_id = i.id
                    WHERE ir.recommendation_id IN ({','.join('?' * len(ids))})
                    ORDER BY i.id DESC LIMIT 1""", ids).fetchone() if ids else None
        else:
            row = conn.execute("SELECT id, status FROM implementations WHERE id=?", (impl_id,)).fetchone() if impl_id else None
        if not row:
            return False, None
        ok = row[1] in st["states"]
        return ok, f"implémentation #{row[0]} : {row[1]}" if ok else None

    if t == "pr_created":
        links = json.loads(mission["links_json"] or "{}")
        impl_id = links.get("implementation_id")
        if not impl_id:
            return False, None
        r = conn.execute("SELECT pr_number, pr_url FROM implementations WHERE id=?", (impl_id,)).fetchone()
        ok = bool(r and r[0])
        return ok, f"PR #{r[0]} — {r[1]}" if ok else None

    if t == "pr_merged":
        # Old cached evidence may have been collected on the wrong repository.
        links = json.loads(mission["links_json"] or "{}")
        impl_id = links.get("implementation_id")
        row = conn.execute("SELECT * FROM implementations WHERE id=? AND project_id=?", (impl_id, project_id)).fetchone()
        if not row:
            return False, None
        impl = dict(row)
        try:
            from engine import github_sync as gh
            from engine.project_target import implementation_target
            repo, base = implementation_target(impl)
            key = f"pr_merged:{repo}:{base}:{impl.get('commit_hash')}"
            cached = _cache_get(mission, key, ttl_seconds=300)
            if cached is not None:
                return cached["merged"], cached.get("proof")
            number = impl.get("pr_number")
            if not number:
                found = gh.find_open_pr(repo, impl["branch"], base=base, expected_sha=impl.get("commit_hash"))
                number = found["number"] if found else None
            st = gh.pr_status(repo, number) if number else {}
            merged = gh.pr_matches(st, repo, impl["branch"], base, impl.get("commit_hash")) and bool(st.get("merged"))
            proof = f"{repo} PR #{number} fusionnee dans {base}" if merged else None
            _cache_set(mission, key, {"merged": merged, "proof": proof})
            return merged, proof
        except (ValueError, KeyError):
            return False, None

    if t == "deploy_verified":
        links = json.loads(mission["links_json"] or "{}")
        rec_ids = links.get("rec_ids") or []
        if not rec_ids:
            return False, None
        try:
            from engine.production_check import verify_recommendation, project_site
            site = project_site(project_id)
            key = "deploy_verified:" + site
            cached = _cache_get(mission, key, ttl_seconds=60)
            if cached is not None:
                return cached["verified"], cached.get("proof")
            rows = _rows(conn, f"SELECT * FROM recommendations WHERE id IN ({','.join('?' * len(rec_ids))}) AND project_id=?", (*rec_ids, project_id))
            results = [verify_recommendation(dict(r), project_id=project_id) for r in rows]
            verified = len(results) == len(set(rec_ids)) and bool(results) and all(x.get("verified") is True for x in results)
            proof = site + " — " + "; ".join(x["explanation"] for x in results) if verified else None
            _cache_set(mission, key, {"verified": verified, "proof": proof})
            return verified, proof
        except (ValueError, KeyError):
            return False, None

    if t == "run_done":
        links = json.loads(mission["links_json"] or "{}")
        rid = links.get("run_id")
        if not rid:
            # chercher un run lie aux recs de la mission via implementations
            ids = links.get("rec_ids") or []
            if ids:
                row = conn.execute(
                    f"""SELECT i.run_id FROM implementations i
                        JOIN implementation_recs ir ON ir.implementation_id = i.id
                        WHERE ir.recommendation_id IN ({','.join('?' * len(ids))}) AND i.run_id IS NOT NULL
                        ORDER BY i.id DESC LIMIT 1""", ids).fetchone()
                rid = row[0] if row else None
        if not rid:
            return False, None
        r = conn.execute("SELECT status FROM devin_runs WHERE run_id=?", (rid,)).fetchone()
        ok = r is not None and r[0] in ("completed", "done")
        return ok, f"mission Devin {rid[:8]} : {r[0]}" if r and ok else None

    if t == "run_for_article":
        # La preuve utile n'est pas seulement qu'un run a eu lieu : c'est qu'une
        # redaction exploitable existe reellement (version importee ou fichier attendu).
        vers = conn.execute("SELECT COUNT(*) FROM article_versions WHERE recommendation_id=?",
                            (st["rec_id"],)).fetchone()[0]
        if vers > 0:
            return True, f"{vers} version(s) importee(s) — la redaction a forcement eu lieu"
        artifact = Path(__file__).resolve().parent.parent / "content" / project_id / f"article-{st['rec_id']}.md"
        if artifact.exists():
            try:
                size = artifact.stat().st_size
            except OSError:
                size = 0
            if size >= 100:
                return True, f"fichier content/{project_id}/article-{st['rec_id']}.md present ({size} octets)"
        return False, None

    if t == "editorial_architecture":
        if not _has_table(conn, "editorial_architectures"):
            return False, None
        row = conn.execute(
            "SELECT status, route_base FROM editorial_architectures WHERE project_id=?",
            (project_id,)).fetchone()
        ok = bool(row and row[0] == "approuvee")
        return ok, f"architecture validée : {row[1] or '/blog'}" if ok else None

    if t == "article_versions":
        n = conn.execute("SELECT COUNT(*) FROM article_versions WHERE recommendation_id=?",
                         (st["rec_id"],)).fetchone()[0]
        ok = n >= st.get("minimum", 1)
        return ok, f"{n} version(s) en base" if ok else None

    if t == "engine_cycle_recent":
        days = st.get("days", 7)
        row = conn.execute(
            "SELECT MAX(started_at) FROM missions WHERE project_id=? AND status IN ('completed','partial')",
            (project_id,)).fetchone()
        if not row or not row[0]:
            return False, None
        try:
            last_dt = datetime.fromisoformat(row[0].replace("Z", "+00:00"))
            ok = (datetime.now(timezone.utc) - last_dt).days < days
            return ok, f"dernier cycle : {row[0][:10]}" if ok else None
        except (ValueError, TypeError):
            return False, None

    if t == "gsc_fresh":
        row = conn.execute("""
            SELECT MAX(dimension_keys) FROM gsc_stats
            WHERE project_id=? AND dimensions='date' AND data_nature='real'
        """, (project_id,)).fetchone()
        age = _age_days(row[0]) if row else None
        ok = age is not None and 0 <= age <= st.get("days", 7)
        return ok, f"dernière date GSC réelle : {row[0]}" if ok else None

    if t == "ads_sync_recent":
        if not _has_table(conn, "ads_sync_runs"):
            return False, None
        row = conn.execute(
            "SELECT MAX(ended_at) FROM ads_sync_runs WHERE project_id=? AND status='completed'",
            (project_id,)).fetchone()
        if not row or not row[0]:
            return False, None
        try:
            last_dt = datetime.fromisoformat(str(row[0]).replace("Z", "+00:00"))
            ok = (datetime.now(timezone.utc) - last_dt).days < st.get("days", 7)
            return ok, f"dernière synchronisation publicitaire : {str(row[0])[:10]}" if ok else None
        except (ValueError, TypeError):
            return False, None

    if t == "ads_draft_exists":
        if not _has_table(conn, "ads_campaigns"):
            return False, None
        count = conn.execute("SELECT COUNT(*) FROM ads_campaigns WHERE project_id=?", (project_id,)).fetchone()[0]
        ok = count > 0
        return ok, f"{count} brouillon(s) publicitaire(s) persisté(s)" if ok else None

    return False, None


FINAL_IMPL_STATES = ("production_confirmee",)
BLOCKED_RUN_STATES = ("failed", "cancelled", "error", "interrupted")


def reconcile(conn: sqlite3.Connection, project_id: str) -> None:
    """Recalcule les etats depuis les evenements reels — appele a chaque lecture."""
    missions = _rows(conn, """
        SELECT * FROM workplan_missions
        WHERE project_id=? AND status NOT IN ('terminee','ignoree','echouee')
    """, (project_id,))
    manual_done = {(r[0], r[1]) for r in conn.execute(
        "SELECT mission_id, step_id FROM workplan_manual_steps").fetchall()} if _has_table(conn, "workplan_manual_steps") else set()
    now = now_iso()
    for m in missions:
        m["_manual_done"] = manual_done
        spec = json.loads(mission_spec(m))
        evidence = json.loads(m["evidence_json"] or "{}")
        steps = spec.get("steps", [])
        done_count = 0
        changed = False
        for st in steps:
            key = st["id"]
            if key in evidence:
                # Preserve terminal history; recheck legacy automatic PR/site evidence in active missions.
                if st["type"] == "editorial_architecture":
                    still_ok, _proof = eval_step(conn, project_id, m, st)
                    if still_ok:
                        done_count += 1
                        continue
                    evidence.pop(key)
                    changed = True
                elif st["type"] in ("pr_merged", "deploy_verified") and evidence[key].get("scope_version") != 2:
                    evidence.pop(key)
                    changed = True
                else:
                    done_count += 1
                    continue
            ok, proof = eval_step(conn, project_id, m, st)
            if ok:
                evidence[key] = {"at": now, "proof": proof or "validation manuelle",
                                 "mode": "manuel" if st.get("manual") else "auto"}
                if st["type"] in ("pr_merged", "deploy_verified"):
                    evidence[key]["scope_version"] = 2
                done_count += 1
                changed = True
        # statut derive
        new_status = m["status"]
        links = json.loads(m["links_json"] or "{}")
        total = len(steps)
        if done_count >= total and total > 0:
            new_status = "terminee"
        elif m["status"] in ("reportee", "ignoree"):
            new_status = m["status"]  # decision humaine conservee jusqu'a reactivation
        else:
            # blocage : implementation bloquee ou run echoue
            blocked = False
            impl_id = links.get("implementation_id")
            if impl_id:
                r = conn.execute("SELECT status FROM implementations WHERE id=?", (impl_id,)).fetchone()
                if r and r[0] in ("bloquee", "correction_echouee"):
                    blocked = True
                if r and r[0] == "correction_en_cours" and _has_table(conn, "implementation_revisions"):
                    revision_run = conn.execute("SELECT d.status FROM implementation_revisions v JOIN devin_runs d ON d.run_id=v.run_id WHERE v.implementation_id=? ORDER BY v.id DESC LIMIT 1", (impl_id,)).fetchone()
                    if revision_run and revision_run[0] in BLOCKED_RUN_STATES:
                        blocked = True
            rid = links.get("run_id")
            if rid:
                r = conn.execute("SELECT status FROM devin_runs WHERE run_id=?", (rid,)).fetchone()
                if r and r[0] in BLOCKED_RUN_STATES:
                    blocked = True
            if blocked:
                new_status = "bloquee"
            elif rid and r and r[0] in ("starting", "running", "queued", "awaiting_permission"):
                new_status = "attente_validation" if r[0] == "awaiting_permission" else "en_cours"
            elif done_count > 0:
                new_status = "en_cours"
                # attente humaine si la prochaine etape non faite est manuelle
                next_steps = [s for s in steps if s["id"] not in evidence]
                if next_steps and next_steps[0].get("manual"):
                    new_status = "attente_validation"
                # attente donnees si la prochaine etape depend d'une publication/mesure
                elif next_steps and next_steps[0]["type"] in ("impl_status", "impl_status_for_recs") and "production_confirmee" in next_steps[0].get("states", []):
                    if any(k in evidence for k in ("push", "commit")):
                        new_status = "attente_donnees"
            else:
                new_status = "a_faire"
        # le cache API (_cache) ajoute en memoire par eval_step doit survivre a l'ecriture
        live_ev = json.loads(m.get("evidence_json") or "{}")
        if "_cache" in live_ev:
            evidence["_cache"] = live_ev["_cache"]
        if changed or new_status != m["status"] or done_count != m["completed_steps"] or "_cache" in live_ev:
            conn.execute("""
                UPDATE workplan_missions SET evidence_json=?, completed_steps=?, status=?,
                       updated_at=?, status_updated_at=? WHERE id=?
            """, (json.dumps(evidence, ensure_ascii=False), done_count, new_status, now,
                  now if new_status != m["status"] else m.get("status_updated_at"), m["id"]))
    conn.commit()


def mission_spec(m: dict) -> str:
    return m.get("verify_spec_json") or "{}"




# ---------------------------------------------------------------------------
# Actions contextuelles — chaque etape sait OU elle se realise et COMMENT
# ---------------------------------------------------------------------------

def step_action(mission_type: str, step_id: str, links: dict) -> dict | None:
    """Cible de navigation + instruction simple en langage courant."""
    rec_ids = links.get("rec_ids") or []
    impl_id = links.get("implementation_id")
    run_id = links.get("run_id")

    def focus(t, ids):
        return {"type": t, "ids": ids if isinstance(ids, list) else [ids]}

    table = {
        "approve": ("validations", focus("recommendation", rec_ids),
                    "Donnez votre feu vert sur la ou les recommandations concernees — rien n'est modifie sans votre accord",
                    "Approuver"),
        "implement": ("validations", focus("recommendation", rec_ids),
                      "Lancez la mise en oeuvre — Devin travaille dans une copie isolee, vos fichiers ne sont jamais touches",
                      "Mettre en oeuvre"),
        "devin_done": ("pilotage", focus("devin_run", [run_id] if run_id else []),
                       "Devin travaille en arriere-plan — repondez aux permissions si demande, sinon vous pouvez faire autre chose",
                       "suivre la mission"),
        "diff": ("validations", focus("implementation", [impl_id] if impl_id else rec_ids),
                 "Verifiez ce que Devin a modifie, ligne par ligne — si quelque chose vous semble faux, demandez une correction",
                 "voir les modifications"),
        "commit": ("validations", focus("implementation", [impl_id] if impl_id else rec_ids),
                   "Enregistrez les modifications dans la branche de travail — cela ne publie encore rien",
                   "Autoriser le commit"),
        "push": ("validations", focus("implementation", [impl_id] if impl_id else rec_ids),
                 "Envoyez les modifications sur GitHub — elles ne sont toujours pas en ligne sur votre site",
                 "Envoyer sur GitHub"),
        "production": ("validations", focus("implementation", [impl_id] if impl_id else rec_ids),
                       "La correction est visible en ligne — confirmez la publication pour demarrer le suivi SEO (mesures J+7/14/28)",
                       "Confirmer la publication"),
        "pr_created": ("validations", focus("implementation", [impl_id] if impl_id else rec_ids),
                       "Creez la Pull Request depuis le studio — elle propose vos modifications pour la branche principale, sans rien fusionner",
                       "Creer la pull request"),
        "pr_checks": ("validations", focus("implementation", [impl_id] if impl_id else rec_ids),
                      "Verifiez l'absence de conflits et les controles GitHub avant de decider",
                      "Verifier le statut PR"),
        "pr_merged": ("validations", focus("implementation", [impl_id] if impl_id else rec_ids),
                      "Autorisez la fusion dans la branche principale — irreversible, c'est votre seule decision manuelle critique",
                      "Autoriser la fusion dans la branche principale"),
        "deploy_wait": ("validations", focus("implementation", [impl_id] if impl_id else rec_ids),
                        "La fusion n'est PAS le deploiement — le site se reconstruit (quelques minutes). Verifiez que la correction est visible en ligne",
                        "Verifier en production"),
        "redaction": ("articles", focus("recommendation", rec_ids),
                      "Ouvrez la fiche article puis lancez la redaction — si Devin travaille deja, attendez simplement la fin de la mission",
                      "ouvrir l'article"),
        "import": ("articles", focus("recommendation", rec_ids),
                   "Dans la fiche article, cliquez « importer la rédaction Devin » — cela charge le brouillon dans l'éditeur, sans rien publier",
                   "importer la redaction"),
        "relecture": ("articles", focus("recommendation", rec_ids),
                      "Relisez l'article en entier et corrigez ce qui ne vous convient pas — c'est vous le patron du contenu",
                      "ouvrir l'editeur"),
        "validation": ("articles", focus("recommendation", rec_ids),
                       "Apres relecture, validez le contenu final dans la fiche article — il sera alors pret a etre integre au site",
                       "valider le contenu"),
        "architecture": ("articles", focus("recommendation", rec_ids),
                         "Avant la première intégration, lancez l'inspection du site puis validez l'architecture éditoriale proposée — elle sera réutilisée pour les articles suivants",
                         "préparer l'architecture"),
        "integration": ("articles", focus("recommendation", rec_ids),
                        "Cliquez « intégrer au site » dans la fiche article — une mission de finalisation vous guidera ensuite pour commit, push et PR",
                        "integrer au site"),
        "gsc_refresh": ("overview", None, "Actualisez les statistiques Search Console depuis les résultats", "Actualiser Search Console"),
        "ads_analysis_review": ("ads", None, "Analysez les campagnes concernées et relisez les recommandations", "Analyser les campagnes"),
        "guided_run": ("pilotage", {"type": "devin_guided", "ids": [], "mission_type": links.get("devin_mission_type")},
                       "Lancez l'analyse Devin proposée, sans choisir vous-même le type de mission", "Préparer l'analyse Devin"),
        "guided_review": ("pilotage", focus("devin_run", [run_id] if run_id else []),
                          "Relisez le résultat réel de Devin et ses preuves", "Voir le rapport Devin"),
        "cycle_done": ("pilotage", {"type": "devin_guided", "ids": [], "mission_type": "cycle_complet"},
                       "Lancez le cycle SEO complet — la photographie hebdomadaire de votre site",
                       "lancer le cycle"),
        "review": ("opportunities", focus("opportunity", []),
                   "Examinez les opportunites et decidez pour chacune : transformer en action ou ignorer",
                   "ouvrir les opportunites"),
        "check": ("overview", focus("measurement", []),
                  "Consultez les mesures avant/apres — ne concluez rien avant 28 jours",
                  "voir les mesures"),
    }
    entry = table.get(step_id)
    if not entry:
        return None
    screen, foc, instruction, cta = entry
    if foc and not foc["ids"] and foc["type"] in ("recommendation", "implementation", "devin_run"):
        foc = None
    return {"screen": screen, "focus": foc, "instruction": instruction, "cta": cta}


def get_budget(conn: sqlite3.Connection, project_id: str) -> int:
    r = conn.execute("SELECT budget_minutes FROM workplan_state WHERE project_id=?", (project_id,)).fetchone()
    return r[0] if r and r[0] else 30


# ---------------------------------------------------------------------------
# Plan du jour / semaine — lecture publique
# ---------------------------------------------------------------------------

STATUS_ORDER = {"en_cours": 0, "attente_validation": 1, "a_faire": 2, "attente_donnees": 3,
                "bloquee": 4, "echouee": 5, "reportee": 6, "ignoree": 7, "terminee": 8}
PRIO_ORDER = {"haute": 0, "moyenne": 1, "basse": 2}


def get_daily_plan(conn: sqlite3.Connection, project_id: str) -> dict:
    """Genere (si besoin) puis retourne le plan du jour reconcilie."""
    state = project_state(conn, project_id)
    candidates = generate_candidates(state)
    upsert_missions(conn, project_id, candidates)
    reconcile(conn, project_id)

    all_missions = _rows(conn, """
        SELECT * FROM workplan_missions WHERE project_id=?
        ORDER BY plan_date DESC, id DESC
    """, (project_id,))

    # missions actives (non terminees/ignorees) — limite douce de 3 nouvelles par jour,
    # les missions en cours continuent sans compter dans la limite
    active = [m for m in all_missions if m["status"] not in ("terminee", "ignoree", "echouee")]
    active.sort(key=lambda m: (STATUS_ORDER.get(m["status"], 5), PRIO_ORDER.get(m["priority"], 3), m["id"]))

    today = today_str()
    done_today = [m for m in all_missions if m["status"] == "terminee" and (m.get("status_updated_at") or "")[:10] == today]

    # visible = en cours/urgent toujours + a_faire jusqu'au budget quotidien personnel
    budget = get_budget(conn, project_id)
    in_progress = [m for m in active if m["status"] in ("en_cours", "attente_validation", "attente_donnees", "bloquee")]
    urgent_minutes = sum(m["estimated_minutes"] for m in in_progress)
    remaining = max(budget - urgent_minutes, 0)
    todo = []
    for m in [m for m in active if m["status"] in ("a_faire", "reportee")]:
        if len(todo) < MAX_MISSIONS_PER_DAY and m["estimated_minutes"] <= remaining:
            todo.append(m)
            remaining -= m["estimated_minutes"]
        elif len(todo) < 1 and not todo:
            # au moins une mission proposee meme si elle depasse — sinon journee vide artificielle
            todo.append(m)
            remaining = 0
    visible = in_progress + todo
    deferred = [m for m in active if m not in visible]

    for m in visible + deferred + done_today:
        _enrich(conn, m)

    total = len(visible)
    done = len([m for m in visible if m["status"] == "terminee"]) + len(done_today)
    progress = int(100 * sum(m["completed_steps"] / max(m["total_steps"], 1) for m in visible) / max(total, 1)) if visible else 0

    theme = visible[0]["theme"] if visible else None
    waiting_validation = len([m for m in active if m["status"] == "attente_validation"])
    remaining_min = sum(m["estimated_minutes"] for m in visible if m["status"] not in ("terminee",))

    return {
        "date": today,
        "weekday": ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"][date.today().weekday()],
        "theme": theme or "aucune action nécessaire",
        "missions": visible,
        "deferred_count": len(deferred),
        "deferred": deferred,
        "done_today": done_today,
        "stats": {
            "total": total, "in_progress": len(in_progress),
            "waiting_validation": waiting_validation,
            "done_today": len(done_today),
            "remaining_minutes": remaining_min,
            "progress_pct": progress,
        },
        "empty": not visible,
        "budget_minutes": budget,
        "data_nature": "real",
    }


def _enrich(conn, m: dict) -> None:
    spec = json.loads(m.get("verify_spec_json") or "{}")
    evidence = json.loads(m.get("evidence_json") or "{}")
    steps = []
    for st in spec.get("steps", []):
        ev = evidence.get(st["id"])
        links = json.loads(m.get("links_json") or "{}")
        act = step_action(m.get("mission_type", ""), st["id"], links)
        if act and st["id"] == "guided_run":
            if links.get("run_id") and m.get("status") != "bloquee":
                act["focus"] = {"type": "devin_run", "ids": [links["run_id"]]}
                act["cta"] = "Suivre Devin"
            else:
                act["focus"]["workplan_mission_id"] = m["id"]
        steps.append({
            "id": st["id"], "label": st["label"],
            "manual": bool(st.get("manual")),
            "done": bool(ev),
            "proof": ev.get("proof") if ev else None,
            "at": ev.get("at") if ev else None,
            "mode": ev.get("mode") if ev else None,
            "action": act,
        })
    m["steps"] = steps
    m["links"] = json.loads(m.get("links_json") or "{}")
    m["instructions"] = json.loads(m.get("instructions_json") or "[]")
    m["next_step"] = next((s for s in steps if not s["done"]), None)
    for k in ("verify_spec_json", "instructions_json", "links_json", "evidence_json"):
        m.pop(k, None)


def get_week_plan(conn: sqlite3.Connection, project_id: str) -> dict:
    get_daily_plan(conn, project_id)  # generation + reconciliation a jour
    rows = _rows(conn, "SELECT * FROM workplan_missions WHERE project_id=? ORDER BY id", (project_id,))
    days = {}
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    for i in range(7):
        d = (monday + timedelta(days=i)).isoformat()
        days[d] = {"date": d, "missions": [], "done": 0, "total": 0}
    for m in rows:
        d = m["plan_date"]
        if d in days:
            _enrich(conn, m)
            days[d]["missions"].append(m)
            days[d]["total"] += 1
            if m["status"] == "terminee":
                days[d]["done"] += 1
    return {"week": list(days.values()), "data_nature": "real"}
