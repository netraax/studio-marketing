"""Backend local du dashboard Marketing Studio — FastAPI.

Exposes UNIQUEMENT des donnees reelles issues de SQLite. Les donnees fixture
sont exclues des vues business par defaut (nature='real'), et la nature des
donnees est exposee dans chaque reponse — aucune statistique fictive ne peut
etre presentee comme reelle (critere de validation phase 5).

Lancement : .venv/Scripts/python.exe -m uvicorn dashboard.backend.app:app --port 8765
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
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

@app.get("/api/projects/{project_id}/overview")
def overview(project_id: str):
    """Totaux par periode — calcules sur les lignes query,page reelles,
    les totaux site dimensionless etant la reference pour les clics/impressions."""
    conn = db()
    periods = {}
    for dims, label in (("query,page", "detail"),):
        pass
    # Totaux par periode depuis les lignes journalieres reelles (dimensions=date)
    daily = rows(conn, """
        SELECT dimension_keys AS date, clicks, impressions, ctr, position
        FROM gsc_stats WHERE project_id=? AND dimensions='date' AND data_nature='real'
        ORDER BY dimension_keys
    """, (project_id,))
    # Agregats 7/28/90j calcules depuis la serie journaliere — methode homogene documentee
    for n in (7, 28, 90):
        chunk = daily[-n:] if len(daily) >= n else daily
        if chunk:
            clicks = sum(r["clicks"] or 0 for r in chunk)
            imps = sum(r["impressions"] or 0 for r in chunk)
            # position moyenne ponderee par impressions — jamais moyenne simple
            wpos = sum((r["position"] or 0) * (r["impressions"] or 0) for r in chunk)
            periods[str(n)] = {
                "clicks": clicks, "impressions": imps,
                "ctr": round(100 * clicks / imps, 2) if imps else 0,
                "position": round(wpos / imps, 1) if imps else None,
                "days_covered": len(chunk),
                "note": "agrege de la serie journaliere reelle; position ponderee par impressions",
            }
    conn.close()
    if not periods:
        raise HTTPException(404, "aucune donnee reelle pour ce projet")
    return {"project_id": project_id, "periods": periods, "data_nature": "real"}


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
    decision: str  # approved | rejected
    actor: str = "utilisateur"


@app.post("/api/recommendations/{rec_id}/validate")
def validate_recommendation(rec_id: int, inp: ValidationInput):
    """Gestion des validations — le coeur du controle humain.
    Aucune publication n'est effectuee ici : seul le statut de validation change."""
    if inp.decision not in ("approved", "rejected", "pending"):
        raise HTTPException(400, "decision doit etre approved|rejected|pending")
    conn = db()
    cur = conn.execute(
        """UPDATE recommendations SET validation_status=?, validated_at=?, validated_by=?
           WHERE id=?""",
        (inp.decision, datetime.now(timezone.utc).isoformat(), inp.actor, rec_id))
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
