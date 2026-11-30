"""Backend local du dashboard Marketing Studio — FastAPI.

Exposes UNIQUEMENT des donnees reelles issues de SQLite. Les donnees fixture
sont exclues des vues business par defaut (nature='real'), et la nature des
donnees est exposee dans chaque reponse — aucune statistique fictive ne peut
etre presentee comme reelle (critere de validation phase 5).

Lancement : .venv/Scripts/python.exe -m uvicorn dashboard.backend.app:app --port 8765
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone, date as dt_date, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent.parent
DB_PATH = ROOT / "storage" / "marketing-studio.db"

app = FastAPI(
    title="Marketing Studio — Backend local",
    description="Donnees reelles GSC/missions/validations. Aucune donnee fictive.",
    version="1.0.0",
)

# CORS restreint au dev local React
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


def db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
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
    daily = rows(conn, """
        SELECT dimension_keys AS date, clicks, impressions, ctr, position
        FROM gsc_stats WHERE project_id=? AND dimensions='date' AND data_nature='real'
        ORDER BY dimension_keys
    """, (project_id,))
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


# ---------- Opportunites ----------

@app.get("/api/projects/{project_id}/opportunities")
def opportunities(project_id: str):
    conn = db()
    data = rows(conn, """
        SELECT id, query, page_url, type, score, confidence, status, detected_at
        FROM opportunities WHERE project_id=? ORDER BY score DESC
    """, (project_id,))
    conn.close()
    return {"project_id": project_id, "opportunities": data, "data_nature": "real",
            "methodology": "45% demande + 30% atteignabilite + 25% ctr_gap — engine/opportunities.py"}


# ---------- Recommandations / validations ----------

@app.get("/api/projects/{project_id}/recommendations")
def recommendations(project_id: str, status: str | None = None):
    conn = db()
    q = """SELECT id, action_type, title, detail, priority, validation_status, created_at, validated_at
           FROM recommendations WHERE project_id=?"""
    params: list = [project_id]
    if status:
        q += " AND validation_status=?"
        params.append(status)
    q += " ORDER BY CASE priority WHEN 'haute' THEN 0 WHEN 'moyenne' THEN 1 ELSE 2 END, id"
    data = rows(conn, q, tuple(params))
    conn.close()
    return {"project_id": project_id, "recommendations": data, "data_nature": "real"}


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


@app.get("/api/devin/capabilities")
def devin_capabilities():
    """Capacites verifiees reellement par handshake ACP le 2026-12-01."""
    import os
    cli = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Devin\resources\app\extensions\windsurf\devin\bin\devin.exe")
    return {
        "cli_found": os.path.exists(cli),
        "cli_path_detected": cli if os.path.exists(cli) else None,
        "protocol_version": 1,
        "tested": True,
        "evidence": "handshake reel 2026-12-01: initialize+session/new+prompt+streaming+usage verifies",
        "models": ["adaptive", "swe-2-1-medium", "swe-2-high", "swe-2-flash-medium",
                   "claude-fable-5-2-medium", "claude-opus-5-5-medium",
                   "gpt-6-2-astra-medium", "gpt-6-astra-medium"],
        "thought_levels": ["medium", "high", "max"],
    }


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


@app.get("/api/devin/missions")
def list_devin_missions(project_id: str | None = None):
    active = [r.to_dict(events_since=max(0, len(r.events) - 3))
              for r in manager.runs.values() if r.status in ("starting", "running", "awaiting_permission")]
    return {"active": active, "history": manager.history(project_id)}


@app.get("/api/devin/missions/{run_id}")
def get_devin_mission(run_id: str, events_since: int = 0):
    run = manager.get(run_id)
    if run:
        return run.to_dict(events_since=events_since)
    conn = db()
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM devin_runs WHERE run_id=?", (run_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(404, "mission inconnue")
    import json as jsonlib
    d = dict(row)
    d["events"] = jsonlib.loads(d.pop("events_json") or "[]")
    d["usage"] = jsonlib.loads(d.pop("usage_json") or "{}")
    d["pending_permission"] = None
    d["label"] = d["mission_type"]
    return d


@app.post("/api/devin/missions/{run_id}/cancel")
def cancel_mission(run_id: str):
    if manager.cancel(run_id):
        return {"ok": True, "note": "annulation demandee — stopReason cancelled attendu"}
    raise HTTPException(404, "mission introuvable ou deja terminee")


class PermissionAnswer(BaseModel):
    option_id: str


@app.post("/api/devin/missions/{run_id}/permission")
def answer_permission(run_id: str, inp: PermissionAnswer):
    if manager.answer_permission(run_id, inp.option_id):
        return {"ok": True}
    raise HTTPException(404, "aucune permission en attente pour cette mission")


# ---------- Service statique du build React (production locale) ----------

from fastapi.staticfiles import StaticFiles

DIST = ROOT / "dashboard" / "frontend" / "dist"
if DIST.exists():
    app.mount("/", StaticFiles(directory=str(DIST), html=True), name="static")
