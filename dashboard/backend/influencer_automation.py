"""Automatisations configurables du CRM Influenceurs.

Ces fonctions préparent des analyses/brouillons Devin uniquement si l'option de
la marque est activée. Elles ne créent aucun envoi et restent volontairement
limitées pour éviter les consommations triviales ou répétées.
"""
from __future__ import annotations

from engine.db import connect
from engine.influencer_crm import get_followup_settings, scan_followups

from .influencer_context import build_mission_context
from .influencer_devin import influencer_devin_manager


def _start_if_possible(conn, project_id: str, mission_type: str, influencer_id: int, conversation_id=None, objective=""):
    try:
        duplicate = influencer_devin_manager.active_duplicate(project_id, mission_type, influencer_id, conversation_id)
        if duplicate:
            return {"started": False, "reason": "mission active déjà présente", "mission_id": duplicate.mission_id}
        context = build_mission_context(conn, project_id, mission_type, influencer_id, conversation_id)
        run = influencer_devin_manager.start(project_id, mission_type, context, influencer_id, conversation_id, objective)
        return {"started": True, "mission_id": run.mission_id}
    except Exception as exc:
        return {"started": False, "reason": str(exc)[:300]}


def maybe_auto_analyze_contact(conn, project_id: str, influencer_id: int) -> dict:
    settings = get_followup_settings(conn, project_id)
    if not settings.get("ai_enabled") or not settings.get("auto_analyze_contacts"):
        return {"started": False, "reason": "automatisation désactivée"}
    existing = conn.execute(
        "SELECT 1 FROM influencer_ai_results WHERE project_id=? AND influencer_id=? AND result_type='influencer_analysis' AND is_current=1",
        (project_id, influencer_id),
    ).fetchone()
    if existing:
        return {"started": False, "reason": "analyse déjà en cache"}
    return _start_if_possible(conn, project_id, "influencer_analysis", influencer_id, objective="analyse automatique à l'ajout du contact")


def process_reply_automations(conn, project_id: str, limit: int = 2) -> dict:
    settings = get_followup_settings(conn, project_id)
    if not settings.get("ai_enabled") or not settings.get("auto_analyze_replies"):
        return {"started": 0, "reason": "automatisation désactivée"}
    rows = conn.execute(
        """SELECT c.id cid,c.influencer_id,m.received_at,
                  (SELECT MAX(r.created_at) FROM influencer_ai_results r WHERE r.conversation_id=c.id AND r.result_type='influencer_reply_analysis') analyzed_at
        FROM influencer_conversations c
        JOIN influencer_messages m ON m.conversation_id=c.id AND m.direction='inbound'
        WHERE c.project_id=? AND c.do_not_contact=0
        GROUP BY c.id HAVING analyzed_at IS NULL OR analyzed_at < MAX(m.received_at)
        ORDER BY MAX(m.received_at) DESC LIMIT ?""",
        (project_id, limit),
    ).fetchall()
    started = 0
    for row in rows:
        if row["influencer_id"] and _start_if_possible(conn, project_id, "influencer_reply_analysis", row["influencer_id"], row["cid"], "analyse automatique de la nouvelle réponse").get("started"):
            started += 1
    return {"started": started, "candidates": len(rows)}


def process_followup_automations(conn, project_id: str, limit: int = 2) -> dict:
    settings = get_followup_settings(conn, project_id)
    scan = scan_followups(conn, project_id)
    if not settings.get("ai_enabled") or not settings.get("auto_prepare_followups"):
        return {"scan": scan, "started": 0, "reason": "préparation automatique désactivée"}
    rows = conn.execute(
        """SELECT c.id cid,c.influencer_id FROM influencer_conversations c
        WHERE c.project_id=? AND c.crm_status='followup_due' AND c.do_not_contact=0 AND c.sync_suspended=0
        AND NOT EXISTS (SELECT 1 FROM influencer_ai_results r WHERE r.conversation_id=c.id AND r.result_type='influencer_followup' AND r.is_current=1)
        AND NOT EXISTS (SELECT 1 FROM influencer_messages m WHERE m.conversation_id=c.id AND m.direction='inbound' AND m.received_at>COALESCE(c.last_outbound_at,''))
        LIMIT ?""",
        (project_id, limit),
    ).fetchall()
    started = 0
    for row in rows:
        if row["influencer_id"] and _start_if_possible(conn, project_id, "influencer_followup", row["influencer_id"], row["cid"], "préparation automatique d'une relance à valider").get("started"):
            started += 1
    return {"scan": scan, "started": started, "candidates": len(rows)}


def process_periodic_automations() -> dict:
    """Scan déterministe + automatisations opt-in. Aucune action si IA désactivée."""
    conn = connect()
    out = {}
    try:
        projects = [r["project_id"] for r in conn.execute("SELECT project_id FROM projects WHERE active=1").fetchall()]
        scan_followups(conn)
        for project_id in projects:
            out[project_id] = {
                "replies": process_reply_automations(conn, project_id),
                "followups": process_followup_automations(conn, project_id),
            }
        return out
    except Exception as exc:
        return {"error": str(exc)[:500]}
    finally:
        conn.close()
