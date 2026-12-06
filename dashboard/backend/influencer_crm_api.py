"""API CRM Influenceurs — contacts commerciaux, suivi, assistant Devin et statistiques."""
import json
import sqlite3
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel

from engine.db import connect
from engine.influencer_crm import (CONTACT_STATUSES, add_contact, audit_send, get_followup_settings,
                                   save_followup_settings, scan_followups, upsert_action, utcnow,
                                   validate_draft)
from engine.influencer_store import decode_json_fields, record_event
from engine.influencer_youtube import valid_email

from .influencer_context import build_mission_context
from .influencer_devin import influencer_devin_manager, MISSION_SPECS
from .influencer_sync import scheduler


def rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def row(conn, sql, params=()):
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None


def decode_payload(item: dict, key="structured_json"):
    if key in item:
        try:
            item["structured"] = json.loads(item.pop(key) or "{}")
        except Exception:
            item["structured"] = {}
    return item


def require_project_row(conn, project_id: str):
    if not row(conn, "SELECT project_id FROM projects WHERE project_id=?", (project_id,)):
        raise HTTPException(404, "marque inconnue")


def register_influencer_crm_routes(app):
    # ---------- Contacts commerciaux ----------
    class ContactAddIn(BaseModel):
        influencer_ids: list[int]
        source: str = "manual"

    @app.post("/api/influencers/crm/contacts")
    def add_contacts(inp: ContactAddIn, project_id: str):
        if not inp.influencer_ids:
            raise HTTPException(400, "aucun influenceur sélectionné")
        conn = connect()
        try:
            require_project_row(conn, project_id)
            out, errors = [], []
            for iid in sorted(set(inp.influencer_ids)):
                try:
                    out.append(add_contact(conn, project_id, iid, inp.source))
                except KeyError:
                    errors.append(f"influenceur #{iid} inconnu pour cette marque")
            conn.commit()
            automations = []
            try:
                from dashboard.backend.influencer_automation import maybe_auto_analyze_contact
                for item in out:
                    if not item.get("already_contact"):
                        automations.append({"influencer_id": item["influencer_id"], **maybe_auto_analyze_contact(conn, project_id, item["influencer_id"])})
            except Exception as exc:
                automations.append({"started": False, "reason": f"automatisation indisponible: {exc}"})
            return {"ok": not errors, "items": out, "errors": errors, "added": len(out), "automations": automations}
        finally:
            conn.close()

    def box_condition(box: str) -> str:
        return {
            "to_contact": "a.crm_status='contact_pending'",
            "waiting": "a.crm_status IN ('contacted','waiting_reply')",
            "replies": "a.crm_status='replied'",
            "followup": "a.crm_status='followup_due'",
            "discussion": "a.crm_status='in_discussion'",
            "partnership": "a.crm_status='partnership'",
            "refused": "a.crm_status='refused'",
            "archived": "(a.archived=1 OR a.crm_status='archived')",
        }.get(box, "1=1")

    @app.get("/api/influencers/crm/contacts")
    def list_contacts(project_id: str, box: str = "all", q: str = "", limit: int = 100):
        conn = connect()
        try:
            base = "FROM influencer_brand_associations a JOIN influencers i ON i.id=a.influencer_id WHERE a.project_id=? AND a.is_contact=1"
            counts = {}
            for key in ("all", "to_contact", "drafts", "waiting", "replies", "followup", "discussion", "partnership", "refused", "archived"):
                cond = "1=1" if key == "all" else box_condition(key)
                if key == "drafts":
                    cond = "EXISTS (SELECT 1 FROM influencer_conversations c JOIN influencer_messages m ON m.conversation_id=c.id WHERE c.project_id=a.project_id AND c.influencer_id=a.influencer_id AND m.kind='draft')"
                counts[key] = conn.execute(f"SELECT COUNT(*) c {base} AND {cond}", (project_id,)).fetchone()["c"]
            cond = "1=1" if box in ("all", "") else box_condition(box)
            if box == "drafts":
                cond = "EXISTS (SELECT 1 FROM influencer_conversations c JOIN influencer_messages m ON m.conversation_id=c.id WHERE c.project_id=a.project_id AND c.influencer_id=a.influencer_id AND m.kind='draft')"
            params: list[Any] = [project_id]
            if q:
                cond += " AND (i.channel_name LIKE ? OR i.handle LIKE ?)"
                params += [f"%{q}%", f"%{q}%"]
            items = rows(conn, f"""SELECT i.id,i.channel_name,i.handle,i.avatar_url,i.language,i.language_confidence,i.country,i.subscribers_text,
                a.crm_status,a.prospect_status,a.contact_missing_info,a.next_action_at,a.next_action_type,a.notes,a.last_contacted_at,a.last_response_at,a.updated_at,
                (SELECT e.email FROM influencer_emails e WHERE e.influencer_id=i.id AND e.syntax_valid=1 AND COALESCE(e.status,'found')!='invalid' ORDER BY e.is_primary DESC,e.last_seen_at DESC LIMIT 1) primary_email,
                (SELECT COUNT(*) FROM influencer_conversations c JOIN influencer_messages m ON m.conversation_id=c.id WHERE c.project_id=a.project_id AND c.influencer_id=a.influencer_id AND m.kind='draft') draft_count,
                (SELECT COALESCE(SUM(c.unread_count),0) FROM influencer_conversations c WHERE c.project_id=a.project_id AND c.influencer_id=a.influencer_id) unread_count,
                (SELECT COUNT(*) FROM influencer_actions x WHERE x.project_id=a.project_id AND x.influencer_id=a.influencer_id AND x.status='open') open_actions,
                (SELECT COALESCE(MAX(c.last_message_at),a.updated_at) FROM influencer_conversations c WHERE c.project_id=a.project_id AND c.influencer_id=a.influencer_id) last_activity
                {base} AND {cond} ORDER BY COALESCE(a.next_action_at,'9999'),last_activity DESC LIMIT ?""", (*params, min(limit, 200)))
            return {"items": items, "counts": counts, "box": box, "data_nature": "real"}
        finally:
            conn.close()

    @app.get("/api/influencers/crm/contacts/{iid}")
    def contact_dossier(iid: int, project_id: str):
        conn = connect()
        try:
            d = row(conn, """SELECT i.*,a.relevance_score,a.relevance_reasons_json,a.themes_json,a.notes,a.prospect_status,a.crm_status,
                a.is_contact,a.contact_created_at,a.contact_missing_info,a.followup_enabled,a.next_action_at,a.next_action_type,a.last_contacted_at,a.last_response_at
                FROM influencer_brand_associations a JOIN influencers i ON i.id=a.influencer_id WHERE i.id=? AND a.project_id=?""", (iid, project_id))
            if not d:
                raise HTTPException(404, "contact inconnu pour cette marque")
            d = decode_json_fields(d)
            d["emails"] = rows(conn, "SELECT * FROM influencer_emails WHERE influencer_id=? ORDER BY is_primary DESC,last_seen_at DESC", (iid,))
            d["videos"] = rows(conn, "SELECT * FROM influencer_videos WHERE influencer_id=? ORDER BY COALESCE(published_at,'') DESC,view_count DESC LIMIT 12", (iid,))
            convs = rows(conn, """SELECT c.*,a.label account_label,a.email_address account_email FROM influencer_conversations c
                JOIN influencer_email_accounts a ON a.id=c.email_account_id WHERE c.influencer_id=? AND c.project_id=? ORDER BY COALESCE(c.last_message_at,c.created_at) DESC""", (iid, project_id))
            for conv in convs:
                conv["messages"] = rows(conn, "SELECT * FROM influencer_messages WHERE conversation_id=? ORDER BY created_at LIMIT 200", (conv["id"],))
            d["conversations"] = convs
            d["events"] = rows(conn, "SELECT * FROM influencer_events WHERE influencer_id=? AND project_id=? ORDER BY occurred_at DESC LIMIT 100", (iid, project_id))
            analyses = rows(conn, "SELECT * FROM influencer_ai_results WHERE influencer_id=? AND project_id=? ORDER BY created_at DESC LIMIT 50", (iid, project_id))
            d["ai_results"] = [decode_payload(x) for x in analyses]
            d["actions"] = rows(conn, "SELECT * FROM influencer_actions WHERE influencer_id=? AND project_id=? ORDER BY status,due_at,created_at DESC LIMIT 80", (iid, project_id))
            d["chat"] = rows(conn, "SELECT * FROM influencer_chat_messages WHERE influencer_id=? AND project_id=? ORDER BY created_at LIMIT 100", (iid, project_id))
            offers = rows(conn, "SELECT * FROM influencer_commercial_offers WHERE influencer_id=? AND project_id=? ORDER BY created_at DESC LIMIT 30", (iid, project_id))
            for offer in offers:
                try: offer["terms"] = json.loads(offer.pop("terms_json") or "{}")
                except Exception: offer["terms"] = {}
            d["commercial_offers"] = offers
            return d
        finally:
            conn.close()

    class ContactPatchIn(BaseModel):
        crm_status: str | None = None
        notes: str | None = None
        followup_enabled: bool | None = None
        next_action_at: str | None = None
        next_action_type: str | None = None
        archived: bool | None = None

    @app.patch("/api/influencers/crm/contacts/{iid}")
    def patch_contact(iid: int, inp: ContactPatchIn, project_id: str):
        values = inp.model_dump(exclude_unset=True)
        if "crm_status" in values and values["crm_status"] not in CONTACT_STATUSES and values["crm_status"] != "followup_due":
            raise HTTPException(400, "statut commercial invalide")
        allowed = {"crm_status", "notes", "followup_enabled", "next_action_at", "next_action_type", "archived"}
        vals = {k: v for k, v in values.items() if k in allowed}
        if not vals:
            return {"ok": True}
        conn = connect()
        try:
            cur = conn.execute(
                f"UPDATE influencer_brand_associations SET {','.join(k + '=?' for k in vals)},updated_at=? WHERE influencer_id=? AND project_id=?",
                (*[int(v) if isinstance(v, bool) else v for v in vals.values()], utcnow(), iid, project_id),
            )
            if not cur.rowcount:
                raise HTTPException(404, "contact inconnu pour cette marque")
            record_event(conn, project_id, iid, "crm_updated", "dossier commercial mis à jour", vals, actor="user")
            conn.commit()
            return {"ok": True}
        finally:
            conn.close()

    # ---------- Synthèse et actions ----------
    @app.get("/api/influencers/crm/dashboard")
    def crm_dashboard(project_id: str):
        conn = connect()
        try:
            stats = row(conn, """SELECT COUNT(*) contacts,
                COALESCE(SUM(CASE WHEN crm_status='contact_pending' THEN 1 ELSE 0 END),0) to_contact,
                COALESCE(SUM(CASE WHEN prospect_status IN ('contacted','replied') THEN 1 ELSE 0 END),0) contacted,
                COALESCE(SUM(CASE WHEN crm_status='replied' THEN 1 ELSE 0 END),0) replies,
                COALESCE(SUM(CASE WHEN crm_status IN ('contacted','waiting_reply') THEN 1 ELSE 0 END),0) without_reply,
                COALESCE(SUM(CASE WHEN crm_status='followup_due' THEN 1 ELSE 0 END),0) followups,
                COALESCE(SUM(CASE WHEN crm_status='in_discussion' THEN 1 ELSE 0 END),0) discussions,
                COALESCE(SUM(CASE WHEN crm_status='partnership' THEN 1 ELSE 0 END),0) partnerships,
                COALESCE(SUM(CASE WHEN crm_status='refused' THEN 1 ELSE 0 END),0) refused
                FROM influencer_brand_associations WHERE project_id=? AND is_contact=1""", (project_id,)) or {}
            drafts = conn.execute("SELECT COUNT(*) c FROM influencer_messages m JOIN influencer_conversations c ON c.id=m.conversation_id WHERE c.project_id=? AND m.kind='draft'", (project_id,)).fetchone()["c"]
            stats["drafts"] = drafts
            stats["response_rate"] = round(100 * (stats.get("replies") or 0) / stats["contacted"], 1) if stats.get("contacted") else 0
            actions = rows(conn, "SELECT * FROM influencer_actions WHERE project_id=? AND status='open' ORDER BY COALESCE(due_at,'9999'),created_at LIMIT 80", (project_id,))
            unanalyzed = conn.execute("""SELECT COUNT(*) c FROM influencer_brand_associations a WHERE a.project_id=? AND a.is_contact=1
                AND NOT EXISTS (SELECT 1 FROM influencer_ai_results r WHERE r.project_id=a.project_id AND r.influencer_id=a.influencer_id AND r.result_type='influencer_analysis' AND r.is_current=1)""", (project_id,)).fetchone()["c"]
            return {"stats": stats, "actions": actions, "derived_indicators": {"contacts_without_analysis": unanalyzed}, "data_nature": "real"}
        finally:
            conn.close()

    class ActionPatchIn(BaseModel):
        status: str

    @app.patch("/api/influencers/crm/actions/{aid}")
    def patch_action(aid: int, inp: ActionPatchIn, project_id: str):
        if inp.status not in ("open", "done", "dismissed"):
            raise HTTPException(400, "statut d'action invalide")
        conn = connect()
        try:
            cur = conn.execute("UPDATE influencer_actions SET status=?,updated_at=?,completed_at=CASE WHEN ?='done' THEN ? ELSE completed_at END WHERE id=? AND project_id=?",
                               (inp.status, utcnow(), inp.status, utcnow(), aid, project_id))
            if not cur.rowcount:
                raise HTTPException(404, "action introuvable")
            conn.commit()
            return {"ok": True}
        finally:
            conn.close()

    # ---------- Paramètres de suivi et synchronisation ----------
    @app.get("/api/influencers/crm/followup-settings")
    def read_followup_settings(project_id: str):
        conn = connect()
        try:
            return get_followup_settings(conn, project_id)
        finally:
            conn.close()

    class FollowupSettingsIn(BaseModel):
        followups_enabled: bool | None = None
        first_delay_days: int | None = None
        second_delay_days: int | None = None
        max_followups: int | None = None
        ai_enabled: bool | None = None
        auto_analyze_contacts: bool | None = None
        auto_analyze_replies: bool | None = None
        auto_prepare_followups: bool | None = None

    @app.put("/api/influencers/crm/followup-settings")
    def write_followup_settings(inp: FollowupSettingsIn, project_id: str):
        values = {k: int(v) for k, v in inp.model_dump(exclude_unset=True).items()}
        if values.get("max_followups", 1) < 0 or values.get("max_followups", 1) > 5:
            raise HTTPException(400, "maximum de relances hors limites (0 à 5)")
        conn = connect()
        try:
            save_followup_settings(conn, project_id, values)
            conn.commit()
            return get_followup_settings(conn, project_id)
        finally:
            conn.close()

    @app.post("/api/influencers/crm/followups/scan")
    def scan_followups_now(project_id: str):
        conn = connect()
        try:
            return scan_followups(conn, project_id)
        finally:
            conn.close()

    @app.get("/api/influencers/mail/sync/status")
    def sync_status(project_id: str):
        conn = connect()
        try:
            accounts = rows(conn, """SELECT id,project_id,label,email_address,sync_enabled,sync_frequency_minutes,next_sync_at,
                last_sync_started_at,last_sync_finished_at,last_sync_status,last_sync_error FROM influencer_email_accounts
                WHERE project_id=? ORDER BY label""", (project_id,))
            return {"scheduler": scheduler.state(), "accounts": accounts}
        finally:
            conn.close()

    class SyncSettingsIn(BaseModel):
        sync_enabled: bool | None = None
        sync_frequency_minutes: int | None = None

    @app.patch("/api/influencers/mail/accounts/{aid}/sync-settings")
    def patch_sync_settings(aid: int, inp: SyncSettingsIn, project_id: str):
        freq = inp.sync_frequency_minutes
        if freq is not None and not 5 <= freq <= 1440:
            raise HTTPException(400, "fréquence hors limites (5 minutes à 24 heures)")
        conn = connect()
        try:
            cur = conn.execute("UPDATE influencer_email_accounts SET sync_enabled=COALESCE(?,sync_enabled),sync_frequency_minutes=COALESCE(?,sync_frequency_minutes),next_sync_at=? WHERE id=? AND project_id=?",
                               (None if inp.sync_enabled is None else int(inp.sync_enabled), freq, utcnow() if inp.sync_enabled else None, aid, project_id))
            if not cur.rowcount:
                raise HTTPException(404, "compte introuvable pour cette marque")
            conn.commit()
            return {"ok": True}
        finally:
            conn.close()

    @app.post("/api/influencers/mail/accounts/{aid}/sync-now")
    def sync_now(aid: int, project_id: str):
        conn = connect()
        try:
            if not row(conn, "SELECT id FROM influencer_email_accounts WHERE id=? AND project_id=?", (aid, project_id)):
                raise HTTPException(404, "compte introuvable pour cette marque")
        finally:
            conn.close()
        if not scheduler.force_sync(aid):
            raise HTTPException(404, "compte introuvable")
        return {"ok": True, "note": "synchronisation locale lancée en tâche de fond"}

    # ---------- Assistant Devin ----------
    class DevinMissionIn(BaseModel):
        mission_type: str
        influencer_id: int | None = None
        conversation_id: int | None = None
        objective: str = ""
        instructions: str = ""
        model: str | None = None
        thought: str | None = None
        force: bool = False

    @app.post("/api/influencers/devin/missions")
    def start_influencer_devin(inp: DevinMissionIn, project_id: str):
        if inp.mission_type not in MISSION_SPECS:
            raise HTTPException(400, "type de mission Devin inconnu")
        conn = connect()
        try:
            settings = get_followup_settings(conn, project_id)
            if not settings.get("ai_enabled"):
                raise HTTPException(409, "assistance IA désactivée pour cette marque")
            if inp.mission_type not in ("influencer_performance_review", "influencer_template_assist") and not inp.influencer_id:
                raise HTTPException(400, "influencer_id requis pour cette mission")
            context = build_mission_context(conn, project_id, inp.mission_type, inp.influencer_id, inp.conversation_id, inp.instructions)
        except KeyError as exc:
            raise HTTPException(404, str(exc))
        finally:
            conn.close()
        resume = None
        if inp.mission_type == "influencer_chat":
            if not inp.objective.strip():
                raise HTTPException(400, "question ou instruction requise")
            conn = connect()
            try:
                conn.execute("INSERT INTO influencer_chat_messages (project_id,influencer_id,conversation_id,role,content,created_at) VALUES (?,?,?,?,?,?)",
                             (project_id, inp.influencer_id, inp.conversation_id, "user", inp.objective, utcnow()))
                prev = row(conn, "SELECT session_id FROM influencer_devin_missions WHERE project_id=? AND influencer_id=? AND mission_type='influencer_chat' AND session_id IS NOT NULL ORDER BY created_at DESC LIMIT 1", (project_id, inp.influencer_id))
                resume = (prev or {}).get("session_id")
                conn.commit()
            finally:
                conn.close()
        try:
            run = influencer_devin_manager.start(project_id, inp.mission_type, context, inp.influencer_id,
                                                 inp.conversation_id, inp.objective or inp.instructions,
                                                 inp.model, inp.thought, resume_session_id=resume, force=inp.force)
        except ValueError as exc:
            raise HTTPException(400,str(exc))
        except RuntimeError as exc:
            raise HTTPException(429, str(exc))
        return run.to_dict()

    def mission_from_db(mission_id: str, project_id: str):
        conn = connect()
        try:
            m = row(conn, "SELECT * FROM influencer_devin_missions WHERE mission_id=? AND project_id=?", (mission_id, project_id))
            if not m:
                return None
            from .devin_settings import evidence
            m.update(evidence(conn,"influencer",mission_id))
            for key in ("input_json", "result_json", "usage_json", "validation_errors"):
                try:
                    m[key.replace("_json", "") if key.endswith("_json") else key] = json.loads(m.pop(key) or ("[]" if key == "validation_errors" else "{}"))
                except Exception:
                    pass
            return m
        finally:
            conn.close()

    @app.get("/api/influencers/devin/missions/{mission_id}")
    def get_influencer_devin(mission_id: str, project_id: str, events_since: int = 0):
        run = influencer_devin_manager.get(mission_id)
        if run and run.project_id == project_id:
            d = run.to_dict(events_since)
            dbrow = mission_from_db(mission_id, project_id) or {}
            if dbrow.get("result"):
                d["result"] = dbrow["result"]
                d["result_valid"] = dbrow.get("result_valid")
            return d
        m = mission_from_db(mission_id, project_id)
        if not m:
            raise HTTPException(404, "mission Devin introuvable pour cette marque")
        return m

    @app.post("/api/influencers/devin/missions/{mission_id}/cancel")
    def cancel_influencer_devin(mission_id: str, project_id: str):
        if influencer_devin_manager.cancel(mission_id, project_id):
            return {"ok": True}
        raise HTTPException(404, "mission active introuvable pour cette marque")

    @app.get("/api/influencers/devin/results")
    def list_devin_results(project_id: str, influencer_id: int | None = None, result_type: str = ""):
        conn = connect()
        try:
            where = "project_id=?"
            params: list[Any] = [project_id]
            if influencer_id:
                where += " AND influencer_id=?"
                params.append(influencer_id)
            if result_type:
                where += " AND result_type=?"
                params.append(result_type)
            items = rows(conn, f"SELECT * FROM influencer_ai_results WHERE {where} ORDER BY created_at DESC LIMIT 100", tuple(params))
            return {"items": [decode_payload(x) for x in items]}
        finally:
            conn.close()

    class SaveAiDraftIn(BaseModel):
        mission_id: str
        draft_index: int = 0
        account_id: int
        to_email: str | None = None
        conversation_id: int | None = None

    @app.post("/api/influencers/crm/ai-drafts")
    def save_ai_draft(inp: SaveAiDraftIn, project_id: str):
        conn = connect()
        try:
            mission = row(conn, "SELECT * FROM influencer_devin_missions WHERE mission_id=? AND project_id=?", (inp.mission_id, project_id))
            if not mission or not mission["result_valid"]:
                raise HTTPException(404, "résultat Devin valide introuvable pour cette marque")
            result = json.loads(mission["result_json"] or "{}")
            drafts = result.get("drafts") or []
            if inp.draft_index < 0 or inp.draft_index >= len(drafts):
                raise HTTPException(400, "variante de brouillon inexistante")
            draft = drafts[inp.draft_index]
            acc = row(conn, "SELECT * FROM influencer_email_accounts WHERE id=? AND project_id=? AND enabled=1", (inp.account_id, project_id))
            if not acc:
                raise HTTPException(404, "compte expéditeur introuvable ou désactivé pour cette marque")
            influencer_id = mission["influencer_id"]
            to = (inp.to_email or "").strip().lower()
            if not to and influencer_id:
                to = (row(conn, "SELECT email FROM influencer_emails WHERE influencer_id=? AND syntax_valid=1 AND COALESCE(status,'found')!='invalid' ORDER BY is_primary DESC,last_seen_at DESC LIMIT 1", (influencer_id,)) or {}).get("email", "")
            if not valid_email(to):
                raise HTTPException(400, "destinataire invalide ou coordonnées manquantes")
            cid = inp.conversation_id or mission["conversation_id"]
            now = utcnow()
            if cid:
                owned = row(conn, "SELECT id FROM influencer_conversations WHERE id=? AND project_id=?", (cid, project_id))
                if not owned:
                    raise HTTPException(404, "conversation introuvable pour cette marque")
            else:
                key = to.lower()
                existing = row(conn, "SELECT id FROM influencer_conversations WHERE project_id=? AND email_account_id=? AND thread_key=?", (project_id, inp.account_id, key))
                cid = existing["id"] if existing else conn.execute(
                    "INSERT INTO influencer_conversations (project_id,influencer_id,email_account_id,recipient_email,thread_key,subject,created_at) VALUES (?,?,?,?,?,?,?)",
                    (project_id, influencer_id, inp.account_id, key, key, draft["subject"], now)).lastrowid
            cur = conn.execute(
                """INSERT INTO influencer_messages (conversation_id,direction,kind,subject,body_text,to_email,status,generation_method,ai_mission_id,template_variant,commercial_angle,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (cid, "outbound", "draft", draft["subject"], draft["body"], to, "draft", "devin", inp.mission_id,
                 draft.get("label"), draft.get("approach") or ((result.get("strategy") or {}).get("angle")), now, now))
            conn.execute("UPDATE influencer_conversations SET influencer_id=COALESCE(influencer_id,?),subject=?,last_message_at=?,last_direction='outbound' WHERE id=?",
                         (influencer_id, draft["subject"], now, cid))
            audit_send(conn, project_id, cur.lastrowid, cid, "ai_draft_saved", {"mission_id": inp.mission_id, "draft_index": inp.draft_index}, "user")
            conn.commit()
            return {"ok": True, "draft_id": cur.lastrowid, "conversation_id": cid, "validation_required": True}
        finally:
            conn.close()

    class ValidateDraftOut(BaseModel):
        validation_hash: str
        validated_at: str

    @app.post("/api/influencers/mail/messages/{mid}/validate", response_model=ValidateDraftOut)
    def validate_message_draft(mid: int, project_id: str):
        conn = connect()
        try:
            try:
                result = validate_draft(conn, project_id, mid, actor="user")
            except KeyError as exc:
                raise HTTPException(404, str(exc))
            except PermissionError as exc:
                raise HTTPException(403, str(exc))
            except ValueError as exc:
                raise HTTPException(409, str(exc))
            conn.commit()
            return result
        finally:
            conn.close()
