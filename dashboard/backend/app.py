"""Backend local du dashboard Marketing Studio — FastAPI.

Exposes UNIQUEMENT des donnees reelles issues de SQLite. Les donnees fixture
sont exclues des vues business par defaut (nature='real'), et la nature des
donnees est exposee dans chaque reponse — aucune statistique fictive ne peut
etre presentee comme reelle (critere de validation phase 5).

Lancement : .venv/Scripts/python.exe -m uvicorn dashboard.backend.app:app --port 8765
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from typing import Literal
from datetime import datetime, timezone, date as dt_date, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, SecretStr

ROOT = Path(__file__).resolve().parent.parent.parent
DB_PATH = Path(os.environ["MARKETING_STUDIO_DB"]) if os.environ.get("MARKETING_STUDIO_DB") else ROOT / "storage" / "marketing-studio.db"

app = FastAPI(
    title="Marketing Studio — Backend local",
    description="Donnees reelles GSC/missions/validations. Aucune donnee fictive.",
    version="1.0.0",
)


@app.on_event("startup")
def recover_interrupted_runs():
    """Au redemarrage : les missions restees 'running'/'awaiting_permission' etaient
    orphelines (leur thread est mort avec le serveur). Statut honnete : interrompue,
    avec evenement explicite — jamais masquees."""
    try:
        conn = db()
        stale = conn.execute(
            "SELECT run_id, events_json FROM devin_runs WHERE status IN ('starting','running','awaiting_permission','queued')").fetchall()
        now = datetime.now(timezone.utc).isoformat()
        for r in stale:
            evs = json.loads(r["events_json"] or "[]")
            evs.append({"t": now, "kind": "interrupted",
                        "text": "serveur redemarre pendant l'execution — mission interrompue. "
                                "La session Devin ne peut pas etre reprise en l'etat ; relancez la mission."})
            conn.execute("UPDATE devin_runs SET status='interrupted', ended_at=?, error=?, events_json=? WHERE run_id=?",
                         (now, "Serveur redemarre : mission interrompue", json.dumps(evs[-200:], ensure_ascii=False), r["run_id"]))
        conn.commit()
        conn.close()
    except Exception:
        pass  # la recuperation ne doit jamais empecher le demarrage
    try:
        from dashboard.backend.influencer_devin import influencer_devin_manager
        influencer_devin_manager.recover_interrupted()
    except Exception:
        pass
    try:
        from dashboard.backend.influencer_sync import scheduler
        scheduler.start()
    except Exception:
        pass  # l'absence du planificateur est exposee honnetement par /sync/status


# CORS restreint au dev local React
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["*"],
)


def db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    from engine.db import ensure_columns
    ensure_columns(conn)
    return conn


def rows(conn: sqlite3.Connection, query: str, params: tuple = ()) -> list[dict]:
    return [dict(r) for r in conn.execute(query, params).fetchall()]


# ---------- Sante ----------

@app.get("/api/health")
def health():
    conn = db()
    out = {
        "status": "ok",
        "db_exists": DB_PATH.exists(),
        "real_rows": conn.execute("SELECT COUNT(*) c FROM gsc_stats WHERE data_nature='real'").fetchone()["c"],
        "fixture_rows_excluded": conn.execute("SELECT COUNT(*) c FROM gsc_stats WHERE data_nature='fixture'").fetchone()["c"],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    conn.close()
    return out


# ---------- Projets ----------

@app.get("/api/projects")
def list_projects():
    conn = db()
    data = rows(conn, "SELECT project_id, name, site_url, market, language, active FROM projects WHERE active=1")
    conn.close()
    return {"projects": data, "data_nature": "real"}


# ---------- Parametres projet ----------

from dashboard.backend import settings as proj_settings  # noqa: E402


class SettingsInput(BaseModel):
    name: str | None = None
    site_url: str | None = None
    gsc_property: str | None = None
    local_path: str | None = None
    github_repo: str | None = None
    main_branch: str | None = None
    deploy_system: str | None = None
    competitors: list[str] | None = None
    objectives: list[str] | None = None
    ads_customer_id: str | None = None
    planner_customer_id: str | None = None


@app.get("/api/projects/{project_id}/settings")
def get_settings(project_id: str):
    cfg = proj_settings.load_config(project_id)
    if not cfg:
        raise HTTPException(404, "configuration introuvable")
    return {"project_id": project_id, "config": cfg, "data_nature": "real"}


@app.put("/api/projects/{project_id}/settings")
def put_settings(project_id: str, inp: SettingsInput):
    cfg = proj_settings.load_config(project_id)
    if not cfg:
        raise HTTPException(404, "configuration introuvable")
    for key in ("name", "site_url", "gsc_property"):
        v = getattr(inp, key)
        if v is not None:
            cfg[key] = v
    src = cfg.setdefault("source", {})
    for key, target in (("local_path", "local_path"), ("github_repo", "github_repo"),
                        ("main_branch", "main_branch"), ("deploy_system", "deploy_system")):
        v = getattr(inp, key)
        if v is not None:
            src[target] = v
    biz = cfg.setdefault("business", {})
    if inp.competitors is not None:
        biz["competitors"] = inp.competitors
    if inp.objectives is not None:
        biz["objectives"] = inp.objectives
    from engine.ads.google_api import normalize_customer_id, resolve_customer_id
    try:
        if inp.ads_customer_id is not None:
            account = normalize_customer_id(inp.ads_customer_id) if inp.ads_customer_id.strip() else ""
            previous = (cfg.get("google_ads") or {}).get("customer_id")
            if previous and normalize_customer_id(previous) != account:
                raise ValueError("changement du compte Ads existant : migration et revalidation requises")
            if account:
                cfg.setdefault("google_ads", {})["customer_id"] = account
                resolve_customer_id(cfg)
        if inp.planner_customer_id is not None:
            planner = normalize_customer_id(inp.planner_customer_id) if inp.planner_customer_id.strip() else ""
            if planner:
                cfg.setdefault("keyword_discovery", {})["customer_id"] = planner
            elif cfg.get("keyword_discovery"):
                cfg["keyword_discovery"].pop("customer_id", None)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(400, str(exc)) from exc
    proj_settings.save_config(project_id, cfg)
    return {"ok": True, "config": cfg}


@app.post("/api/projects/{project_id}/settings/verify")
def verify_settings(project_id: str):
    """Verification reelle de l'acces au projet source — git, chemins, etat."""
    return proj_settings.verify_source_access(project_id)


# ---------- Vue d'ensemble ----------

# ---------- Analyse comparative — coeur de la vue d'ensemble ----------

# Anomalie documentee upstream (gsc_query.py) : impressions/CTR/position affectes
# du 2025-05-13 au 2026-04-27 par une erreur de logging GSC. Clics non affectes.
GSC_ANOMALY = (dt_date(2025, 5, 13), dt_date(2026, 4, 27))


def _parse_date(s: str) -> dt_date:
    return datetime.strptime(s, "%Y-%m-%d").date()


def _daily_series(conn: sqlite3.Connection, project_id: str) -> list[dict]:
    """Serie journaliere reelle, dedupliquee par date (robuste aux collectes
    chevauchantes — une meme date peut exister dans deux fenetres de collecte)."""
    data = rows(conn, """
        SELECT dimension_keys AS date, clicks, impressions, ctr, position
        FROM gsc_stats WHERE project_id=? AND dimensions='date' AND data_nature='real'
        ORDER BY collected_at, id
    """, (project_id,))
    by_date: dict = {}
    for r in data:
        by_date[r["date"]] = r
    return [by_date[d] for d in sorted(by_date)]


def _aggregate(chunk: list[dict]) -> dict:
    """Agregat homogene : position ponderee par impressions — jamais moyenne simple.
    Les jours sans ligne GSC = zero trafic : ils n'entrent pas dans les sommes,
    ce qui est correct (ils contribuent zero clics/impressions)."""
    clicks = sum(r["clicks"] or 0 for r in chunk)
    imps = sum(r["impressions"] or 0 for r in chunk)
    wpos = sum((r["position"] or 0) * (r["impressions"] or 0) for r in chunk)
    return {
        "clicks": clicks,
        "impressions": imps,
        "ctr": round(100 * clicks / imps, 2) if imps else 0,
        "position": round(wpos / imps, 1) if imps else None,
    }


def _window_slice(series: list[dict], start: dt_date, end: dt_date) -> list[dict]:
    return [r for r in series if start <= _parse_date(r["date"]) <= end]


def _delta(cur: float | None, prev: float | None, invert: bool = False) -> dict:
    """Delta en % avec indicateur d'amelioration. invert=True pour la position
    (baisser = mieux). None si comparaison impossible."""
    if cur is None or prev is None or prev == 0:
        return {"current": cur, "previous": prev, "delta_pct": None, "improved": None}
    pct = round(100 * (cur - prev) / abs(prev), 1)
    improved = (pct < 0) if invert else (pct > 0)
    if pct == 0:
        improved = None
    return {"current": cur, "previous": prev, "delta_pct": pct, "improved": improved}


def _anomaly_overlap(start: dt_date, end: dt_date) -> bool:
    return start <= GSC_ANOMALY[1] and end >= GSC_ANOMALY[0]


def _compute_windows(series: list[dict], days: str, studio_start: dt_date | None) -> dict:
    """Fenetres courante/precedente selon le filtre. Retourne dates + statut de suffisance."""
    dates = sorted(_parse_date(r["date"]) for r in series)
    dmax = dates[-1]
    dmin = dates[0]
    if days == "start":
        if studio_start is None:
            return {"error": "aucune mission enregistree — debut d'utilisation indetermine"}
        cs = studio_start
        n = (dmax - cs).days + 1
        if n <= 0:
            return {"error": "aucune donnee posterieure au demarrage du studio pour l'instant",
                    "studio_start": cs.isoformat(), "data_end": dmax.isoformat()}
    else:
        n = int(days)
        cs = dmax - timedelta(days=n - 1)
    ce = dmax
    pe = cs - timedelta(days=1)
    ps = pe - timedelta(days=n - 1)
    return {"current": (cs, ce), "previous": (ps, pe), "n": n, "dmin": dmin, "dmax": dmax}


@app.get("/api/projects/{project_id}/overview")
def overview(project_id: str, days: str = "28"):
    """Vue comparative : periode courante vs periode precedente de meme longueur.
    Filtres : 7 | 28 | 90 | start (depuis la premiere mission du studio).
    Regles d'honnetete :
    - deltas null si la periode precedente n'a aucune donnee — jamais de comparaison inventee
    - l'anomalie de logging GSC (impressions) est signalee quand une fenetre la chevauche
    - corrélation n'est pas causalité : cette comparaison ne prouve rien a elle seule."""
    if days not in ("7", "28", "90", "start"):
        raise HTTPException(400, "days doit etre 7|28|90|start")
    conn = db()
    series = _daily_series(conn, project_id)
    if not series:
        conn.close()
        raise HTTPException(404, "aucune donnee reelle pour ce projet")
    # debut d'utilisation du studio = premiere mission (moteur ou Devin)
    firsts = []
    r = conn.execute("SELECT MIN(started_at) AS m FROM missions WHERE project_id=?",
                     (project_id,)).fetchone()
    if r and r["m"]:
        firsts.append(r["m"][:10])
    try:
        r = conn.execute("SELECT MIN(started_at) AS m FROM devin_runs WHERE project_id=?",
                         (project_id,)).fetchone()
        if r and r["m"]:
            firsts.append(r["m"][:10])
    except sqlite3.OperationalError:
        pass
    studio_start = _parse_date(min(firsts)) if firsts else None
    w = _compute_windows(series, days, studio_start)
    if "error" in w:
        # compter quand meme pour l'etat du studio avant de fermer
        conn.close()
        return {"project_id": project_id, "filter": days, "insufficient": True,
                "message": w["error"], "studio_start": w.get("studio_start"),
                "data_end": w.get("data_end"), "data_nature": "real"}
    (cs, ce), (ps, pe) = w["current"], w["previous"]
    cur = _aggregate(_window_slice(series, cs, ce))
    prev_data = _window_slice(series, ps, pe)
    prev = _aggregate(prev_data)
    # suffisance de la comparaison : la fenetre precedente chevauche-t-elle les donnees ?
    prev_overlap_days = max(0, (min(pe, w["dmax"]) - max(ps, w["dmin"])).days + 1) if pe >= w["dmin"] else 0
    comparable = prev_overlap_days >= max(1, int(0.7 * w["n"]))
    warnings = []
    if _anomaly_overlap(cs, ce) or _anomaly_overlap(ps, pe):
        warnings.append(
            "anomalie de logging GSC (2025-05-13 au 2026-04-27) : impressions, CTR et position "
            "de cette periode sont affectes — les clics restent fiables")
    if not comparable:
        warnings.append("donnees insuffisantes sur la periode precedente — comparaison impossible")
    elif prev_overlap_days < w["n"]:
        warnings.append(f"periode precedente partiellement couverte ({prev_overlap_days}/{w['n']} jours)")

    metrics = {
        "clicks": _delta(cur["clicks"], prev["clicks"] if comparable else None),
        "impressions": _delta(cur["impressions"], prev["impressions"] if comparable else None),
        "ctr": _delta(cur["ctr"], prev["ctr"] if comparable else None),
        "position": _delta(cur["position"], prev["position"] if comparable else None, invert=True),
    }
    # etat du studio : missions / actions / attente de resultats
    eng = conn.execute(
        "SELECT status, COUNT(*) AS n FROM missions WHERE project_id=? GROUP BY status",
        (project_id,)).fetchall()
    try:
        dev = rows(conn,
            "SELECT status, COUNT(*) AS n FROM devin_runs WHERE project_id=? GROUP BY status",
            (project_id,))
    except sqlite3.OperationalError:
        dev = []
    rec_stats = rows(conn,
        "SELECT validation_status AS status, COUNT(*) AS n FROM recommendations "
        "WHERE project_id=? GROUP BY validation_status", (project_id,))
    conn.close()
    return {
        "project_id": project_id, "filter": days,
        "window": {"start": cs.isoformat(), "end": ce.isoformat(), "days": w["n"]},
        "previous_window": {"start": ps.isoformat(), "end": pe.isoformat(), "days": w["n"]},
        "metrics": metrics, "comparable": comparable, "warnings": warnings,
        "studio": {
            "engine_missions": {r["status"]: r["n"] for r in eng},
            "devin_missions": {r["status"]: r["n"] for r in dev},
            "recommendations": {r["status"]: r["n"] for r in rec_stats},
            "studio_start": studio_start.isoformat() if studio_start else None,
        },
        "data_nature": "real",
        "note": "comparaison de periodes — une evolution observee n'est pas une preuve de causalite",
    }


@app.get("/api/projects/{project_id}/movers")
def movers(project_id: str, days: int = 28):
    """Mots-cles en plus forte progression/regression sur la fenetre vs la precedente.
    Seuil anti-bruit : au moins 15 impressions sur une des deux periodes, sinon les
    variations de position sont du bruit statistique — seuil documente, pas masque."""
    if days not in (7, 28, 90):
        raise HTTPException(400, "days doit etre 7|28|90")
    conn = db()
    series = _daily_series(conn, project_id)
    if not series:
        conn.close()
        raise HTTPException(404, "aucune donnee reelle")
    w = _compute_windows(series, str(days), None)
    (cs, ce), (ps, pe) = w["current"], w["previous"]
    data = rows(conn, """
        SELECT dimension_keys, clicks, impressions, position
        FROM gsc_stats WHERE project_id=? AND dimensions='date,query' AND data_nature='real'
    """, (project_id,))
    conn.close()

    def blank():
        return {"clicks": 0, "impressions": 0, "_wpos": 0.0}

    cur_q: dict = {}
    prev_q: dict = {}
    for r in data:
        parts = r["dimension_keys"].split("|", 1)
        if len(parts) != 2:
            continue
        d = _parse_date(parts[0])
        q = parts[1]
        if cs <= d <= ce:
            e = cur_q.setdefault(q, blank())
        elif ps <= d <= pe:
            e = prev_q.setdefault(q, blank())
        else:
            continue
        e["clicks"] += r["clicks"] or 0
        e["impressions"] += r["impressions"] or 0
        e["_wpos"] += (r["position"] or 0) * (r["impressions"] or 0)

    def finalize(q, e_cur, e_prev):
        def pos(e):
            return round(e["_wpos"] / e["impressions"], 1) if e["impressions"] else None
        return {
            "query": q,
            "clicks": e_cur["clicks"], "impressions": e_cur["impressions"],
            "position": pos(e_cur),
            "prev_clicks": e_prev["clicks"], "prev_impressions": e_prev["impressions"],
            "prev_position": pos(e_prev),
            "delta_clicks": e_cur["clicks"] - e_prev["clicks"],
            "delta_impressions": e_cur["impressions"] - e_prev["impressions"],
        }

    MIN_IMPS = 15  # seuil anti-bruit documente
    out = []
    for q in set(cur_q) | set(prev_q):
        ec, ep = cur_q.get(q, blank()), prev_q.get(q, blank())
        if max(ec["impressions"], ep["impressions"]) < MIN_IMPS:
            continue
        out.append(finalize(q, ec, ep))
    progression = sorted(out, key=lambda x: (-x["delta_clicks"], -x["delta_impressions"]))[:5]
    progression = [x for x in progression if x["delta_clicks"] > 0 or x["delta_impressions"] > 0]
    regression = sorted(out, key=lambda x: (x["delta_clicks"], x["delta_impressions"]))[:5]
    regression = [x for x in regression if x["delta_clicks"] < 0 or x["delta_impressions"] < 0]
    return {
        "project_id": project_id, "days": days,
        "window": {"start": cs.isoformat(), "end": ce.isoformat()},
        "previous_window": {"start": ps.isoformat(), "end": pe.isoformat()},
        "progression": progression, "regression": regression,
        "threshold": MIN_IMPS, "data_nature": "real",
        "note": "evolutions observees — pas une preuve d'efficacite des actions du studio",
    }


@app.get("/api/projects/{project_id}/seo-actions")
def seo_actions(project_id: str):
    """Actions SEO mises en production (recommandations au statut 'published') avec
    mesure avant/apres aux horizons J+7/14/28/60/90, calculee en direct sur les
    series reelles. Portee : page si un chemin du site est identifiable dans la
    recommandation, sinon site entier — la portee est exposee honnetement.
    'En attente de resultats' tant que l'horizon n'est pas integralement couvert."""
    conn = db()
    recs = rows(conn, """
        SELECT id, title, detail, action_type, validated_at, validated_by, mission_id, created_at
        FROM recommendations WHERE project_id=? AND validation_status='published'
        ORDER BY validated_at
    """, (project_id,))
    series = _daily_series(conn, project_id)
    page_rows = rows(conn, """
        SELECT dimension_keys, clicks, impressions, position
        FROM gsc_stats WHERE project_id=? AND dimensions='date,page' AND data_nature='real'
    """, (project_id,))
    conn.close()
    if not series:
        raise HTTPException(404, "aucune donnee reelle")
    dates = sorted(_parse_date(r["date"]) for r in series)
    dmax = dates[-1]

    # pages connues pour la detection de portee
    known_paths: dict = {}
    for r in page_rows:
        parts = r["dimension_keys"].split("|", 1)
        if len(parts) == 2:
            url = parts[1]
            path = "/" + url.split("/", 3)[3] if url.count("/") >= 3 else "/"
            known_paths[path.rstrip("/") or "/"] = url

    actions = []
    for rec in recs:
        deploy = _parse_date((rec["validated_at"] or "")[:10])
        # detection de portee : chemin du site cite dans le titre/detail ?
        text = f"{rec['title']} {rec.get('detail') or ''}"
        scope_type, scope_value = "site", None
        for path, url in sorted(known_paths.items(), key=lambda kv: -len(kv[0])):
            if path != "/" and path in text:
                scope_type, scope_value = "page", url
                break
        # serie de mesure selon la portee
        if scope_type == "page":
            mrows = []
            for r in page_rows:
                parts = r["dimension_keys"].split("|", 1)
                if len(parts) == 2 and parts[1] == scope_value:
                    mrows.append({"date": parts[0], "clicks": r["clicks"],
                                  "impressions": r["impressions"], "position": r["position"]})
        else:
            mrows = series
        horizons = {}
        for h in (7, 14, 28, 60, 90):
            after_end = deploy + timedelta(days=h - 1)
            before_start = deploy - timedelta(days=h)
            before = _aggregate(_window_slice(mrows, before_start, deploy - timedelta(days=1)))
            after = _aggregate(_window_slice(mrows, deploy, after_end))
            covered = after_end <= dmax
            days_available = max(0, (min(after_end, dmax) - deploy).days + 1) if dmax >= deploy else 0
            horizons[str(h)] = {
                "status": "complete" if covered else "pending",
                "days_available": min(days_available, h),
                "before": before if covered else None,
                "after": after if covered else None,
                "delta_clicks_pct": (
                    round(100 * (after["clicks"] - before["clicks"]) / before["clicks"], 1)
                    if covered and before["clicks"] else None),
                "delta_impressions_pct": (
                    round(100 * (after["impressions"] - before["impressions"]) / before["impressions"], 1)
                    if covered and before["impressions"] else None),
            }
        actions.append({
            "recommendation_id": rec["id"], "title": rec["title"],
            "action_type": rec["action_type"], "deployed_at": deploy.isoformat(),
            "scope_type": scope_type, "scope_value": scope_value,
            "mission_id": rec.get("mission_id"), "detail": rec.get("detail"),
            "horizons": horizons,
        })
    return {
        "project_id": project_id, "actions": actions, "data_nature": "real",
        "note": "avant/apres sur fenetres homogenes — correlation observee, PAS preuve de causalite "
                "(saisonnalite, concurrence, autres modifications simultanees)",
    }


@app.get("/api/projects/{project_id}/timeseries")
def timeseries(project_id: str):
    conn = db()
    daily = _daily_series(conn, project_id)
    conn.close()
    return {"project_id": project_id, "series": daily, "data_nature": "real",
            "note": "donnees GSC reelles, retard naturel ~3 jours"}


# ---------- Mots-cles ----------

@app.get("/api/projects/{project_id}/keywords")
def keywords(project_id: str, limit: int = 100):
    """Requetes agreees sur la periode 28j la plus recente disponible.
    Position ponderee par impressions — jamais moyenne de moyennes."""
    conn = db()
    periode = conn.execute("""
        SELECT start_date, end_date FROM gsc_stats
        WHERE project_id=? AND dimensions='query,page' AND data_nature='real'
        ORDER BY end_date DESC LIMIT 1
    """, (project_id,)).fetchone()
    if not periode:
        conn.close()
        return {"project_id": project_id, "keywords": [], "data_nature": "missing",
                "note": "aucune donnee reelle collectee"}
    data = rows(conn, """
        SELECT dimension_keys, clicks, impressions, ctr, position
        FROM gsc_stats
        WHERE project_id=? AND dimensions='query,page' AND data_nature='real'
          AND start_date=? AND end_date=?
    """, (project_id, periode["start_date"], periode["end_date"]))
    conn.close()

    byq: dict = {}
    for r in data:
        keys = r["dimension_keys"].split("|")
        q = keys[0]
        page = keys[1] if len(keys) > 1 else ""
        e = byq.setdefault(q, {"query": q, "clicks": 0, "impressions": 0,
                               "_wpos": 0.0, "pages": set()})
        e["clicks"] += r["clicks"] or 0
        e["impressions"] += r["impressions"] or 0
        e["_wpos"] += (r["position"] or 0) * (r["impressions"] or 0)
        if page:
            e["pages"].add(page)
    out = []
    for e in byq.values():
        imps = e["impressions"]
        out.append({
            "query": e["query"], "clicks": e["clicks"], "impressions": imps,
            "ctr": round(100 * e["clicks"] / imps, 2) if imps else 0,
            "position": round(e["_wpos"] / imps, 1) if imps else None,
            "pages": sorted(e["pages"]),
            "cannibalization": len(e["pages"]) > 1,
        })
    out.sort(key=lambda x: -x["impressions"])
    return {"project_id": project_id, "keywords": out[:limit],
            "period": {"start": periode["start_date"], "end": periode["end_date"]},
            "data_nature": "real", "total": len(out)}


# ---------- Missions ----------

@app.get("/api/projects/{project_id}/missions")
def missions(project_id: str):
    conn = db()
    data = rows(conn, """
        SELECT mission_id, started_at, ended_at, status, trigger_source
        FROM missions WHERE project_id=? ORDER BY started_at DESC
    """, (project_id,))
    conn.close()
    return {"project_id": project_id, "missions": data, "data_nature": "real"}


@app.get("/api/missions/{mission_id}")
def mission_detail(mission_id: str):
    import json as jsonlib
    conn = db()
    m = conn.execute("SELECT * FROM missions WHERE mission_id=?", (mission_id,)).fetchone()
    if not m:
        conn.close()
        raise HTTPException(404, "mission inconnue")
    steps = rows(conn, """
        SELECT step, status, data_nature, created_at FROM mission_steps
        WHERE mission_id=? ORDER BY created_at
    """, (mission_id,))
    conn.close()
    return {"mission": dict(m), "steps": steps, "data_nature": "real"}


# ---------- Publicite Google Ads (lecture seule) ----------

def _ads_read_account(config: dict) -> str:
    from engine.ads.google_api import resolve_customer_id
    try:
        return resolve_customer_id(config)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(409, str(exc)) from exc


def _ads_project_config(project_id: str) -> dict:
    from engine.missions import load_project_config
    config = load_project_config(project_id)
    if not config or config.get("project_id") != project_id:
        raise HTTPException(400, "projet inconnu")
    return config


@app.post("/api/projects/{project_id}/ads/test-connection")
def ads_test_connection(project_id: str):
    from engine.ads.google_api import test_connection
    return test_connection(_ads_project_config(project_id))


@app.get("/api/projects/{project_id}/ads/overview")
def ads_overview(project_id: str, days: int = 30, start: str | None = None,
                 end: str | None = None, campaign_id: str | None = None):
    """Vue des performances strictement persistées en SQLite (aucun appel réseau)."""
    from engine.ads.performance import load_performance
    config = _ads_project_config(project_id)
    conn = db()
    try:
        return load_performance(conn, project_id, days=days, start=start, end=end, campaign_id=campaign_id, customer_id=_ads_read_account(config))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


@app.post("/api/projects/{project_id}/ads/sync")
def ads_sync(project_id: str, days: int = 30):
    """Synchronisation Google Ads lecture seule -> historique SQLite sans doublons."""
    from engine.ads.performance import sync_project_performance
    config = _ads_project_config(project_id)
    conn = db()
    try:
        result = sync_project_performance(conn, project_id, config, days=days)
        return result
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


class AdsKeywordRefreshInput(BaseModel):
    seeds: list[str] | None = None
    limit: int = 100


@app.get("/api/projects/{project_id}/ads/keywords")
def ads_keywords(project_id: str, language_id: str | None = None, location_id: str | None = None):
    from engine.ads.research import keyword_research_rows
    config = _ads_project_config(project_id)
    conn = db()
    try:
        return keyword_research_rows(conn, project_id, language_id=language_id, location_id=location_id)
    finally:
        conn.close()


@app.post("/api/projects/{project_id}/ads/keywords/refresh")
def ads_keywords_refresh(project_id: str, inp: AdsKeywordRefreshInput):
    from engine.ads.research import refresh_keyword_research
    config = _ads_project_config(project_id)
    conn = db()
    try:
        result = refresh_keyword_research(conn, config, seeds=inp.seeds, limit=inp.limit)
        if result.get("status") in ("blocked", "error"):
            return result
        return result
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


class AdsKeywordRecommendationInput(BaseModel):
    keywords: list[str]


@app.post("/api/projects/{project_id}/ads/keywords/recommendations")
def ads_keyword_recommendations(project_id: str, inp: AdsKeywordRecommendationInput):
    from engine.ads.research import create_keyword_recommendations
    _ads_project_config(project_id)
    conn = db()
    try:
        return create_keyword_recommendations(conn, project_id, inp.keywords)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


class AdsEstimateInput(BaseModel):
    draft: dict


@app.post("/api/projects/{project_id}/ads/estimate")
def ads_estimate(project_id: str, inp: AdsEstimateInput):
    from engine.ads.estimates import estimate_draft
    _ads_project_config(project_id)
    conn = db()
    try:
        planner_rows = [dict(r) for r in conn.execute(
            "SELECT * FROM ads_keyword_metrics WHERE project_id=? AND data_nature='real'", (project_id,)).fetchall()]
        languages = {str(t.get("language_id")) for t in inp.draft.get("language_targets", [])}
        locations = {str(t.get("location_id")) for t in inp.draft.get("geo_targets", [])}
        planner_rows = [r for r in planner_rows if str(r["language_id"]) in languages
                        and str(r["location_id"]) in locations] if len(languages) == len(locations) == 1 else []
        return estimate_draft(inp.draft, planner_rows)
    finally:
        conn.close()


class AdsDraftSaveInput(BaseModel):
    draft: dict
    expected_version: int = 0


@app.get("/api/projects/{project_id}/ads/drafts")
def ads_drafts(project_id: str):
    from engine.ads.drafts import list_drafts
    config = _ads_project_config(project_id)
    conn = db()
    try:
        return list_drafts(conn, config)
    except Exception as exc:
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


@app.post("/api/projects/{project_id}/ads/drafts")
def ads_create_draft(project_id: str, inp: AdsDraftSaveInput):
    from engine.ads.drafts import save_draft
    config = _ads_project_config(project_id)
    conn = db()
    try:
        return save_draft(conn, config, inp.draft, expected_version=inp.expected_version)
    except Exception as exc:
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


@app.put("/api/projects/{project_id}/ads/drafts/{campaign_id}")
def ads_update_draft(project_id: str, campaign_id: str, inp: AdsDraftSaveInput):
    from engine.ads.drafts import save_draft
    config = _ads_project_config(project_id)
    conn = db()
    try:
        return save_draft(conn, config, inp.draft, campaign_id=campaign_id,
                          expected_version=inp.expected_version)
    except Exception as exc:
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


class AdsReviewInput(BaseModel):
    version: int
    digest: str
    decision: str
    reason: str


@app.post("/api/projects/{project_id}/ads/drafts/{campaign_id}/review")
def ads_review_draft(project_id: str, campaign_id: str, inp: AdsReviewInput):
    from engine.ads.drafts import review_draft
    config = _ads_project_config(project_id)
    conn = db()
    try:
        return review_draft(conn, config, campaign_id, version=inp.version,
                            digest=inp.digest, decision=inp.decision, reason=inp.reason)
    except Exception as exc:
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


class AdsCreateInput(BaseModel):
    validate_only: bool = True
    confirm_creation: bool = False
    version: int | None = None
    digest: str | None = None
    owner_token: SecretStr | None = None


@app.post("/api/projects/{project_id}/ads/drafts/{campaign_id}/create")
def ads_create_remote_campaign(project_id: str, campaign_id: str, inp: AdsCreateInput):
    """Création contrôlée. Sans autorisation d'écriture provisionnée, toujours bloquée.

    Même lorsque l'écriture sera autorisée, confirm_creation=true restera requis
    pour une création réelle; validate_only est le premier mode de vérification.
    """
    from engine.ads.campaign_create import create_search_campaign
    config = _ads_project_config(project_id)
    if not inp.validate_only:
        from dashboard.backend.ads_owner import verify_owner_token
        if not inp.confirm_creation or inp.version is None or not inp.digest:
            raise HTTPException(400, "confirmation explicite de la version du brouillon requise")
        if not verify_owner_token(inp.owner_token.get_secret_value() if inp.owner_token else ""):
            raise HTTPException(403, "Autorisation propriétaire absente ou invalide")
    conn = db()
    try:
        result = create_search_campaign(
            conn, config, campaign_id, validate_only=inp.validate_only,
            expected_version=inp.version, expected_digest=inp.digest)
        if result.get("status") == "blocked":
            return result
        return result
    finally:
        conn.close()


class AdsStatusInput(BaseModel):
    action: Literal["enable", "pause"]
    version: int
    digest: str
    confirm: bool = False
    owner_token: SecretStr | None = None


@app.post("/api/projects/{project_id}/ads/drafts/{campaign_id}/status")
def ads_change_remote_status(project_id: str, campaign_id: str, inp: AdsStatusInput):
    from dashboard.backend.ads_owner import verify_owner_token
    from engine.ads.campaign_status import change_campaign_status
    if not inp.confirm:
        raise HTTPException(400, "Confirmation explicite requise")
    if not verify_owner_token(inp.owner_token.get_secret_value() if inp.owner_token else ""):
        raise HTTPException(403, "Autorisation propriétaire absente ou invalide")
    config = _ads_project_config(project_id)
    conn = db()
    try:
        return change_campaign_status(conn, config, campaign_id, action=inp.action,
                                      version=inp.version, digest=inp.digest)
    finally:
        conn.close()


@app.get("/api/projects/{project_id}/ads/profitability")
def ads_profitability(project_id: str, days: int = 30):
    from engine.ads.profitability import profitability_summary, tracking_checklist
    from engine.ads.performance import _period
    config = _ads_project_config(project_id)
    conn = db()
    try:
        start, end = _period(days, None, None)
        data = profitability_summary(conn, project_id, start=start, end=end, customer_id=_ads_read_account(config))
        data["tracking_checklist"] = tracking_checklist(config)
        data["note"] = "aucune modification du site production n'a été effectuée; les statuts de suivi sont déclaratifs jusqu'à preuve"
        return data
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


class AdsConversionFactInput(BaseModel):
    occurred_at: str
    fact_type: str
    source: str = "manual_unverified"
    external_id: str = ""
    campaign_id: str | None = None
    value_minor: int | None = None
    currency: str = "EUR"
    attribution_note: str = ""


@app.post("/api/projects/{project_id}/ads/conversion-facts")
def ads_add_conversion_fact(project_id: str, inp: AdsConversionFactInput):
    from engine.ads.profitability import add_conversion_fact
    _ads_project_config(project_id)
    conn = db()
    try:
        return add_conversion_fact(conn, project_id, occurred_at=inp.occurred_at,
                                   fact_type=inp.fact_type, source=inp.source,
                                   external_id=inp.external_id, campaign_id=inp.campaign_id,
                                   value_minor=inp.value_minor, currency=inp.currency,
                                   attribution_note=inp.attribution_note)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


@app.get("/api/projects/{project_id}/ads/lessons")
def ads_lessons(project_id: str):
    from engine.ads.performance import latest_sync
    import json
    config = _ads_project_config(project_id)
    conn = db()
    try:
        customer = (latest_sync(conn, project_id, customer_id=_ads_read_account(config)) or {}).get("customer") or {}
        lessons = []
        if customer.get("customer_id"):
            rows = conn.execute(
                """SELECT title, detail, created_at FROM recommendations
                   WHERE project_id=? AND action_type LIKE 'ads_campaign_%'
                   AND COALESCE(lifecycle,'en_attente') NOT IN ('rejetee','fusionnee')
                   ORDER BY id DESC LIMIT 100""", (project_id,)).fetchall()
            seen = set()
            for row in rows:
                try:
                    evidence = json.loads(row[1].split("\\n", 1)[1])
                    scope = evidence["scope"]
                    if str(scope.get("customer_id")) != str(customer["customer_id"]):
                        continue
                    key = (scope["campaign_id"], row[0])
                    if key in seen:
                        continue
                    seen.add(key)
                    lessons.append({"title": row[0], "reason": evidence.get("reason"),
                                    "scope": scope, "created_at": row[2]})
                except (ValueError, KeyError, TypeError, IndexError):
                    continue
                if len(lessons) >= 3:
                    break
        return {"project_id": project_id, "lessons": lessons}
    finally:
        conn.close()


@app.get("/api/projects/{project_id}/ads/analysis")
def ads_analysis(project_id: str, days: int = 30, campaign_id: str | None = None,
                         start: str | None = None, end: str | None = None):
    from engine.ads.insights import analyze_account_performance
    from engine.ads.performance import load_performance, _period
    from engine.ads.profitability import profitability_summary
    config = _ads_project_config(project_id)
    account = _ads_read_account(config)
    conn = db()
    try:
        overview = load_performance(conn, project_id, days=days, start=start, end=end,
                                    campaign_id=campaign_id, customer_id=account)
        start, end = _period(days, start, end)
        # Account-level revenue cannot be attributed to a selected campaign.
        profit = None if campaign_id else profitability_summary(conn, project_id, start=start, end=end, customer_id=account)
        return analyze_account_performance(overview, profit)
    finally:
        conn.close()


@app.post("/api/projects/{project_id}/ads/analysis/recommendations")
def ads_analysis_recommendations(project_id: str, days: int = 30, campaign_id: str | None = None,
                         start: str | None = None, end: str | None = None):
    from engine.ads.insights import analyze_account_performance, persist_analysis_recommendations
    from engine.ads.performance import load_performance, _period
    from engine.ads.profitability import profitability_summary
    config = _ads_project_config(project_id)
    account = _ads_read_account(config)
    conn = db()
    try:
        overview = load_performance(conn, project_id, days=days, start=start, end=end,
                                    campaign_id=campaign_id, customer_id=account)
        start, end = _period(days, start, end)
        # Account-level revenue cannot be attributed to a selected campaign.
        profit = None if campaign_id else profitability_summary(conn, project_id, start=start, end=end, customer_id=account)
        analysis = analyze_account_performance(overview, profit)
        return persist_analysis_recommendations(conn, project_id, analysis)
    finally:
        conn.close()


# ---------- Opportunites ----------

@app.post("/api/projects/{project_id}/keyword-discovery")
def keyword_discovery(project_id: str):
    from engine.keyword_discovery import run_discovery
    try:
        return run_discovery(project_id)
    except ValueError:
        raise HTTPException(400, "projet ou configuration de découverte invalide")


@app.get("/api/projects/{project_id}/opportunities")
def opportunities(project_id: str):
    """Opportunites enrichies : metriques GSC reelles des 28 derniers jours par requete,
    preuves decodees, intention, impact/effort estimes."""
    import json as jsonlib
    conn = db()
    data = rows(conn, """
        SELECT id, query, page_url, type, score, confidence, status, detected_at,
               intent, impact_estimate, effort_estimate, evidence_json
        FROM opportunities WHERE project_id=? AND status != 'rejected' ORDER BY score DESC
    """, (project_id,))
    # metriques reelles 28j par requete depuis la granularite jour x requete
    series = _daily_series(conn, project_id)
    if series:
        ce = _parse_date(series[-1]["date"])
        cs = ce - timedelta(days=27)
    else:
        cs = ce = None
    dq = rows(conn, """
        SELECT dimension_keys, clicks, impressions, ctr, position
        FROM gsc_stats WHERE project_id=? AND dimensions='date,query' AND data_nature='real'
    """, (project_id,))
    conn.close()
    metrics: dict = {}
    if cs:
        for r in dq:
            parts = r["dimension_keys"].split("|", 1)
            if len(parts) != 2 or not (cs <= _parse_date(parts[0]) <= ce):
                continue
            q = parts[1]
            e = metrics.setdefault(q, {"clicks": 0, "impressions": 0, "_wpos": 0.0})
            e["clicks"] += r["clicks"] or 0
            e["impressions"] += r["impressions"] or 0
            e["_wpos"] += (r["position"] or 0) * (r["impressions"] or 0)
    TYPE_LABELS = {
        "quick_win": "victoire rapide", "declining": "en déclin", "ctr_gap": "écart de CTR",
        "cannibalization": "cannibalisation", "content_gap": "contenu manquant", "technical": "technique",
        "keyword_discovery": "nouvelle demande (Keyword Planner)",
    }
    TYPE_ACTIONS = {
        "quick_win": "optimiser la page existante (titre, meta, contenu)",
        "declining": "diagnostiquer la chute et rafraîchir le contenu",
        "ctr_gap": "réécrire titre et meta description pour l'intention exacte",
        "cannibalization": "consolider les pages concurrentes (fusion ou redirection)",
        "content_gap": "créer le contenu manquant ciblant cette requête",
        "technical": "correction technique du site",
        "keyword_discovery": "qualifier avec Devin (intention, concurrence, page existante)",
    }
    out = []
    for o in data:
        ev = {}
        if o.get("evidence_json"):
            try:
                ev = jsonlib.loads(o["evidence_json"])
            except (jsonlib.JSONDecodeError, TypeError):
                pass
        m = metrics.get(o["query"], {}) if o["type"] != "keyword_discovery" else {}
        imps = m.get("impressions", 0)
        out.append({
            **{k: o[k] for k in ("id", "query", "page_url", "type", "score", "confidence", "status", "detected_at")},
            "type_label": TYPE_LABELS.get(o["type"], o["type"]),
            "recommended_action": TYPE_ACTIONS.get(o["type"], "analyse approfondie"),
            "intent": o.get("intent"),
            "impact_estimate": o.get("impact_estimate"),
            "effort_estimate": o.get("effort_estimate"),
            "evidence": ev,
            "metrics_28d": {
                "clicks": m.get("clicks", 0), "impressions": imps,
                "ctr": round(100 * m.get("clicks", 0) / imps, 2) if imps else 0,
                "position": round(m["_wpos"] / imps, 1) if imps else None,
            } if m else None,
        })
    from engine.keyword_discovery import discovery_status, project_config
    try:
        planner = discovery_status(project_config(project_id))
    except ValueError:
        planner = {"available": False, "reason": "projet inconnu"}
    return {"project_id": project_id, "opportunities": out, "data_nature": "real",
            "keyword_discovery": planner,
            "period": {"start": cs.isoformat() if cs else None, "end": ce.isoformat() if ce else None},
            "methodology": "GSC : 45% demande + 30% atteignabilite + 25% ctr_gap ; Keyword Planner : demande estimée, à qualifier séparément"}


@app.post("/api/opportunities/{opp_id}/generate-recommendation")
def opportunity_to_recommendation(opp_id: int):
    """Transforme une opportunite en recommandation concrete — deduplication automatique."""
    from engine.dedup import upsert_recommendation
    conn = db()
    opp = conn.execute("SELECT * FROM opportunities WHERE id=?", (opp_id,)).fetchone()
    if not opp:
        conn.close()
        raise HTTPException(404, "opportunite inconnue")
    TYPE_ACTIONS = {
        "quick_win": ("edit_page", "Optimiser la page pour « {q} »"),
        "declining": ("edit_page", "Diagnostiquer et rafraîchir le contenu sur « {q} »"),
        "ctr_gap": ("metadata", "Aligner titre/meta sur l'intention de « {q} »"),
        "cannibalization": ("edit_page", "Consolider les pages en cannibalisation sur « {q} »"),
        "content_gap": ("new_article", "Créer le contenu ciblant « {q} »"),
        "technical": ("technical_fix", "Correction technique liée à « {q} »"),
    }
    atype, tmpl = TYPE_ACTIONS.get(opp["type"], ("edit_page", "Traiter l'opportunité « {q} »"))
    title = tmpl.format(q=opp["query"] or opp["page_url"] or "opportunité")
    detail = (f"Opportunité #{opp_id} ({opp['type']}, score {opp['score']}). "
              f"Page : {opp['page_url'] or 'non determinee'}. "
              f"Detectee le {(opp['detected_at'] or '')[:10]}.")
    if opp["type"] == "keyword_discovery":
        evidence = json.loads(opp["evidence_json"] or "{}")
        q = evidence.get("qualification") or {}
        if opp["status"] != "proposed" or q.get("action") not in ("new_article", "edit_page"):
            conn.close()
            raise HTTPException(409, "candidat à qualifier avec Devin avant recommandation")
        atype = q["action"]
        title = ("Créer le contenu ciblant" if atype == "new_article" else "Optimiser la page pour") + f" « {opp['query']} »"
        detail = (f"Source Google Keyword Planner — estimation {evidence.get('avg_monthly_searches')} recherches/mois, "
                  f"marché {evidence.get('location_id')}, langue {evidence.get('language_id')}. "
                  f"Pas de position ni de difficulté SEO mesurée. Intention : {q.get('intent')}. "
                  f"Page : {q.get('page_url') or 'nouveau contenu'}. "
                  f"Analyse proposée : {q.get('note')}. Sources : {', '.join(q.get('sources') or [])}.")
    result = upsert_recommendation(
        conn, opp["project_id"], title, atype, detail=detail,
        priority="haute" if (opp["score"] or 0) >= 70 else "moyenne",
        opportunity_id=opp_id, evidence=f"generee depuis opportunite #{opp_id}")
    conn.execute("UPDATE opportunities SET status='accepted' WHERE id=?", (opp_id,))
    conn.commit()
    conn.close()
    return {"ok": True, "recommendation": result,
            "dedupliquee": not result["created"],
            "note": "recommendation creee ou actualisee — doublons fusionnes automatiquement"}


@app.post("/api/opportunities/{opp_id}/ignore")
def ignore_opportunity(opp_id: int):
    conn = db()
    cur = conn.execute("UPDATE opportunities SET status='rejected' WHERE id=?", (opp_id,))
    conn.commit()
    conn.close()
    if cur.rowcount == 0:
        raise HTTPException(404, "opportunite inconnue")
    return {"ok": True, "note": "opportunite ignoree — re-apparaitra si re-detectee avec de nouvelles preuves"}


# ---------- Recommandations / validations ----------

@app.get("/api/projects/{project_id}/recommendations")
def recommendations(project_id: str, status: str | None = None):
    """Recommandations avec cycle de vie complet, libelles francais, evenements,
    liens opportunites/missions/implementations."""
    from engine.db import LIFECYCLE_LABELS
    conn = db()
    q = """SELECT id, action_type, title, detail, priority, validation_status, created_at,
                  validated_at, lifecycle, lifecycle_updated_at, opportunity_id, mission_id, scheduled_date
           FROM recommendations WHERE project_id=?"""
    params: list = [project_id]
    if status:
        q += " AND validation_status=?"
        params.append(status)
    q += " ORDER BY CASE priority WHEN 'haute' THEN 0 WHEN 'moyenne' THEN 1 ELSE 2 END, id"
    data = rows(conn, q, tuple(params))
    events = rows(conn, """
        SELECT recommendation_id, occurred_at, event_type, status_to, evidence, actor
        FROM recommendation_events ORDER BY occurred_at
    """)
    impl_links = rows(conn, """
        SELECT ir.recommendation_id, ir.implementation_id, i.status AS impl_status, i.branch
        FROM implementation_recs ir JOIN implementations i ON i.id = ir.implementation_id
    """)
    conn.close()
    ev_by_rec: dict = {}
    for e in events:
        ev_by_rec.setdefault(e["recommendation_id"], []).append(e)
    impl_by_rec: dict = {}
    for l in impl_links:
        impl_by_rec.setdefault(l["recommendation_id"], []).append(l)
    for r in data:
        lc = r.get("lifecycle") or "en_attente"
        r["lifecycle_label"] = LIFECYCLE_LABELS.get(lc, lc)
        r["events"] = ev_by_rec.get(r["id"], [])
        r["implementations"] = impl_by_rec.get(r["id"], [])
    return {"project_id": project_id, "recommendations": data,
            "lifecycle_labels": LIFECYCLE_LABELS, "data_nature": "real"}


# ---------- Implementations : mise en oeuvre reelle dans le projet source ----------

from dashboard.backend import implementations as impl_mod  # noqa: E402
from dashboard.backend import article_architecture as arch_mod  # noqa: E402


class ImplementInput(BaseModel):
    recommendation_ids: list[int]
    mode: str = "accept-edits"
    model: str | None = None
    thought: str | None = None
    article_slug: str | None = None
    article_instructions: str | None = None


@app.post("/api/projects/{project_id}/implementations")
def start_implementation(project_id: str, inp: ImplementInput):
    """Lance la mise en oeuvre reelle : worktree isole + mission Devin contextualisee.
    La copie personnelle du developpeur n'est jamais touchee."""
    if inp.mode == "bypass":
        raise HTTPException(400, "mode bypass interdit")
    if not inp.recommendation_ids:
        raise HTTPException(400, "au moins une recommandation requise")
    conn = db()
    result = impl_mod.start_implementation(
        conn, manager, project_id, inp.recommendation_ids, inp.mode, inp.model, inp.thought,
        article_options={"article_slug": inp.article_slug, "article_instructions": inp.article_instructions})
    conn.close()
    if not result["ok"]:
        raise HTTPException(400, result["error"])
    return result


_gsc_refresh_lock = threading.Lock()


@app.post("/api/projects/{project_id}/gsc/refresh")
def refresh_gsc(project_id: str):
    """Collecte directe GSC, sans Devin ni fixture. Fenêtres réellement retournées."""
    from engine.gsc import collect_search_analytics
    from engine.db import insert_gsc_rows
    if not _gsc_refresh_lock.acquire(blocking=False):
        raise HTTPException(409, "Une actualisation Search Console est déjà en cours")
    try:
        conn = db()
        try:
            from engine.project_context import resolve_project, UnknownProjectError, ProjectConfigError
            try:
                ctx = resolve_project(conn, project_id)
                ctx.require("gsc")
            except UnknownProjectError as exc:
                raise HTTPException(404, str(exc)) from exc
            except ProjectConfigError as exc:
                raise HTTPException(400, str(exc)) from exc
        finally:
            conn.close()
        prop = ctx.gsc_property or ctx.site_url
        results = {}
        # Quatre jeux de dimensions : date pour la vue d'ensemble, query,page pour
        # opportunites/cannibalisation, date,query et date,page pour les ecrans
        # mots-cles et pages (sinon ils restent vides apres un refresh).
        for dimensions, days in (("date", 90), ("query,page", 28), ("date,query", 28), ("date,page", 28)):
            try:
                payload = collect_search_analytics(prop, days=days, dimensions=dimensions, allow_fixture=False)
                if payload.get("data_nature") != "real" or payload.get("errors"):
                    raise ValueError("; ".join(payload.get("errors") or ["Collecte réelle non confirmée"]))
                period = payload.get("period") or {}
                first, last = period.get("start"), period.get("end")
                if not first or not last or dt_date.fromisoformat(first) > dt_date.fromisoformat(last):
                    raise ValueError("Période Google non confirmée")
                data = payload.get("rows")
                if not isinstance(data, list):
                    raise ValueError("Lignes Google absentes")
                conn = db()
                try:
                    collected_at = datetime.now(timezone.utc).isoformat()
                    inserted = insert_gsc_rows(conn, project_id, collected_at, first, last, dimensions, data, "real")
                    # Une nouvelle réponse Google peut corriger des lignes de la même fenêtre.
                    with conn:
                        for row in data:
                            keys = "|".join(row.get("keys") or []) or "_site_total"
                            conn.execute("""
                                UPDATE gsc_stats SET collected_at=?, clicks=?, impressions=?, ctr=?, position=?
                                WHERE project_id=? AND start_date=? AND end_date=? AND dimensions=?
                                  AND dimension_keys=? AND data_nature='real'
                            """, (collected_at, row.get("clicks"), row.get("impressions"), row.get("ctr"),
                                  row.get("position"), project_id, first, last, dimensions, keys))
                finally:
                    conn.close()
                results[dimensions] = {"ok": True, "rows": len(data), "inserted": inserted, "period": {"start": first, "end": last}}
            except Exception as exc:
                results[dimensions] = {"ok": False, "error": str(exc)[:300]}
        ok = all(x["ok"] for x in results.values())
        return {"ok": ok, "results": results, "rows_upserted": sum(x.get("inserted", 0) for x in results.values()),
                "error": "; ".join(k + ": " + v["error"] for k, v in results.items() if not v["ok"]) if not ok else None,
                "data_nature": "real" if ok else "partial_or_error",
                "note": "Actualisation directe sans token Devin"}
    finally:
        _gsc_refresh_lock.release()


# ---------- Articles : espace editorial ----------

def _has_column(conn: sqlite3.Connection, table: str, column: str) -> bool:
    return any(r[1] == column for r in conn.execute(f"PRAGMA table_info({table})").fetchall())


def _has_table(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


def _article_run_info(conn: sqlite3.Connection, project_id: str, rec_id: int,
                      linked_run_id: str | None = None) -> dict | None:
    """Run de redaction lie a l'article, avec repli sur la trace reelle du nom de fichier."""
    if not _has_table(conn, "devin_runs"):
        return None
    if linked_run_id:
        row = conn.execute(
            "SELECT run_id, status, started_at, ended_at FROM devin_runs WHERE run_id=? AND project_id=?",
            (linked_run_id, project_id)).fetchone()
        if row:
            return dict(row)
    needle = f"article-{rec_id}.md"
    for row in conn.execute(
            """SELECT run_id, status, started_at, ended_at, events_json FROM devin_runs
               WHERE project_id=? AND mission_type='custom' ORDER BY started_at DESC LIMIT 20""",
            (project_id,)).fetchall():
        if needle in (row["events_json"] or ""):
            return {k: row[k] for k in ("run_id", "status", "started_at", "ended_at")}
    return None


def _article_rec(conn: sqlite3.Connection, rec_id: int) -> sqlite3.Row:
    r = conn.execute(
        "SELECT * FROM recommendations WHERE id=? AND action_type='new_article'", (rec_id,)).fetchone()
    if not r:
        raise HTTPException(404, "article inconnu (recommandation de type new_article requise)")
    return r


@app.get("/api/articles/{rec_id}")
def article_detail(rec_id: int):
    """Detail editorial : recommandation d'origine, versions, date prevue."""
    conn = db()
    r = _article_rec(conn, rec_id)
    versions = rows(conn,
        "SELECT id, version_no, author, note, created_at, length(content) AS size FROM article_versions WHERE recommendation_id=? ORDER BY version_no DESC",
        (rec_id,))
    d = dict(r)
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    draft_path = os.path.join(root, "content", r["project_id"], f"article-{rec_id}.md")
    draft_exists = os.path.exists(draft_path)
    d["draft_file"] = {
        "exists": draft_exists,
        "path": f"content/{r['project_id']}/article-{rec_id}.md",
        "size": os.path.getsize(draft_path) if draft_exists else 0,
    }
    d["redaction_run"] = _article_run_info(
        conn, r["project_id"], rec_id, d.get("article_run_id") if _has_column(conn, "recommendations", "article_run_id") else None)
    d["editorial_architecture"] = arch_mod.sync_from_run(conn, r["project_id"])
    conn.close()
    d["versions"] = versions
    return {"article": d, "data_nature": "real"}


class ArticleRunInput(BaseModel):
    run_id: str


@app.post("/api/articles/{rec_id}/redaction-run")
def link_article_redaction_run(rec_id: int, inp: ArticleRunInput):
    """Lie la mission Devin de redaction a l'article — base du guidage automatique."""
    conn = db()
    r = _article_rec(conn, rec_id)
    run = conn.execute(
        "SELECT run_id, project_id, status FROM devin_runs WHERE run_id=?",
        (inp.run_id,)).fetchone() if _has_table(conn, "devin_runs") else None
    if not run:
        conn.close()
        raise HTTPException(404, "mission Devin inconnue — liaison refusee")
    if run["project_id"] != r["project_id"]:
        conn.close()
        raise HTTPException(409, "cette mission Devin appartient a un autre projet — liaison refusee")
    conn.execute("UPDATE recommendations SET article_run_id=? WHERE id=?", (inp.run_id, rec_id))
    mission = conn.execute(
        "SELECT id, links_json FROM workplan_missions WHERE project_id=? AND mission_key=?",
        (r["project_id"], f"article:{rec_id}")).fetchone()
    if mission:
        links = json.loads(mission["links_json"] or "{}")
        links["run_id"] = inp.run_id
        conn.execute(
            "UPDATE workplan_missions SET links_json=?, updated_at=? WHERE id=?",
            (json.dumps(links, ensure_ascii=False), datetime.now(timezone.utc).isoformat(), mission["id"]))
    conn.commit()
    conn.close()
    return {"ok": True, "run_id": inp.run_id, "run_status": run["status"]}


class ArchitecturePrepareInput(BaseModel):
    recommendation_id: int | None = None
    force: bool = False


class ArchitectureValidateInput(BaseModel):
    route_base: str | None = None
    notes: str | None = None


@app.get("/api/projects/{project_id}/editorial-architecture")
def get_editorial_architecture(project_id: str):
    conn = db()
    state = arch_mod.sync_from_run(conn, project_id)
    conn.close()
    return {"architecture": state, "data_nature": "real"}


@app.post("/api/projects/{project_id}/editorial-architecture/prepare")
def prepare_editorial_architecture(project_id: str, inp: ArchitecturePrepareInput):
    """Lance une inspection Devin READ-ONLY de l'architecture éditoriale du site."""
    conn = db()
    state = arch_mod.sync_from_run(conn, project_id)
    if state.get("status") == "preparation_en_cours":
        conn.close()
        raise HTTPException(409, "une inspection d'architecture est déjà en cours")
    if state.get("status") == "approuvee" and not inp.force:
        conn.close()
        raise HTTPException(409, "architecture déjà validée — relancez explicitement avec force=true pour la réviser")
    rec = None
    if inp.recommendation_id is not None:
        rec_row = _article_rec(conn, inp.recommendation_id)
        if rec_row["project_id"] != project_id:
            conn.close()
            raise HTTPException(409, "cet article appartient à un autre projet")
        rec = dict(rec_row)
    try:
        snapshot = arch_mod.export_source_snapshot(project_id)
    except ValueError as exc:
        conn.close()
        raise HTTPException(400, str(exc)) from exc
    try:
        prompt = arch_mod.build_preparation_prompt(project_id, rec, snapshot)
    except ValueError as exc:
        conn.close()
        raise HTTPException(400, str(exc)) from exc
    try:
        run = manager.start(project_id, "custom", "plan", None, None, prompt)
    except ValueError as exc:
        conn.close()
        raise HTTPException(400, str(exc)) from exc
    arch_mod.upsert_preparation(conn, project_id, run.run_id, inp.recommendation_id)
    if inp.recommendation_id is not None:
        mission = conn.execute(
            "SELECT id, links_json FROM workplan_missions WHERE project_id=? AND mission_key=?",
            (project_id, f"article:{inp.recommendation_id}")).fetchone()
        if mission:
            links = json.loads(mission["links_json"] or "{}")
            links["architecture_run_id"] = run.run_id
            conn.execute(
                "UPDATE workplan_missions SET links_json=?, updated_at=? WHERE id=?",
                (json.dumps(links, ensure_ascii=False), datetime.now(timezone.utc).isoformat(), mission["id"]))
        conn.commit()
    conn.close()
    return {"ok": True, "run_id": run.run_id, "status": run.status,
            "note": "inspection lancée en lecture seule — aucun fichier du site ne sera modifié"}


@app.post("/api/projects/{project_id}/editorial-architecture/validate")
def validate_editorial_architecture(project_id: str, inp: ArchitectureValidateInput):
    conn = db()
    try:
        result = arch_mod.validate(conn, project_id, inp.route_base, inp.notes)
    except ValueError as exc:
        conn.close()
        raise HTTPException(400, str(exc)) from exc
    conn.close()
    if not result.get("ok"):
        raise HTTPException(400, result["error"])
    return result


@app.get("/api/articles/{rec_id}/versions/{version_no}")
def article_version_content(rec_id: int, version_no: int):
    conn = db()
    _article_rec(conn, rec_id)
    v = conn.execute(
        "SELECT * FROM article_versions WHERE recommendation_id=? AND version_no=?",
        (rec_id, version_no)).fetchone()
    conn.close()
    if not v:
        raise HTTPException(404, "version inconnue")
    return dict(v)


class VersionInput(BaseModel):
    content: str
    note: str | None = None


@app.post("/api/articles/{rec_id}/versions")
def save_article_version(rec_id: int, inp: VersionInput):
    """Sauvegarde une version editee manuellement — auteur 'utilisateur'."""
    if len(inp.content.strip()) < 50:
        raise HTTPException(400, "contenu trop court pour un article (50 caracteres min)")
    conn = db()
    _article_rec(conn, rec_id)
    last = conn.execute(
        "SELECT MAX(version_no) AS v FROM article_versions WHERE recommendation_id=?", (rec_id,)).fetchone()
    vno = (last["v"] or 0) + 1
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "INSERT INTO article_versions (recommendation_id, version_no, content, author, note, created_at) VALUES (?,?,?,?,?,?)",
        (rec_id, vno, inp.content, "utilisateur", inp.note, now))
    conn.commit()
    conn.close()
    return {"ok": True, "version_no": vno}


@app.post("/api/articles/{rec_id}/import")
def import_article_version(rec_id: int):
    """Importe le fichier redige par Devin (content/{projet}/article-{id}.md) comme nouvelle version.
    Le fichier doit avoir ete reellement ecrit par la mission — aucun contenu n'est invente."""
    conn = db()
    r = _article_rec(conn, rec_id)
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    path = os.path.join(root, "content", r["project_id"], f"article-{rec_id}.md")
    if not os.path.exists(path):
        conn.close()
        raise HTTPException(404, f"fichier introuvable: content/{r['project_id']}/article-{rec_id}.md — la mission de redaction a-t-elle termine ?")
    content = open(path, encoding="utf-8").read()
    if len(content.strip()) < 100:
        conn.close()
        raise HTTPException(400, "fichier trop court — contenu suspect, verification manuelle requise")
    last = conn.execute(
        "SELECT MAX(version_no) AS v FROM article_versions WHERE recommendation_id=?", (rec_id,)).fetchone()
    vno = (last["v"] or 0) + 1
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "INSERT INTO article_versions (recommendation_id, version_no, content, author, note, created_at) VALUES (?,?,?,?,?,?)",
        (rec_id, vno, content, "devin", f"importe depuis {path}", now))
    conn.commit()
    conn.close()
    return {"ok": True, "version_no": vno, "size": len(content)}


class ScheduleInput(BaseModel):
    date: str | None = None


@app.post("/api/articles/{rec_id}/schedule")
def schedule_article(rec_id: int, inp: ScheduleInput):
    """Date de publication prevue — calendrier editorial."""
    conn = db()
    _article_rec(conn, rec_id)
    conn.execute("UPDATE recommendations SET scheduled_date=? WHERE id=?", (inp.date, rec_id))
    conn.commit()
    conn.close()
    return {"ok": True, "scheduled_date": inp.date}


@app.post("/api/articles/{rec_id}/validate-content")
def validate_article_content(rec_id: int):
    """Validation editoriale : exige au moins une version reelle — jamais a vide."""
    conn = db()
    _article_rec(conn, rec_id)
    n = conn.execute(
        "SELECT COUNT(*) AS n FROM article_versions WHERE recommendation_id=?", (rec_id,)).fetchone()
    if not n["n"]:
        conn.close()
        raise HTTPException(400, "aucune version redigee — impossible de valider un article sans contenu")
    conn.execute(
        "UPDATE recommendations SET validation_status='approved', validated_at=? WHERE id=?",
        (datetime.now(timezone.utc).isoformat(), rec_id))
    from engine.db import set_lifecycle
    set_lifecycle(conn, rec_id, "approuvee", "validation_editoriale",
                  evidence=f"validation editoriale explicite de l'utilisateur — {n['n']} version(s) disponible(s)")
    project_id = conn.execute("SELECT project_id FROM recommendations WHERE id=?", (rec_id,)).fetchone()["project_id"]
    mission = conn.execute(
        "SELECT id FROM workplan_missions WHERE project_id=? AND mission_key=?",
        (project_id, f"article:{rec_id}")).fetchone()
    has_manual_steps = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='workplan_manual_steps'").fetchone()
    if mission and has_manual_steps:
        conn.execute(
            "INSERT OR REPLACE INTO workplan_manual_steps (mission_id, step_id, validated_at) VALUES (?,?,?)",
            (mission["id"], "relecture", datetime.now(timezone.utc).isoformat()))
    conn.commit()
    conn.close()
    return {"ok": True, "note": "article valide — integration au site desormais possible"}


# ---------- Plan de travail quotidien ----------

from engine import workplan as wp  # noqa: E402


@app.get("/api/projects/{project_id}/workplan/today")
def workplan_today(project_id: str):
    conn = db()
    plan = wp.get_daily_plan(conn, project_id)
    conn.close()
    return plan


class WorkplanStateInput(BaseModel):
    active_mission_id: int | None = None
    guided: bool | None = None
    budget_minutes: int | None = None


@app.get("/api/projects/{project_id}/workplan/state")
def get_workplan_state(project_id: str):
    """Etat persistant de l'interface guidee — survit aux actualisations et redemarrages."""
    conn = db()
    r = conn.execute("SELECT * FROM workplan_state WHERE project_id=?", (project_id,)).fetchone()
    out = {"active_mission_id": None, "guided": False, "budget_minutes": 30, "active_mission": None}
    if r:
        out.update({"active_mission_id": r["active_mission_id"], "guided": bool(r["guided"]),
                    "budget_minutes": r["budget_minutes"] or 30})
    if out["active_mission_id"]:
        wp.get_daily_plan(conn, project_id)  # reconciliation fraiche
        m = conn.execute("SELECT * FROM workplan_missions WHERE id=? AND project_id=?", (out["active_mission_id"], project_id)).fetchone()
        if m and m["status"] not in ("terminee", "ignoree", "echouee"):
            md = dict(m)
            wp._enrich(conn, md)
            out["active_mission"] = md
        else:
            # Mission terminée, supprimée ou étrangère : effacer le lien invalide.
            conn.execute("UPDATE workplan_state SET active_mission_id=NULL, guided=0 WHERE project_id=?", (project_id,))
            conn.commit()
            out["active_mission_id"] = None
            out["guided"] = False
            if m:
                out["mission_just_completed"] = True
    conn.close()
    return out


@app.put("/api/projects/{project_id}/workplan/state")
def put_workplan_state(project_id: str, inp: WorkplanStateInput):
    conn = db()
    if not conn.execute("SELECT 1 FROM projects WHERE project_id=? AND active=1", (project_id,)).fetchone():
        conn.close()
        raise HTTPException(404, "projet inconnu ou inactif")
    if inp.active_mission_id is not None:
        _require_owned_workplan_mission(conn, project_id, inp.active_mission_id)
    conn.execute("INSERT OR IGNORE INTO workplan_state (project_id, budget_minutes, updated_at) VALUES (?,30,?)",
                 (project_id, datetime.now(timezone.utc).isoformat()))
    sets, params = [], []
    if inp.active_mission_id is not None or inp.active_mission_id is None:
        if inp.active_mission_id is not None:
            sets.append("active_mission_id=?"); params.append(inp.active_mission_id)
    if inp.guided is not None:
        sets.append("guided=?"); params.append(1 if inp.guided else 0)
    if inp.budget_minutes is not None:
        if inp.budget_minutes < 5 or inp.budget_minutes > 480:
            conn.close()
            raise HTTPException(400, "budget entre 5 et 480 minutes")
        sets.append("budget_minutes=?"); params.append(inp.budget_minutes)
    if inp.active_mission_id is None and inp.guided is False:
        sets.append("active_mission_id=NULL")
    if sets:
        params.append(datetime.now(timezone.utc).isoformat())
        params.append(project_id)
        conn.execute(f"UPDATE workplan_state SET {', '.join(sets)}, updated_at=? WHERE project_id=?", params)
    conn.commit()
    conn.close()
    return {"ok": True}


@app.delete("/api/projects/{project_id}/workplan/active")
def clear_active_mission(project_id: str):
    conn = db()
    conn.execute("UPDATE workplan_state SET active_mission_id=NULL, guided=0, updated_at=? WHERE project_id=?",
                 (datetime.now(timezone.utc).isoformat(), project_id))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.get("/api/projects/{project_id}/workplan/week")
def workplan_week(project_id: str):
    conn = db()
    data = wp.get_week_plan(conn, project_id)
    conn.close()
    return data


@app.get("/api/projects/{project_id}/workplan/roadmap")
def workplan_roadmap(project_id: str):
    """Objectifs 30 jours interactifs — progression du travail (missions)
    distinguee de la progression du referencement (GSC)."""
    conn = db()
    wp.get_daily_plan(conn, project_id)  # reconciliation a jour
    missions = rows(conn, "SELECT mission_type, status, completed_steps, total_steps FROM workplan_missions WHERE project_id=?", (project_id,))

    def progress(types):
        ms = [m for m in missions if m["mission_type"] in types]
        if not ms:
            return {"missions": 0, "done": 0, "pct": 0}
        done = len([m for m in ms if m["status"] == "terminee"])
        steps_done = sum(m["completed_steps"] for m in ms)
        steps_total = sum(max(m["total_steps"], 1) for m in ms)
        return {"missions": len(ms), "done": done, "pct": int(100 * steps_done / max(steps_total, 1))}

    tech_recs = rows(conn, """SELECT COUNT(*) AS n FROM recommendations
        WHERE project_id=? AND action_type='technical_fix' AND lifecycle NOT IN ('fusionnee','rejetee')""", (project_id,))
    tech_done = rows(conn, """SELECT COUNT(*) AS n FROM recommendations
        WHERE project_id=? AND action_type='technical_fix' AND lifecycle IN ('production_confirmee','mesure_en_cours','terminee')""", (project_id,))
    published = rows(conn, "SELECT COUNT(*) AS n FROM recommendations WHERE project_id=? AND validation_status='published'", (project_id,))

    objectives = [
        {"id": "fondations", "title": "Fondations techniques",
         "description": "sitemap, canonicals, images, schema.org — la base technique du site",
         "work": progress(["corrections_techniques", "suivi_implementation"]),
         "seo_note": f"{tech_done[0]['n']}/{tech_recs[0]['n']} corrections techniques en production",
         "impact": "fondation — effet indirect, pas de pic attendu"},
        {"id": "pages", "title": "Optimisation des pages à potentiel",
         "description": "pages avec impressions reelles mais CTR faible ou contenu insuffisant",
         "work": progress(["optimisation_page"]),
         "seo_note": "mesurable a J+28+ apres chaque publication",
         "impact": "levier direct — titres, intentions, contenu"},
        {"id": "contenu", "title": "Contenu éditorial",
         "description": "articles piliers sur les requetes a potentiel non couvertes",
         "work": progress(["article"]),
         "seo_note": "4 a 12 semaines avant positionnement d'un nouvel article",
         "impact": "croissance long terme"},
        {"id": "mesure", "title": "Mesure des effets",
         "description": "verifier que les modifications publiees produisent des resultats",
         "work": progress(["mesures"]),
         "seo_note": f"{published[0]['n']} modification(s) actuellement publiee(s) et mesuree(s)",
         "impact": "pilotage — sans mesure, pas de strategie"},
    ]

    # progression SEO reelle — pas celle du travail
    gsc = rows(conn, """SELECT SUM(clicks) AS c FROM gsc_stats
        WHERE project_id=? AND dimensions='date' AND data_nature='real'
        AND start_date >= date('now', '-30 days')""", (project_id,))
    conn.close()
    return {"objectives": objectives,
            "note_honnete": "la progression 'travail' mesure vos actions ; la progression du referencement se lit dans la Vue d'ensemble — les deux sont distincts volontairement",
            "data_nature": "real"}


def _require_owned_workplan_mission(conn, project_id: str, mission_id: int):
    row = conn.execute("SELECT * FROM workplan_missions WHERE id=? AND project_id=?", (mission_id, project_id)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "mission inconnue pour ce projet")
    return row


class ManualStepInput(BaseModel):
    step_id: str


@app.post("/api/workplan/missions/{mission_id}/manual-step")
def validate_manual_step(mission_id: int, inp: ManualStepInput, project_id: str):
    """Validation manuelle d'une etape humaine — distinguee des validations auto."""
    conn = db()
    m = _require_owned_workplan_mission(conn, project_id, mission_id)
    spec = json.loads(m["verify_spec_json"] or "{}")
    st = next((s for s in spec.get("steps", []) if s["id"] == inp.step_id), None)
    if not st:
        conn.close()
        raise HTTPException(404, "etape inconnue")
    if not st.get("manual"):
        conn.close()
        raise HTTPException(400, "cette etape est verifiee automatiquement — pas de validation manuelle possible")
    conn.execute("INSERT OR REPLACE INTO workplan_manual_steps (mission_id, step_id, validated_at) VALUES (?,?,?)",
                 (mission_id, inp.step_id, datetime.now(timezone.utc).isoformat()))
    conn.commit()
    wp.reconcile(conn, project_id)
    conn.close()
    return {"ok": True, "note": "etape validee manuellement — horodatee et distinguee des preuves automatiques"}


@app.delete("/api/workplan/missions/{mission_id}/manual-step/{step_id}")
def unvalidate_manual_step(mission_id: int, step_id: str, project_id: str):
    conn = db()
    _require_owned_workplan_mission(conn, project_id, mission_id)
    conn.execute("DELETE FROM workplan_manual_steps WHERE mission_id=? AND step_id=?", (mission_id, step_id))
    # retirer aussi la preuve pour que la reconciliation recalcule
    m = conn.execute("SELECT evidence_json FROM workplan_missions WHERE id=?", (mission_id,)).fetchone()
    if m:
        ev = json.loads(m["evidence_json"] or "{}")
        ev.pop(step_id, None)
        conn.execute("UPDATE workplan_missions SET evidence_json=? WHERE id=?",
                     (json.dumps(ev, ensure_ascii=False), mission_id))
    conn.commit()
    conn.close()
    return {"ok": True}


class IgnoreInput(BaseModel):
    reason: str


@app.post("/api/workplan/missions/{mission_id}/ignore")
def ignore_workplan_mission(mission_id: int, inp: IgnoreInput, project_id: str):
    if len(inp.reason.strip()) < 5:
        raise HTTPException(400, "justification requise (5 caracteres min) — une mission ignoree doit etre explicable")
    conn = db()
    _require_owned_workplan_mission(conn, project_id, mission_id)
    conn.execute("UPDATE workplan_missions SET status='ignoree', ignore_reason=?, status_updated_at=? WHERE id=? AND project_id=?",
                 (inp.reason.strip(), datetime.now(timezone.utc).isoformat(), mission_id, project_id))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.post("/api/workplan/missions/{mission_id}/postpone")
def postpone_workplan_mission(mission_id: int, project_id: str):
    """Report au lendemain — la mission garde son historique, n'est jamais recreee."""
    conn = db()
    _require_owned_workplan_mission(conn, project_id, mission_id)
    tomorrow = (dt_date.today() + timedelta(days=1)).isoformat()
    conn.execute("UPDATE workplan_missions SET status='reportee', plan_date=?, status_updated_at=? WHERE id=? AND project_id=?",
                 (tomorrow, datetime.now(timezone.utc).isoformat(), mission_id, project_id))
    conn.commit()
    conn.close()
    return {"ok": True, "note": f"mission reportee au {tomorrow} — historique conserve"}


@app.post("/api/workplan/missions/{mission_id}/reactivate")
def reactivate_workplan_mission(mission_id: int, project_id: str):
    conn = db()
    _require_owned_workplan_mission(conn, project_id, mission_id)
    conn.execute("UPDATE workplan_missions SET status='a_faire', status_updated_at=? WHERE id=? AND project_id=? AND status IN ('reportee','ignoree')",
                 (datetime.now(timezone.utc).isoformat(), mission_id, project_id))
    conn.commit()
    conn.close()
    return {"ok": True}


# ---------- Pull Requests GitHub + verification production ----------
from engine import github_sync as gh  # noqa: E402

from engine.project_target import implementation_target


def _git_target(conn, impl):
    try:
        return implementation_target(dict(impl))
    except ValueError as exc:
        conn.close()
        raise HTTPException(409, str(exc)) from exc


def _impl_row(conn, impl_id):
    r = conn.execute("SELECT * FROM implementations WHERE id=?", (impl_id,)).fetchone()
    if not r:
        raise HTTPException(404, "implementation inconnue")
    return r


@app.post("/api/implementations/{impl_id}/pr/create")
def create_pull_request(impl_id: int):
    conn = db()
    impl = _impl_row(conn, impl_id)
    if impl["status"] != "push_effectue":
        conn.close()
        raise HTTPException(400, f"la branche doit etre poussee d'abord (statut : {impl['status']})")
    gate = impl_mod.check_before_publication(dict(impl))
    if not gate.get("ok"):
        conn.close()
        raise HTTPException(409, gate.get("error", "verification pre-publication impossible"))
    recs = conn.execute("SELECT r.id, r.title FROM implementation_recs ir JOIN recommendations r ON r.id=ir.recommendation_id WHERE ir.implementation_id=?", (impl_id,)).fetchall()
    titles = chr(10).join(f"- #{r['id']} {r['title']}" for r in recs)
    body = ("Implementation SEO generee par le Marketing Studio." + chr(10) + chr(10)
            + "Recommandations traitees :" + chr(10) + titles + chr(10) + chr(10)
            + "Diff relu, commit et push autorises par l'utilisateur.")
    repo, base = _git_target(conn, impl)
    res = gh.create_pr(repo, impl["branch"], base, f"seo: implementation #{impl_id}", body, expected_sha=impl["commit_hash"])
    if res.get("ok"):
        conn.execute("UPDATE implementations SET pr_number=?, pr_url=? WHERE id=?", (res["number"], res["url"], impl_id))
        conn.commit()
        if gate.get("warning"):
            res["warning"] = gate["warning"]
    conn.close()
    return res


@app.get("/api/implementations/{impl_id}/pr/status")
def pull_request_status(impl_id: int):
    conn = db()
    impl = _impl_row(conn, impl_id)
    repo, base = _git_target(conn, impl)
    number = impl["pr_number"]
    if not number:
        found = gh.find_open_pr(repo, impl["branch"], base=base, expected_sha=impl["commit_hash"])
        if found:
            number = found["number"]
            conn.execute("UPDATE implementations SET pr_number=?, pr_url=? WHERE id=?", (number, found["url"], impl_id))
            conn.commit()
    conn.close()
    if not number:
        return {"ok": True, "exists": False}
    st = gh.pr_status(repo, number)
    if not gh.pr_matches(st, repo, impl["branch"], base, impl["commit_hash"]):
        raise HTTPException(409, "identite PR ou commit non confirme")
    st["exists"] = True
    return st


class MergeInput(BaseModel):
    confirm: bool = False


@app.post("/api/implementations/{impl_id}/pr/merge")
def merge_pull_request(impl_id: int, inp: MergeInput):
    """Fusion REELLE dans master — exige confirm=true explicite."""
    if not inp.confirm:
        raise HTTPException(400, "confirmation explicite requise (confirm=true)")
    conn = db()
    impl = _impl_row(conn, impl_id)
    if impl["status"] != "push_effectue":
        conn.close()
        raise HTTPException(409, "terminer la mission, relire, commiter et pousser avant de fusionner")
    number = impl["pr_number"]
    if not number:
        conn.close()
        raise HTTPException(400, "aucune PR creee pour cette implementation")
    repo, base = _git_target(conn, impl)
    gate = impl_mod.check_before_publication(dict(impl))
    conn.close()
    if not gate.get("ok"):
        raise HTTPException(409, gate.get("error", "verification pre-fusion impossible"))
    return gh.merge_pr(repo, number, head=impl["branch"], base=base, expected_sha=impl["commit_hash"])


@app.get("/api/implementations/{impl_id}/production-check")
def production_check(impl_id: int):
    """Verification REELLE sur le site en production — adaptee au type de correction."""
    from engine.production_check import verify_recommendation
    conn = db()
    impl = _impl_row(conn, impl_id)
    project_id = impl["project_id"]
    recs = conn.execute("SELECT r.* FROM implementation_recs ir JOIN recommendations r ON r.id=ir.recommendation_id WHERE ir.implementation_id=? AND r.project_id=?", (impl_id, project_id)).fetchall()
    conn.close()
    results = []
    for r in recs:
        try:
            res = verify_recommendation(dict(r), project_id=project_id)
        except Exception as e:
            res = {"verified": None, "explanation": f"verification impossible : {str(e)[:100]}"}
        results.append({"rec_id": r["id"], "fix_verified": res["verified"], "explanation": res["explanation"]})
    return {"ok": True, "results": results, "checked_at": datetime.now(timezone.utc).isoformat()}


@app.get("/api/implementations")
def list_implementations(project_id: str):
    conn = db()
    data = rows(conn, """
        SELECT i.*, GROUP_CONCAT(ir.recommendation_id) AS rec_ids
        FROM implementations i LEFT JOIN implementation_recs ir ON ir.implementation_id = i.id
        WHERE i.project_id=? GROUP BY i.id ORDER BY i.id DESC
    """, (project_id,))
    for item in data:
        detail = impl_mod.implementation_detail(conn, item["id"])
        if detail:
            item.update(detail)
    conn.close()
    return {"implementations": data, "data_nature": "real"}


@app.get("/api/implementations/{impl_id}")
def get_implementation(impl_id: int):
    conn = db()
    d = impl_mod.implementation_detail(conn, impl_id)
    conn.close()
    if not d:
        raise HTTPException(404, "implementation inconnue")
    return d


@app.get("/api/implementations/{impl_id}/diff")
def get_implementation_diff(impl_id: int):
    conn = db()
    d = impl_mod.implementation_diff(conn, impl_id)
    conn.close()
    if not d.get("ok"):
        raise HTTPException(404, d.get("error", "diff indisponible"))
    return d


class GitOpInput(BaseModel):
    message: str | None = None


@app.post("/api/implementations/{impl_id}/revalidate-target")
def implementation_revalidate_target(impl_id: int):
    """Retro-attestation d'une implementation ancienne — clic utilisateur explicite.
    Verifie le worktree reel puis fixe depot/chemin/commit de base factuels."""
    conn = db()
    result = impl_mod.revalidate_target(conn, impl_id)
    conn.close()
    if not result.get("ok"):
        raise HTTPException(409, result.get("error", "revalidation impossible"))
    return result


@app.post("/api/implementations/{impl_id}/git/{operation}")
def implementation_git_op(impl_id: int, operation: str, inp: GitOpInput):
    """Operations Git deterministes — chacune est une autorisation explicite.
    Aucune ne touche la copie personnelle du developpeur."""
    if operation not in ("commit", "push", "create-pr"):
        raise HTTPException(400, "operation doit etre commit|push|create-pr")
    conn = db()
    result = impl_mod.git_operation(conn, impl_id, operation, inp.message)
    conn.close()
    if not result.get("ok") and not result.get("gh_missing"):
        raise HTTPException(400, result.get("error", "echec operation"))
    return result


def _parse_diff_pedagogique(diff_text: str) -> dict:
    """Analyse deterministe du diff — stats par fichier + indices d'objectif SEO.
    Aucune invention : les objectifs sont deduits de motifs reels dans le contenu,
    et etiquetes comme detection automatique."""
    files = []
    cur = None
    for line in diff_text.splitlines():
        if line.startswith("diff --git"):
            if cur:
                files.append(cur)
            parts = line.split(" b/")
            cur = {"file": parts[-1] if len(parts) > 1 else line, "added": 0, "removed": 0,
                   "new_file": False, "hints": [], "lines": []}
        elif cur is not None:
            if line.startswith("new file"):
                cur["new_file"] = True
            elif line.startswith("+") and not line.startswith("+++"):
                cur["added"] += 1
                cur["lines"].append(("+", line[1:]))
            elif line.startswith("-") and not line.startswith("---"):
                cur["removed"] += 1
                cur["lines"].append(("-", line[1:]))
    if cur:
        files.append(cur)

    # detection automatique d'objectifs SEO — motifs reels dans le contenu ajoute
    patterns = [
        ("canonical", "balise canonical", ["canonical"]),
        ("sitemap", "sitemap XML", ["<urlset", "<loc>", "sitemap"]),
        ("dimensions", "dimensions d'images (width/height)", ["width=", "height="]),
        ("schema", "donnees structurees JSON-LD schema.org", ["application/ld+json", "@type", "SoftwareApplication", "FAQPage"]),
        ("robots", "regles robots.txt", ["User-agent", "Disallow", "Sitemap:"]),
        ("meta", "balises meta (title/description)", ["useHead", "meta", "description"]),
    ]
    for f in files:
        content = "\n".join(txt for op, txt in f["lines"] if op == "+").lower()
        seen = set()
        for _, label, kws in patterns:
            if any(kw.lower() in content for kw in kws) and label not in seen:
                f["hints"].append(label)
                seen.add(label)
        del f["lines"]  # le detail brut reste dispo via le diff complet

    total_add = sum(f["added"] for f in files)
    total_del = sum(f["removed"] for f in files)
    return {
        "file_count": len(files), "total_added": total_add, "total_removed": total_del,
        "files": [{"file": f["file"], "added": f["added"], "removed": f["removed"],
                   "new_file": f["new_file"], "hints": f["hints"]} for f in files],
        "hints_source": "detection automatique par motifs — pas une analyse humaine",
    }


@app.get("/api/implementations/{impl_id}/diff-summary")
def implementation_diff_summary(impl_id: int):
    """Resume pedagogique du diff — pour non-experts, fonde sur le diff reel."""
    conn = db()
    d = impl_mod.implementation_diff(conn, impl_id)
    conn.close()
    if not d.get("ok"):
        raise HTTPException(404, d.get("error", "diff indisponible"))
    result = _parse_diff_pedagogique(d.get("diff", ""))
    result["truncated"] = d.get("truncated", False)
    return result


class CorrectionInput(BaseModel):
    feedback: str
    extra_prompt: str | None = None
    model: str | None = None
    thought: str | None = None


_implementation_retry_lock = threading.Lock()


def _link_new_implementation_run(conn, impl_id, run_id):
    # Nouvelle tentative : les preuves de l'ancienne execution ne valent plus.
    for mid, evj, lj in conn.execute(
            "SELECT id, evidence_json, links_json FROM workplan_missions WHERE mission_key=?",
            (f"suivi-impl:{impl_id}",)).fetchall():
        links = json.loads(lj or "{}")
        links["run_id"] = run_id
        conn.execute("DELETE FROM workplan_manual_steps WHERE mission_id=? AND step_id IN ('diff_verified','diff','pr_checks')", (mid,))
        ev = json.loads(evj or "{}")
        for key in ("devin_done","diff_verified","diff","commit","push","pr_checks","pr_merged","deploy_wait","production","_cache"):
            ev.pop(key, None)
        conn.execute("UPDATE workplan_missions SET evidence_json=?, links_json=?, status='en_cours' WHERE id=?",
                     (json.dumps(ev, ensure_ascii=False), json.dumps(links), mid))
    conn.commit()


@app.post("/api/implementations/{impl_id}/repair-conflicts")
def repair_conflicts(impl_id: int):
    """Reparation de conflits — declenchee par clic utilisateur quand la PR est en conflit.
    Le conflit est REVÉRIFIÉ en direct avant de lancer la mission : aucune reparation a l'aveugle.
    La resolution reste non commitée — l'humain relit le diff puis finalise via le commit autorise."""
    conn = db()
    impl = _impl_row(conn, impl_id)
    repo, base = _git_target(conn, impl)
    number = impl["pr_number"]
    if not number:
        conn.close()
        raise HTTPException(400, "aucune PR — les conflits ne concernent que les PR existantes")
    st = gh.pr_status(repo, number)
    if not st.get("ok"):
        conn.close()
        raise HTTPException(502, "statut PR illisible : " + str(st.get("error", "?"))[:150])
    if st.get("merged"):
        conn.close()
        raise HTTPException(409, "PR deja fusionnee — aucun conflit a reparer")
    if st.get("state") != "open":
        conn.close()
        raise HTTPException(409, "la PR n'est plus ouverte — aucune reparation possible")
    if st.get("mergeable") is True:
        conn.close()
        raise HTTPException(409, "aucun conflit detecte — la PR peut etre fusionnee directement")
    if st.get("mergeable") is None:
        conn.close()
        raise HTTPException(409, "GitHub n'a pas encore calcule la fusionnabilite — reessayez dans quelques secondes")
    recs = [dict(r) for r in conn.execute(
        """SELECT r.id, r.title, r.action_type, r.detail FROM recommendations r
           JOIN implementation_recs ir ON ir.recommendation_id = r.id
           WHERE ir.implementation_id=?""", (impl_id,)).fetchall()]
    prompt = impl_mod.build_conflict_repair_prompt(
        impl["project_id"], recs, impl["worktree_path"], impl["branch"], base)
    conn.close()
    with _implementation_retry_lock:
        conn = db()
        try:
            result = impl_mod.start_correction(
                conn, manager, impl_id,
                "reparation automatique des conflits avec " + base,
                None, None, None, mission_prompt=prompt)
            if result.get("ok"):
                _link_new_implementation_run(conn, impl_id, result["run_id"])
        finally:
            conn.close()
    if not result.get("ok"):
        raise HTTPException(400, result.get("error", "echec lancement reparation"))
    result["note"] = ("mission de reparation lancee — la resolution restera non commitée : "
                      "relisez le diff puis autorisez le commit, qui finalisera le merge")
    return result


@app.post("/api/implementations/{impl_id}/correct")
def correct_implementation(impl_id: int, inp: CorrectionInput):
    if len(inp.feedback.strip()) < 10:
        raise HTTPException(400, "observations requises (10 caracteres min)")
    with _implementation_retry_lock:
        conn = db()
        try:
            result = impl_mod.start_correction(
                conn, manager, impl_id, inp.feedback.strip(), inp.extra_prompt, inp.model, inp.thought)
            if result.get("ok"):
                _link_new_implementation_run(conn, impl_id, result["run_id"])
        finally:
            conn.close()
    if not result.get("ok"):
        raise HTTPException(400, result.get("error", "echec correction"))
    return result


@app.post("/api/implementations/{impl_id}/resume")
def resume_implementation(impl_id: int):
    with _implementation_retry_lock:
        conn = db()
        try:
            result = impl_mod.resume_implementation(conn, manager, impl_id)
            if result.get("ok"):
                _link_new_implementation_run(conn, impl_id, result["run_id"])
        finally:
            conn.close()
    if not result.get("ok"):
        raise HTTPException(409, result.get("error", "reprise impossible"))
    return result


class ProductionInput(BaseModel):
    deployed_at: str | None = None


@app.post("/api/implementations/{impl_id}/confirm-production")
def confirm_production(impl_id: int, inp: ProductionInput):
    """Confirmation humaine de mise en production — un push n'est JAMAIS une preuve."""
    conn = db()
    result = impl_mod.confirm_production(conn, impl_id, inp.deployed_at)
    conn.close()
    if not result["ok"]:
        raise HTTPException(400, result["error"])
    return result


class RevisionInput(BaseModel):
    feedback: str


@app.post("/api/recommendations/{rec_id}/request-revision")
def request_revision(rec_id: int, inp: RevisionInput):
    """Demande de revision — repasse la recommandation en correction demandee,
    avec le feedback conserve pour la prochaine mission."""
    if len(inp.feedback.strip()) < 5:
        raise HTTPException(400, "feedback requis (5 caracteres min)")
    from engine.db import set_lifecycle
    conn = db()
    try:
        set_lifecycle(conn, rec_id, "correction_demandee", "revision",
                      evidence=f"revision demandee : {inp.feedback.strip()}", actor="utilisateur")
    except (KeyError, ValueError) as exc:
        conn.close()
        raise HTTPException(404, str(exc))
    conn.close()
    return {"ok": True, "note": "feedback enregistre — relancez la mise en oeuvre pour correction"}


class ValidationInput(BaseModel):
    decision: str  # approved | rejected | pending | published
    actor: str = "utilisateur"
    deployed_at: str | None = None  # date reelle de mise en production (YYYY-MM-DD), declaree par l'utilisateur


@app.post("/api/recommendations/{rec_id}/validate")
def validate_recommendation(rec_id: int, inp: ValidationInput):
    """Gestion des validations — le coeur du controle humain.
    Aucune publication n'est effectuee ici : seul le statut de validation change.
    'published' signifie que l'utilisateur DECLARE avoir mis en production lui-meme —
    le studio ne publie jamais. deployed_at permet de declarer la date reelle."""
    if inp.decision not in ("approved", "rejected", "pending", "published"):
        raise HTTPException(400, "decision doit etre approved|rejected|pending|published")
    stamp = datetime.now(timezone.utc).isoformat()
    if inp.decision == "published" and inp.deployed_at:
        try:
            datetime.strptime(inp.deployed_at, "%Y-%m-%d")
            stamp = inp.deployed_at + "T00:00:00+00:00"
        except ValueError:
            raise HTTPException(400, "deployed_at doit etre YYYY-MM-DD")
    conn = db()
    cur = conn.execute(
        """UPDATE recommendations SET validation_status=?, validated_at=?, validated_by=?
           WHERE id=?""",
        (inp.decision, stamp, inp.actor, rec_id))
    conn.commit()
    # synchronisation cycle de vie — chaque validation est un evenement trace
    if cur.rowcount:
        from engine.db import set_lifecycle
        lc = {'approved': 'approuvee', 'rejected': 'rejetee', 'pending': 'en_attente',
              'published': 'production_confirmee'}.get(inp.decision)
        if lc:
            ev = 'date de deploiement declaree: ' + inp.deployed_at if inp.deployed_at else None
            set_lifecycle(conn, rec_id, lc, 'validation', evidence=ev, actor=inp.actor)
    if cur.rowcount == 0:
        conn.close()
        raise HTTPException(404, "recommandation inconnue")
    row = conn.execute(
        "SELECT id, validation_status, validated_at FROM recommendations WHERE id=?", (rec_id,)).fetchone()
    conn.close()
    return {"ok": True, "recommendation": dict(row),
            "note": "validation enregistree — aucune publication automatique"}


# ---------- Pages ----------

@app.get("/api/projects/{project_id}/pages")
def pages(project_id: str):
    conn = db()
    periode = conn.execute("""
        SELECT start_date, end_date FROM gsc_stats
        WHERE project_id=? AND dimensions='query,page' AND data_nature='real'
        ORDER BY end_date DESC LIMIT 1
    """, (project_id,)).fetchone()
    if not periode:
        conn.close()
        return {"project_id": project_id, "pages": [], "data_nature": "missing"}
    data = rows(conn, """
        SELECT dimension_keys, clicks, impressions, position FROM gsc_stats
        WHERE project_id=? AND dimensions='query,page' AND data_nature='real'
          AND start_date=? AND end_date=?
    """, (project_id, periode["start_date"], periode["end_date"]))
    conn.close()
    byp: dict = {}
    for r in data:
        keys = r["dimension_keys"].split("|")
        if len(keys) < 2:
            continue
        p = keys[1]
        e = byp.setdefault(p, {"page": p, "clicks": 0, "impressions": 0, "_wpos": 0.0})
        e["clicks"] += r["clicks"] or 0
        e["impressions"] += r["impressions"] or 0
        e["_wpos"] += (r["position"] or 0) * (r["impressions"] or 0)
    out = []
    for e in byp.values():
        imps = e["impressions"]
        out.append({"page": e["page"], "clicks": e["clicks"], "impressions": imps,
                    "ctr": round(100 * e["clicks"] / imps, 2) if imps else 0,
                    "position": round(e["_wpos"] / imps, 1) if imps else None})
    out.sort(key=lambda x: -x["impressions"])
    return {"project_id": project_id, "pages": out,
            "period": {"start": periode["start_date"], "end": periode["end_date"]},
            "data_nature": "real"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8765)


# ---------- Striking distance (heuristique portee de CrawlSEO, MIT) ----------

def _expected_ctr(position: float) -> float:
    """CTR attendu par position — courbe documentee CrawlSEO (moyennes industrie,
    approximation explicite, pas une verite Google)."""
    if position <= 1: return 0.28
    if position <= 2: return 0.15
    if position <= 3: return 0.11
    if position <= 5: return 0.07
    if position <= 10: return 0.03
    if position <= 20: return 0.01
    return 0.005


@app.get("/api/projects/{project_id}/striking-distance")
def striking_distance(project_id: str):
    """Requetes positions 4-20 avec impressions >= 20 — portees de lib/seo-opportunities.ts
    (CrawlSEO, MIT) sur nos donnees reelles SQLite."""
    conn = db()
    kw = keywords(project_id, limit=200)
    conn.close()
    if not kw.get("keywords"):
        return {"project_id": project_id, "striking_distance": [], "data_nature": "missing"}
    out = []
    for k in kw["keywords"]:
        pos = k["position"]
        if pos and 4 <= pos <= 20 and k["impressions"] >= 20:
            exp = _expected_ctr(pos)
            out.append({
                "query": k["query"], "position": pos, "clicks": k["clicks"],
                "impressions": k["impressions"], "ctr_percent": k["ctr"],
                "expected_ctr_percent": round(exp * 100, 1),
                "clics_potentiels": round(k["impressions"] * exp),
                "ctr_gap": round((exp - k["ctr"] / 100) * 100, 2) if k["ctr"] / 100 < exp else 0,
            })
    out.sort(key=lambda x: -x["impressions"])
    return {"project_id": project_id, "striking_distance": out[:25],
            "period": kw.get("period"), "data_nature": "real",
            "methodology": "positions 4-20, impressions>=20, CTR attendu documente (CrawlSEO/MIT)"}




# ---------- Pilotage Devin (ACP) ----------

from .devin_bridge import manager, MISSION_TYPES


@app.get("/api/devin/mission-types")
def devin_mission_types():
    """Types de missions disponibles — definitions reelles, aucune fictive."""
    return {"types": [{"id": k, "label": v["label"], "default_mode": v["default_mode"]}
                      for k, v in MISSION_TYPES.items()],
            "modes": ["plan", "ask", "accept-edits", "smart", "bypass"],
            "mode_warning": "plan = lecture seule analyse; accept-edits = ecriture locale autorisee; "
                            "bypass = deconseille. Aucune publication externe n'est jamais automatisee."}


from . import devin_settings as ai_settings

@app.get("/api/devin/capabilities")
def devin_capabilities():
    # Passive, observed catalogue only; no ACP process on page load.
    conn=db()
    try:
        s=ai_settings.state(conn)
    finally:
        conn.close()
    model=s["preferences"]["model"]
    options=s["catalogs"].get(model or "",{}).get("options",{})
    return {**s,"models":[x["value"] for x in s["models"]],
            "model_choices":s["models"],"thought_levels":[x["value"] for x in options.get("thought_level",{}).get("choices",[])],
            "protocol_version":1,"tested":bool(s["catalogs"])}

class DevinPreferencesInput(BaseModel):
    model: str | None = None
    thought_level: str | None = None

class DevinDiscoveryInput(BaseModel):
    model: str | None = None

@app.get("/api/devin/settings")
def devin_global_settings():
    conn=db()
    try:
        return ai_settings.state(conn)
    finally:
        conn.close()

@app.put("/api/devin/settings")
def save_devin_global_settings(inp: DevinPreferencesInput):
    conn=db()
    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            return ai_settings.save(conn,inp.model_dump())
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc
    finally:
        conn.close()

@app.post("/api/devin/settings/discover")
def discover_devin_settings(inp: DevinDiscoveryInput):
    from .acp import AcpError
    try:
        return ai_settings.discover(DB_PATH,ROOT,inp.model)
    except (ValueError,AcpError,OSError) as exc:
        # Don't return raw CLI errors or local environment details.
        message=str(exc) if isinstance(exc,ValueError) else "Découverte ACP impossible : vérifier Devin et le modèle choisi"
        raise HTTPException(409,message) from exc


class StartMissionInput(BaseModel):
    project_id: str
    mission_type: str
    mode: str | None = None
    model: str | None = None
    thought_level: str | None = None
    custom_prompt: str | None = None


@app.post("/api/devin/missions")
def start_mission(inp: StartMissionInput):
    if inp.mode == "bypass":
        raise HTTPException(400, "mode bypass interdit par la politique du studio")
    try:
        run = manager.start(inp.project_id, inp.mission_type, inp.mode,
                            inp.model, inp.thought_level, inp.custom_prompt)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return {"run_id": run.run_id, "status": run.status,
            "note": "mission lancee — suivre via /api/devin/missions/{run_id}"}


_guided_launch_lock = threading.Lock()


@app.post("/api/projects/{project_id}/workplan/missions/{mission_id}/launch")
def launch_guided_analysis(project_id: str, mission_id: int):
    """Lancement explicite d'une analyse proposée, lié à sa mission et à son projet."""
    with _guided_launch_lock:
        conn = db()
        try:
            m = conn.execute("SELECT * FROM workplan_missions WHERE id=? AND project_id=?", (mission_id, project_id)).fetchone()
            if not m or m["status"] in ("terminee", "ignoree", "echouee"):
                raise HTTPException(409, "Mission indisponible")
            links = json.loads(m["links_json"] or "{}")
            kind = links.get("devin_mission_type")
            if kind not in ("analyse_concurrentielle", "decouverte_mots_cles", "opportunites", "analyse_impact"):
                raise HTTPException(400, "Cette mission ne possède pas d'analyse Devin guidée")
            previous = links.get("run_id")
            if previous:
                saved = conn.execute("SELECT status FROM devin_runs WHERE run_id=? AND project_id=?", (previous, project_id)).fetchone()
                if saved and saved[0] not in ("failed", "error", "cancelled", "interrupted"):
                    return {"run_id": previous, "status": saved[0], "reused": True}
            # Ne pas emprunter une autre analyse, ni en démarrer une seconde en parallèle.
            if any(r.project_id == project_id and r.mission_type == kind
                   and r.status in ("starting", "running", "awaiting_permission")
                   for r in list(manager.runs.values())):
                raise HTTPException(409, "Une analyse du même type est déjà en cours dans Devin")
            try:
                run = manager.start(project_id, kind, MISSION_TYPES[kind]["default_mode"], None, None, None)
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc
            links["run_id"] = run.run_id
            conn.execute("UPDATE workplan_missions SET links_json=?, status='en_cours', updated_at=? WHERE id=? AND project_id=?",
                         (json.dumps(links, ensure_ascii=False), datetime.now(timezone.utc).isoformat(), mission_id, project_id))
            conn.commit()
            return {"run_id": run.run_id, "status": run.status}
        finally:
            conn.close()


@app.get("/api/devin/missions")
def list_devin_missions(project_id: str | None = None):
    active = [r.to_dict(events_since=max(0, len(r.events) - 3))
              for r in list(manager.runs.values()) if r.status in ("starting", "running", "awaiting_permission")
              and (project_id is None or r.project_id == project_id)]
    return {"active": active, "history": manager.history(project_id)}


@app.get("/api/projects/{project_id}/devin-runs")
def list_devin_runs(project_id: str):
    """Liste les missions Devin ACP avec tokens, duree, liens implementations."""
    from dashboard.backend.devin_bridge import MISSION_TYPES
    conn = db()
    data = rows(conn, """
        SELECT run_id, mission_type, status, mode, started_at, ended_at, usage_json, error
        FROM devin_runs WHERE project_id=? ORDER BY started_at DESC LIMIT 50
    """, (project_id,))
    impls = rows(conn, "SELECT id, run_id, branch FROM implementations WHERE project_id=?", (project_id,))
    for r in data:
        r.update(ai_settings.evidence(conn,"marketing",r["run_id"]))
    conn.close()
    impl_by_run = {i["run_id"]: i for i in impls}
    for r in data:
        usage = json.loads(r.pop("usage_json") or "{}")
        r["tokens_input"] = usage.get("input_tokens") or usage.get("inputTokens")
        r["tokens_output"] = usage.get("output_tokens") or usage.get("outputTokens")
        mt = MISSION_TYPES.get(r["mission_type"], {})
        r["label"] = mt.get("label", r["mission_type"])
        r["implementation"] = impl_by_run.get(r["run_id"])
        if r.get("ended_at") and r.get("started_at"):
            try:
                dur = (datetime.fromisoformat(r["ended_at"]) - datetime.fromisoformat(r["started_at"])).total_seconds()
                r["duration_s"] = int(dur)
            except (ValueError, TypeError):
                pass
    return {"runs": data, "data_nature": "real"}


@app.get("/api/devin/missions/{run_id}")
def get_devin_mission(run_id: str, project_id: str, events_since: int = 0):
    run = manager.get(run_id)
    if run:
        if run.project_id != project_id:
            raise HTTPException(404, "mission inconnue pour ce projet")
        return run.to_dict(events_since=events_since)
    conn = db()
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM devin_runs WHERE run_id=? AND project_id=?", (run_id, project_id)).fetchone()
    config = ai_settings.evidence(conn,"marketing",run_id) if row else {}
    conn.close()
    if not row:
        raise HTTPException(404, "mission inconnue")
    import json as jsonlib
    d = dict(row)
    d.update(config)
    d["events"] = jsonlib.loads(d.pop("events_json") or "[]")
    d["usage"] = jsonlib.loads(d.pop("usage_json") or "{}")
    d["pending_permission"] = None
    d["label"] = d["mission_type"]
    return d


@app.post("/api/devin/missions/{run_id}/cancel")
def cancel_mission(run_id: str, project_id: str):
    run = manager.get(run_id)
    if run and run.project_id == project_id and manager.cancel(run_id):
        return {"ok": True, "note": "annulation demandee — stopReason cancelled attendu"}
    raise HTTPException(404, "mission introuvable ou deja terminee")


class PermissionAnswer(BaseModel):
    option_id: str


@app.post("/api/devin/missions/{run_id}/permission")
def answer_permission(run_id: str, inp: PermissionAnswer, project_id: str):
    run = manager.get(run_id)
    if run and run.project_id == project_id and manager.answer_permission(run_id, inp.option_id):
        return {"ok": True}
    raise HTTPException(404, "aucune permission en attente pour cette mission")


# ---------- Module Influenceurs (recherche YouTube + messagerie manuelle) ----------
from dashboard.backend.influencer import register_influencer_routes
from dashboard.backend.influencer_crm_api import register_influencer_crm_routes

register_influencer_crm_routes(app)
register_influencer_routes(app)


# ---------- Service statique du build React (production locale) ----------

from fastapi.staticfiles import StaticFiles


class NoCacheStaticFiles(StaticFiles):
    """index.html et assets servis sans cache navigateur — sinon l'utilisateur
    voit une version perimee de l'interface apres chaque mise a jour."""
    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        resp.headers["Cache-Control"] = "no-cache, must-revalidate"
        return resp


DIST = ROOT / "dashboard" / "frontend" / "dist"
if DIST.exists():
    app.mount("/", NoCacheStaticFiles(directory=str(DIST), html=True), name="static")
