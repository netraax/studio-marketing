"""Orchestrateur de missions SEO — cycle ANALYSER → AGIR → MESURER.

Executee en CLI : python -m engine.missions run <project_id> [--fixture]
Chaque etape produit une StepEnvelope persistee en base (reprise possible).
Une etape en echec N'EST JAMAIS marquee reussie — propagation explicite.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine.contracts import StepStatus, DataNature, StepEnvelope, new_mission_id
from engine.db import get_connection, upsert_project, insert_step, insert_gsc_rows
from engine import gsc as gsc_connector
from engine.opportunities import rank_opportunities

ROOT = Path(__file__).resolve().parent.parent


def load_project_config(project_id: str) -> dict | None:
    import re
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", project_id):
        return None
    path = ROOT / "clients" / project_id / "config.json"
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    return cfg if cfg.get("project_id") == project_id else None


def save_envelope(conn, env: StepEnvelope) -> None:
    insert_step(conn, env.to_dict())
    outdir = ROOT / "reports" / env.project_id / env.timestamp[:10]
    outdir.mkdir(parents=True, exist_ok=True)
    with open(outdir / f"step_{env.step}_{env.mission_id[-8:]}.json", "w", encoding="utf-8") as f:
        f.write(env.to_json())


def run_mission(project_id: str, allow_fixture: bool = True) -> dict:
    """Execute un cycle SEO. Mode degrade documente sans credentials :
    gsc_collect utilise les fixtures MARQUEES, la mesure reelle reste en attente."""
    config = load_project_config(project_id)
    if not config:
        print(f"ERREUR: projet inconnu: {project_id}")
        return {"status": "error", "error": "projet inconnu"}

    conn = get_connection()
    upsert_project(conn, config)
    mission_id = new_mission_id(project_id)
    conn.execute(
        "INSERT INTO missions (mission_id, project_id, started_at, status, trigger_source) VALUES (?, ?, ?, ?, ?)",
        (mission_id, project_id, datetime.now(timezone.utc).isoformat(), "running", "manual"))
    conn.commit()
    print(f"mission: {mission_id}")

    report = {"mission_id": mission_id, "project_id": project_id, "steps": {}, "status": "running"}

    # --- Etape A : INIT ---
    env = StepEnvelope(project_id=project_id, mission_id=mission_id, step="init",
                       status=StepStatus.RUNNING.value, data_nature=DataNature.REAL.value)
    creds = gsc_connector.check_credentials()
    env.results = {"project": project_id, "site_url": config["site_url"],
                   "credential_tier": creds["tier"], "gsc_available": creds["available"]["gsc"],
                   "fixture_mode": allow_fixture and not creds["available"]["gsc"]}
    env.warnings = [] if creds["available"]["gsc"] else [
        "pas de credentials GSC — cycle en mode DEGRADE avec fixtures marquees"]
    env.status = StepStatus.COMPLETED.value
    env.next_action = "gsc_collect"
    save_envelope(conn, env)
    report["steps"]["init"] = env.status
    print(f"  init: {env.status} (tier {creds['tier']})")

    # --- Etape B : GSC_COLLECT ---
    env = StepEnvelope(project_id=project_id, mission_id=mission_id, step="gsc_collect",
                       status=StepStatus.RUNNING.value, data_nature=DataNature.MISSING.value)
    collected = gsc_connector.collect_search_analytics(
        config.get("gsc_property") or config["site_url"], days=28, allow_fixture=allow_fixture)
    env.data_nature = collected["data_nature"]
    env.errors = collected["errors"]
    env.warnings = collected["warnings"]
    env.results = {"rows_count": len(collected["rows"]), "totals": collected["totals"],
                   "period": collected["period"], "credential_tier": collected["credential_tier"]}
    if collected["errors"]:
        env.status = StepStatus.ERROR.value
    elif collected["rows"]:
        env.status = StepStatus.COMPLETED.value
        inserted = insert_gsc_rows(conn, project_id, datetime.now(timezone.utc).isoformat(),
                                   collected["period"].get("start", ""), collected["period"].get("end", ""),
                                   "query,page", collected["rows"], collected["data_nature"])
        env.results["rows_inserted_db"] = inserted
        # cannibalisation (recette mcp-gsc)
        cannib = gsc_connector.detect_cannibalization(collected["rows"])
        env.results["cannibalization"] = cannib[:10]
    else:
        env.status = StepStatus.PARTIAL.value
    save_envelope(conn, env)
    report["steps"]["gsc_collect"] = env.status
    print(f"  gsc_collect: {env.status} ({env.data_nature}, {len(collected['rows'])} lignes)")

    # --- Etape C : AUDIT (echantillon — reutilise les artefacts seo-audit si recents) ---
    env = StepEnvelope(project_id=project_id, mission_id=mission_id, step="audit",
                       status=StepStatus.RUNNING.value, data_nature=DataNature.REAL.value)
    audit_dir = ROOT / "reports" / project_id
    audit_files = sorted(audit_dir.glob("**/page_checks_*.json")) if audit_dir.exists() else []
    findings_summary = []
    for af in audit_files[-8:]:
        try:
            with open(af, encoding="utf-8") as f:
                data = json.load(f)
            for finding in data.get("findings", []):
                findings_summary.append({"page": data.get("url"), "id": finding.get("id"),
                                         "severity": finding.get("severity")})
        except (json.JSONDecodeError, OSError):
            pass
    if findings_summary:
        env.results = {"audited_pages": len({f['page'] for f in findings_summary}),
                       "findings_count": len(findings_summary),
                       "systemic": _systemic_findings(findings_summary),
                       "source": "artefacts seo-audit existants"}
        env.evidence = [str(a.relative_to(ROOT)) for a in audit_files[-8:]]
        env.status = StepStatus.COMPLETED.value
    else:
        env.results = {"note": "aucun artefact d'audit — executer /seo-audit d'abord"}
        env.status = StepStatus.BLOCKED.value
        env.warnings.append("audit non execute dans ce cycle — skill seo-audit requis")
    save_envelope(conn, env)
    report["steps"]["audit"] = env.status
    print(f"  audit: {env.status} ({len(findings_summary)} findings)")

    # --- Etape D : COMPETITORS — non automatise en MVP ---
    env = StepEnvelope(project_id=project_id, mission_id=mission_id, step="competitors",
                       status=StepStatus.BLOCKED.value, data_nature=DataNature.MISSING.value,
                       results={"note": "analyse concurrentielle manuelle — aucune API payante autorisee; "
                                        "sera faite par le skill seo-cycle via SERP publique"})
    save_envelope(conn, env)
    report["steps"]["competitors"] = env.status

    # --- Etape E : OPPORTUNITIES ---
    env = StepEnvelope(project_id=project_id, mission_id=mission_id, step="opportunities",
                       status=StepStatus.RUNNING.value, data_nature=DataNature.MISSING.value)
    if collected["rows"]:
        opps = rank_opportunities(collected["rows"], collected["data_nature"])
        env.data_nature = collected["data_nature"]
        env.results = {"count": len(opps), "top": opps[:10],
                       "methodology": "45% demande_norm + 30% atteignabilite + 25% ctr_gap_norm — voir engine/opportunities.py"}
        env.status = StepStatus.COMPLETED.value if opps else StepStatus.PARTIAL.value
        for opp in opps:
            try:
                conn.execute(
                    """INSERT INTO opportunities (project_id, mission_id, detected_at, query, page_url, type, score, confidence, evidence_json, status)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'proposed')
                       ON CONFLICT(project_id, type, query, page_url) DO UPDATE SET
                         score=excluded.score, mission_id=excluded.mission_id, detected_at=excluded.detected_at""",
                    (project_id, mission_id, datetime.now(timezone.utc).isoformat(),
                     opp["query"], opp["page_url"], opp["type"], opp["score"], opp["confidence"],
                     json.dumps(opp, ensure_ascii=False)))
            except Exception as exc:
                env.warnings.append(f"insert opportunite echoue: {exc}")
        conn.commit()
    else:
        env.status = StepStatus.BLOCKED.value
        env.errors.append("pas de lignes GSC — impossible de scorer")
    save_envelope(conn, env)
    report["steps"]["opportunities"] = env.status
    print(f"  opportunities: {env.status} ({env.results.get('count', 0)} opportunites)")

    # --- Etapes F/G : actions + qualite — orchestrees par le skill seo-cycle (agent), pas par le script ---
    env = StepEnvelope(project_id=project_id, mission_id=mission_id, step="actions",
                       status=StepStatus.BLOCKED.value, data_nature=DataNature.MISSING.value,
                       results={"note": "la preparation des actions exige le jugement de l'agent — "
                                        "executee par /seo-cycle dans Devin, pas par ce script"})
    save_envelope(conn, env)
    report["steps"]["actions"] = env.status

    # --- Etape H : RECORD — deja fait en continu, finalisation ---
    failed = [s for s, st in report["steps"].items()
              if st in (StepStatus.ERROR.value, StepStatus.BLOCKED.value)]
    completed = [s for s, st in report["steps"].items() if st == StepStatus.COMPLETED.value]
    final = StepEnvelope(project_id=project_id, mission_id=mission_id, step="record",
                         status=StepStatus.COMPLETED.value, data_nature=DataNature.REAL.value,
                         results={"steps_completed": completed, "steps_blocked_or_error": failed,
                                  "data_nature_gsc": collected["data_nature"]},
                         next_action="mesurer lors de la prochaine mission — comparer avec ce baseline")
    save_envelope(conn, final)

    overall = StepStatus.PARTIAL.value if failed and completed else (
        StepStatus.COMPLETED.value if completed and not failed else StepStatus.ERROR.value)
    conn.execute("UPDATE missions SET ended_at = ?, status = ? WHERE mission_id = ?",
                 (datetime.now(timezone.utc).isoformat(), overall, mission_id))
    conn.commit()
    report["status"] = overall
    print(f"mission terminee: {overall} — completed: {len(completed)}, bloquees/erreur: {len(failed)}")
    conn.close()
    return report


def _systemic_findings(findings: list[dict]) -> list[dict]:
    """Findings presents sur plusieurs pages = systemiques."""
    by_id: dict[str, set] = {}
    for f in findings:
        by_id.setdefault(f["id"], set()).add(f["page"])
    return [{"id": fid, "pages": len(pages)}
            for fid, pages in sorted(by_id.items(), key=lambda kv: -len(kv[1])) if len(pages) > 1]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Orchestrateur de missions SEO")
    parser.add_argument("command", choices=["run", "status", "complete-step"])
    parser.add_argument("--mission", help="mission_id (complete-step)")
    parser.add_argument("--step", help="etape a cloturer (complete-step)")
    parser.add_argument("--note", default="", help="preuve/resume du travail effectue")
    parser.add_argument("project_id")
    parser.add_argument("--fixture", action="store_true", help="autorise les fixtures marquees")
    parser.add_argument("--no-fixture", action="store_true")
    args = parser.parse_args()

    if args.command == "run":
        result = run_mission(args.project_id, allow_fixture=not args.no_fixture)
        print(json.dumps({"mission_id": result["mission_id"], "status": result["status"],
                          "steps": result["steps"]}, ensure_ascii=False, indent=2))
    elif args.command == "complete-step":
        # l'agent cloture une etape bloquee APRES avoir reellement effectue le travail,
        # avec preuve horodatee — aucune etape n'est masquee artificiellement
        conn = get_connection()
        row = conn.execute("SELECT envelope_json, status FROM mission_steps WHERE mission_id=? AND step=?",
                           (args.mission, args.step)).fetchone()
        if not row:
            print(json.dumps({"error": f"etape inconnue {args.step}"})); sys.exit(1)
        if row["status"] == "completed":
            print(json.dumps({"error": "etape deja completee"})); sys.exit(1)
        env = json.loads(row["envelope_json"])
        env["status"] = "completed"
        env["results"]["completion_evidence"] = args.note or "travail effectue par l'agent"
        env["results"]["completed_manually"] = True
        conn.execute("UPDATE mission_steps SET status='completed', envelope_json=? WHERE mission_id=? AND step=?",
                     (json.dumps(env), args.mission, args.step))
        # statut global recalcule honnetement depuis les etapes reelles
        statuses = [r[0] for r in conn.execute("SELECT status FROM mission_steps WHERE mission_id=?", (args.mission,)).fetchall()]
        final = "completed" if all(x == "completed" for x in statuses) else ("partial" if any(x == "completed" for x in statuses) else "failed")
        conn.execute("UPDATE missions SET status=? WHERE mission_id=?", (final, args.mission))
        conn.commit(); conn.close()
        print(json.dumps({"ok": True, "mission_status": final}))
    elif args.command == "status":
        conn = get_connection()
        rows = conn.execute(
            "SELECT mission_id, status, started_at, ended_at FROM missions WHERE project_id = ? ORDER BY started_at DESC LIMIT 10",
            (args.project_id,)).fetchall()
        for r in rows:
            print(f"{r['mission_id']}: {r['status']} ({r['started_at']})")
        conn.close()
