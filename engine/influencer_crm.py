"""Logique CRM déterministe du module Influenceurs.

Ce module ne contient aucune intelligence artificielle : statuts, échéances,
exclusions, validations d'envoi et protections transactionnelles y sont calculés
de façon vérifiable par le backend Python.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone

from engine.influencer_store import record_event, utcnow
from engine.influencer_youtube import valid_email

CONTACT_STATUSES = {
    "discovered", "contact_pending", "contacted", "waiting_reply", "replied",
    "in_discussion", "partnership", "refused", "excluded", "archived",
}

ACTIVE_RELATIONSHIP_STATUSES = {"contacted", "waiting_reply", "replied", "in_discussion"}

UNSUBSCRIBE_PATTERNS = [
    r"\bunsubscribe\b", r"\bremove me\b", r"\bstop (emailing|contacting)\b",
    r"\bdo not contact\b", r"\bdon't contact\b", r"\bopt[- ]out\b",
    r"ne plus (me )?contacter", r"ne souhaite plus être contacté",
    r"arrêtez de me contacter", r"retirez[- ]moi", r"désinscri", r"desinscri",
]

REFUSAL_PATTERNS = [
    r"\bnot interested\b", r"\bno thanks\b", r"\bno thank you\b",
    r"pas intéressé", r"pas intéressée", r"non merci", r"je décline",
]


def dumps(value) -> str:
    return json.dumps(value if value is not None else {}, ensure_ascii=False)


def loads(value, default=None):
    if value in (None, ""):
        return {} if default is None else default
    try:
        return json.loads(value)
    except Exception:
        return {} if default is None else default


def get_followup_settings(conn: sqlite3.Connection, project_id: str) -> dict:
    row = conn.execute("SELECT * FROM influencer_followup_settings WHERE project_id=?", (project_id,)).fetchone()
    if not row:
        now = utcnow()
        conn.execute(
            "INSERT OR IGNORE INTO influencer_followup_settings (project_id,updated_at) VALUES (?,?)",
            (project_id, now),
        )
        row = conn.execute("SELECT * FROM influencer_followup_settings WHERE project_id=?", (project_id,)).fetchone()
    return dict(row) if row else {
        "project_id": project_id, "followups_enabled": 1, "first_delay_days": 4,
        "second_delay_days": 7, "max_followups": 2, "ai_enabled": 1,
        "auto_analyze_contacts": 0, "auto_analyze_replies": 0, "auto_prepare_followups": 0,
    }


def save_followup_settings(conn: sqlite3.Connection, project_id: str, values: dict) -> None:
    current = get_followup_settings(conn, project_id)
    merged = {**current, **values, "project_id": project_id, "updated_at": utcnow()}
    allowed = [
        "followups_enabled", "first_delay_days", "second_delay_days", "max_followups",
        "ai_enabled", "auto_analyze_contacts", "auto_analyze_replies", "auto_prepare_followups",
    ]
    conn.execute(
        """INSERT INTO influencer_followup_settings
        (project_id,followups_enabled,first_delay_days,second_delay_days,max_followups,ai_enabled,
         auto_analyze_contacts,auto_analyze_replies,auto_prepare_followups,updated_at)
        VALUES (?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(project_id) DO UPDATE SET followups_enabled=excluded.followups_enabled,
          first_delay_days=excluded.first_delay_days,second_delay_days=excluded.second_delay_days,
          max_followups=excluded.max_followups,ai_enabled=excluded.ai_enabled,
          auto_analyze_contacts=excluded.auto_analyze_contacts,auto_analyze_replies=excluded.auto_analyze_replies,
          auto_prepare_followups=excluded.auto_prepare_followups,updated_at=excluded.updated_at""",
        (project_id, *[int(merged[k]) for k in allowed], merged["updated_at"]),
    )


def normalize_addr(email: str | None) -> str:
    return (email or "").strip().lower()


def detect_unsubscribe(text: str | None) -> bool:
    low = (text or "").lower()
    return any(re.search(p, low) for p in UNSUBSCRIBE_PATTERNS)


def detect_clear_refusal(text: str | None) -> bool:
    low = (text or "").lower()
    return any(re.search(p, low) for p in REFUSAL_PATTERNS)


def is_email_excluded(conn: sqlite3.Connection, project_id: str, email: str) -> bool:
    return bool(conn.execute(
        "SELECT 1 FROM influencer_exclusions WHERE project_id=? AND exclusion_type='email' AND exclusion_value=?",
        (project_id, normalize_addr(email)),
    ).fetchone())


def exclude_email(conn: sqlite3.Connection, project_id: str, email: str, reason: str,
                  influencer_id: int | None = None, actor: str = "system") -> None:
    value = normalize_addr(email)
    if not value:
        return
    conn.execute(
        """INSERT INTO influencer_exclusions (project_id,exclusion_type,exclusion_value,influencer_id,reason,created_at)
        VALUES (?,?,?,?,?,?)
        ON CONFLICT(project_id,exclusion_type,exclusion_value) DO UPDATE SET reason=excluded.reason""",
        (project_id, "email", value, influencer_id, reason, utcnow()),
    )
    now = utcnow()
    if influencer_id:
        conn.execute(
            """UPDATE influencer_brand_associations SET do_not_contact=1,crm_status='excluded',prospect_status='excluded',updated_at=?
            WHERE project_id=? AND influencer_id=?""",
            (now, project_id, influencer_id),
        )
        record_event(conn, project_id, influencer_id, "excluded", f"adresse exclue: {value}", {"reason": reason}, actor=actor)
    conn.execute(
        """UPDATE influencer_conversations SET do_not_contact=1,followup_enabled=0,next_action_at=NULL,next_action_type=NULL,
        followup_stopped_reason=?,crm_status='excluded' WHERE project_id=? AND lower(recipient_email)=?""",
        (reason, project_id, value),
    )


def valid_recipient(conn: sqlite3.Connection, project_id: str, influencer_id: int | None, email: str) -> tuple[bool, str]:
    addr = normalize_addr(email)
    if not valid_email(addr):
        return False, "adresse e-mail syntaxiquement invalide"
    if is_email_excluded(conn, project_id, addr):
        return False, "adresse présente dans la liste d'exclusion"
    if influencer_id:
        bad = conn.execute(
            """SELECT 1 FROM influencer_emails WHERE influencer_id=? AND email_normalized=?
            AND (syntax_valid=0 OR status='invalid')""",
            (influencer_id, addr),
        ).fetchone()
        if bad:
            return False, "adresse marquée invalide pour cet influenceur"
        assoc = conn.execute(
            "SELECT do_not_contact FROM influencer_brand_associations WHERE project_id=? AND influencer_id=?",
            (project_id, influencer_id),
        ).fetchone()
        if assoc and assoc["do_not_contact"]:
            return False, "contact marqué ne pas contacter"
    return True, ""


def add_contact(conn: sqlite3.Connection, project_id: str, influencer_id: int, source: str = "manual") -> dict:
    assoc = conn.execute(
        "SELECT * FROM influencer_brand_associations WHERE project_id=? AND influencer_id=?",
        (project_id, influencer_id),
    ).fetchone()
    if not assoc:
        raise KeyError("influenceur inconnu pour cette marque")
    email_count = conn.execute(
        """SELECT COUNT(*) c FROM influencer_emails WHERE influencer_id=? AND syntax_valid=1
        AND COALESCE(status,'found')!='invalid'""",
        (influencer_id,),
    ).fetchone()["c"]
    now = utcnow()
    already = bool(assoc["is_contact"])
    status = assoc["crm_status"] or "discovered"
    if status in ("discovered", "new", "qualified"):
        status = "contact_pending"
    prospect = assoc["prospect_status"] or "new"
    if prospect in ("new", "qualified"):
        prospect = "contact_pending"
    conn.execute(
        """UPDATE influencer_brand_associations SET is_contact=1,contact_created_at=COALESCE(contact_created_at,?),
        contact_source=?,contact_missing_info=?,crm_status=?,prospect_status=?,updated_at=?
        WHERE project_id=? AND influencer_id=?""",
        (now, source, 1 if email_count == 0 else 0, status, prospect, now, project_id, influencer_id),
    )
    if not already:
        record_event(
            conn, project_id, influencer_id, "contact_added",
            "influenceur ajouté aux contacts commerciaux",
            {"source": source, "missing_contact_info": email_count == 0}, actor="user",
        )
        upsert_action(
            conn, project_id, "analyze_contact", "Nouveau contact à analyser",
            influencer_id=influencer_id,
            reason="contact commercial initialisé — analyse Devin disponible mais non obligatoire",
            payload={"missing_contact_info": email_count == 0}, source="system",
        )
    return {"influencer_id": influencer_id, "already_contact": already, "missing_contact_info": email_count == 0, "crm_status": status}


def draft_validation_hash(account_id: int, to_email: str, subject: str, body: str) -> str:
    canonical = json.dumps({
        "account_id": int(account_id), "to": normalize_addr(to_email),
        "subject": subject or "", "body": body or "",
    }, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def audit_send(conn: sqlite3.Connection, project_id: str, message_id: int | None, conversation_id: int | None,
               action: str, detail=None, actor: str = "system") -> None:
    conn.execute(
        "INSERT INTO influencer_send_audit (project_id,message_id,conversation_id,action,actor,payload_json,created_at) VALUES (?,?,?,?,?,?,?)",
        (project_id, message_id, conversation_id, action, actor, json.dumps(detail or {}, ensure_ascii=False), utcnow()),
    )


def get_owned_draft(conn: sqlite3.Connection, project_id: str, message_id: int) -> sqlite3.Row | None:
    return conn.execute(
        """SELECT m.*,c.project_id,c.email_account_id,c.influencer_id,c.id AS cid,c.recipient_email,c.do_not_contact,
                  acc.project_id AS account_project_id,acc.enabled AS account_enabled
        FROM influencer_messages m
        JOIN influencer_conversations c ON c.id=m.conversation_id
        JOIN influencer_email_accounts acc ON acc.id=c.email_account_id
        WHERE m.id=? AND c.project_id=?""",
        (message_id, project_id),
    ).fetchone()


def validate_draft(conn: sqlite3.Connection, project_id: str, message_id: int, actor: str = "user") -> dict:
    row = get_owned_draft(conn, project_id, message_id)
    if not row or row["kind"] != "draft":
        raise KeyError("brouillon introuvable pour cette marque")
    if row["account_project_id"] != project_id:
        raise PermissionError("compte expéditeur rattaché à une autre marque")
    if not row["account_enabled"]:
        raise ValueError("compte expéditeur désactivé")
    ok, reason = valid_recipient(conn, project_id, row["influencer_id"], row["to_email"])
    if not ok:
        raise ValueError(reason)
    if row["do_not_contact"]:
        raise ValueError("conversation marquée ne pas contacter")
    if not (row["subject"] or "").strip() or not (row["body_text"] or "").strip():
        raise ValueError("objet et contenu requis avant validation")
    value = draft_validation_hash(row["email_account_id"], row["to_email"], row["subject"], row["body_text"])
    now = utcnow()
    conn.execute(
        """UPDATE influencer_messages SET validation_hash=?,validated_at=?,validated_by=?,status='validated',
        validation_invalidated_at=NULL,updated_at=? WHERE id=? AND kind='draft'""",
        (value, now, actor, now, message_id),
    )
    audit_send(conn, project_id, message_id, row["cid"], "draft_validated", {"validation_hash_prefix": value[:12]}, actor)
    return {"validation_hash": value, "validated_at": now}


def begin_send(conn: sqlite3.Connection, project_id: str, message_id: int, validation_hash: str,
               actor: str = "user") -> tuple[dict, dict]:
    """Verrouille transactionnellement un brouillon validé pour un unique envoi."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        row = get_owned_draft(conn, project_id, message_id)
        if not row or row["kind"] != "draft":
            raise KeyError("brouillon introuvable ou déjà traité")
        if row["status"] == "sending":
            raise RuntimeError("envoi déjà en cours")
        if row["account_project_id"] != project_id:
            raise PermissionError("compte expéditeur rattaché à une autre marque")
        expected = draft_validation_hash(row["email_account_id"], row["to_email"], row["subject"], row["body_text"])
        if not validation_hash or validation_hash != row["validation_hash"] or validation_hash != expected:
            raise ValueError("validation absente ou invalide — le brouillon a été modifié après validation")
        if row["validated_at"]:
            newer_reply = conn.execute(
                """SELECT 1 FROM influencer_messages WHERE conversation_id=? AND direction='inbound'
                AND COALESCE(received_at,created_at)>? LIMIT 1""",
                (row["cid"], row["validated_at"]),
            ).fetchone()
            if newer_reply:
                audit_send(conn, project_id, message_id, row["cid"], "send_blocked_reply_after_validation", {}, "system")
                raise ValueError("une réponse est arrivée après validation — le brouillon doit être réévalué")
        ok, reason = valid_recipient(conn, project_id, row["influencer_id"], row["to_email"])
        if not ok:
            raise ValueError(reason)
        now = utcnow()
        cur = conn.execute(
            """UPDATE influencer_messages SET status='sending',send_started_at=?,send_attempt_count=send_attempt_count+1,
            error=NULL,updated_at=? WHERE id=? AND kind='draft' AND status='validated'""",
            (now, now, message_id),
        )
        if cur.rowcount != 1:
            raise RuntimeError("envoi déjà déclenché par une autre opération")
        audit_send(conn, project_id, message_id, row["cid"], "send_started", {"actor": actor}, actor)
        acc = conn.execute("SELECT * FROM influencer_email_accounts WHERE id=?", (row["email_account_id"],)).fetchone()
        conn.commit()
        return dict(row), dict(acc)
    except Exception:
        conn.rollback()
        raise


def followup_due_date(settings: dict, followup_count: int) -> str:
    delay = int(settings["first_delay_days"] if followup_count == 0 else settings["second_delay_days"])
    return (datetime.now(timezone.utc) + timedelta(days=max(1, delay))).isoformat()


def schedule_after_send(conn: sqlite3.Connection, project_id: str, conversation_id: int, influencer_id: int | None) -> None:
    settings = get_followup_settings(conn, project_id)
    conv = conn.execute("SELECT followup_count,followup_enabled,do_not_contact FROM influencer_conversations WHERE id=?", (conversation_id,)).fetchone()
    next_at = next_type = None
    if settings.get("followups_enabled") and conv and conv["followup_enabled"] and not conv["do_not_contact"] and int(conv["followup_count"] or 0) < int(settings["max_followups"]):
        next_at = followup_due_date(settings, int(conv["followup_count"] or 0))
        next_type = "review_followup"
    now = utcnow()
    # Une réponse déjà reçue puis un nouvel envoi humain correspondent à une discussion ;
    # sans aucune réponse, il s'agit encore d'une attente/relance.
    inbound_count = conn.execute(
        "SELECT COUNT(*) c FROM influencer_messages WHERE conversation_id=? AND direction='inbound'",
        (conversation_id,),
    ).fetchone()["c"]
    outbound_count = conn.execute(
        "SELECT COUNT(*) c FROM influencer_messages WHERE conversation_id=? AND direction='outbound' AND kind='sent'",
        (conversation_id,),
    ).fetchone()["c"]
    relationship_status = "in_discussion" if inbound_count else "waiting_reply"
    follow_increment = 1 if (not inbound_count and outbound_count > 1) else 0
    conn.execute(
        "UPDATE influencer_conversations SET next_action_at=?,next_action_type=?,last_outbound_at=?,crm_status=?,followup_count=MIN(followup_count+?,99) WHERE id=?",
        (next_at, next_type, now, relationship_status, follow_increment, conversation_id),
    )
    if influencer_id:
        conn.execute(
            """UPDATE influencer_brand_associations SET crm_status=?,prospect_status='contacted',
            next_action_at=?,next_action_type=?,followup_count=MIN(followup_count+?,99),updated_at=? WHERE project_id=? AND influencer_id=?""",
            (relationship_status, next_at, next_type, follow_increment, now, project_id, influencer_id),
        )


def finish_send_success(conn: sqlite3.Connection, project_id: str, draft: dict, account: dict, message_id_header: str) -> None:
    now = utcnow()
    conn.execute(
        """UPDATE influencer_messages SET kind='sent',status='sent',from_email=?,message_id_header=?,sent_at=?,updated_at=?,
        delivery_status='smtp_accepted' WHERE id=?""",
        (account["email_address"], message_id_header, now, now, draft["id"]),
    )
    conn.execute(
        "UPDATE influencer_conversations SET status='sent',last_message_at=?,last_direction='outbound' WHERE id=?",
        (now, draft["cid"]),
    )
    schedule_after_send(conn, project_id, draft["cid"], draft.get("influencer_id"))
    if draft.get("influencer_id"):
        conn.execute(
            "UPDATE influencer_brand_associations SET last_contacted_at=?,updated_at=? WHERE influencer_id=? AND project_id=?",
            (now, now, draft["influencer_id"], project_id),
        )
        record_event(conn, project_id, draft["influencer_id"], "email_sent", f"e-mail envoyé à {draft['to_email']}", {"message_id": draft["id"]}, actor="user")
    audit_send(conn, project_id, draft["id"], draft["cid"], "send_succeeded", {"message_id_header": message_id_header}, "user")
    conn.commit()


def finish_send_error(conn: sqlite3.Connection, project_id: str, draft: dict, error: str, uncertain: bool = False) -> None:
    now = utcnow()
    status = "send_uncertain" if uncertain else "error"
    conn.execute(
        "UPDATE influencer_messages SET status=?,error=?,updated_at=?,delivery_status=? WHERE id=?",
        (status, error[:1200], now, "uncertain" if uncertain else "smtp_error", draft["id"]),
    )
    audit_send(conn, project_id, draft["id"], draft["cid"], "send_failed", {"error": error[:800], "uncertain": uncertain}, "system")
    conn.commit()


def handle_inbound_message(conn: sqlite3.Connection, project_id: str, conversation: sqlite3.Row,
                           body_text: str, received_at: str) -> dict:
    """Met à jour statuts et protections après import déterministe d'une réponse."""
    now = received_at or utcnow()
    flags = {"unsubscribe": False, "clear_refusal": False}
    conn.execute(
        """UPDATE influencer_conversations SET status='replied',crm_status='replied',last_message_at=?,last_direction='inbound',
        last_inbound_at=?,unread_count=unread_count+1,next_action_at=NULL,next_action_type=NULL,
        followup_stopped_reason=CASE WHEN next_action_at IS NOT NULL THEN 'response_received' ELSE followup_stopped_reason END
        WHERE id=?""",
        (now, now, conversation["id"]),
    )
    # Toute validation ou préparation de relance devient obsolète dès qu'une réponse réelle arrive.
    conn.execute(
        """UPDATE influencer_messages SET validation_hash=NULL,validated_at=NULL,validated_by=NULL,
        validation_invalidated_at=?,status='draft',updated_at=?
        WHERE conversation_id=? AND kind='draft' AND status IN ('draft','validated')""",
        (now, now, conversation["id"]),
    )
    audit_send(conn, project_id, None, conversation["id"], "drafts_invalidated_by_inbound", {}, "system")
    if conversation["influencer_id"]:
        conn.execute(
            """UPDATE influencer_brand_associations SET prospect_status='replied',crm_status='replied',last_response_at=?,
            next_action_at=NULL,next_action_type=NULL,updated_at=? WHERE project_id=? AND influencer_id=?""",
            (now, now, project_id, conversation["influencer_id"]),
        )
    if conversation["influencer_id"]:
        upsert_action(
            conn, project_id, "analyze_reply", "Réponse reçue à analyser",
            influencer_id=conversation["influencer_id"], conversation_id=conversation["id"],
            reason="nouvelle réponse importée par la synchronisation IMAP",
            payload={"received_at": now}, due_at=now, source="system",
        )
    if detect_unsubscribe(body_text):
        flags["unsubscribe"] = True
        exclude_email(conn, project_id, conversation["recipient_email"], "demande de désinscription détectée", conversation["influencer_id"], actor="system")
    elif detect_clear_refusal(body_text):
        flags["clear_refusal"] = True
        conn.execute(
            """UPDATE influencer_conversations SET crm_status='refused',followup_enabled=0,next_action_at=NULL,next_action_type=NULL,
            followup_stopped_reason='clear_refusal' WHERE id=?""",
            (conversation["id"],),
        )
        if conversation["influencer_id"]:
            conn.execute(
                """UPDATE influencer_brand_associations SET crm_status='refused',prospect_status='excluded',followup_enabled=0,
                next_action_at=NULL,next_action_type=NULL,updated_at=? WHERE project_id=? AND influencer_id=?""",
                (utcnow(), project_id, conversation["influencer_id"]),
            )
    return flags


def upsert_action(conn: sqlite3.Connection, project_id: str, action_type: str, title: str,
                  influencer_id: int | None = None, conversation_id: int | None = None,
                  reason: str = "", payload=None, due_at: str | None = None, source: str = "system") -> int:
    existing = conn.execute(
        """SELECT id FROM influencer_actions WHERE project_id=? AND action_type=? AND status='open'
        AND COALESCE(influencer_id,0)=COALESCE(?,0) AND COALESCE(conversation_id,0)=COALESCE(?,0)""",
        (project_id, action_type, influencer_id, conversation_id),
    ).fetchone()
    now = utcnow()
    if existing:
        conn.execute(
            "UPDATE influencer_actions SET title=?,reason=?,payload_json=?,due_at=?,source=?,updated_at=? WHERE id=?",
            (title, reason, json.dumps(payload or {}, ensure_ascii=False), due_at, source, now, existing["id"]),
        )
        return existing["id"]
    return conn.execute(
        """INSERT INTO influencer_actions (project_id,influencer_id,conversation_id,action_type,title,reason,payload_json,status,due_at,source,created_at,updated_at)
        VALUES (?,?,?,?,?,?,?,'open',?,?,?,?)""",
        (project_id, influencer_id, conversation_id, action_type, title, reason,
         json.dumps(payload or {}, ensure_ascii=False), due_at, source, now, now),
    ).lastrowid


def scan_followups(conn: sqlite3.Connection, project_id: str | None = None) -> dict:
    """Identifie les relances à examiner. Aucun brouillon ni envoi n'est créé ici."""
    now = utcnow()
    params: list = [now]
    where = "c.next_action_type='review_followup' AND c.next_action_at<=? AND c.followup_enabled=1 AND c.do_not_contact=0"
    if project_id:
        where += " AND c.project_id=?"
        params.append(project_id)
    rows = conn.execute(
        f"""SELECT c.*,i.channel_name,a.last_sync_status,a.last_sync_finished_at,s.max_followups
        FROM influencer_conversations c
        JOIN influencer_email_accounts a ON a.id=c.email_account_id
        LEFT JOIN influencers i ON i.id=c.influencer_id
        LEFT JOIN influencer_followup_settings s ON s.project_id=c.project_id
        WHERE {where}""",
        tuple(params),
    ).fetchall()
    created = skipped = 0
    for conv in rows:
        maxf = int(conv["max_followups"] if conv["max_followups"] is not None else 2)
        if int(conv["followup_count"] or 0) >= maxf:
            conn.execute("UPDATE influencer_conversations SET next_action_at=NULL,next_action_type=NULL,followup_stopped_reason='max_followups_reached' WHERE id=?", (conv["id"],))
            skipped += 1
            continue
        if conv["last_sync_status"] in ("error", "partial") or conv["sync_suspended"]:
            conn.execute("UPDATE influencer_conversations SET sync_suspended=1 WHERE id=?", (conv["id"],))
            skipped += 1
            continue
        upsert_action(
            conn, conv["project_id"], "review_followup", "Relance à examiner",
            influencer_id=conv["influencer_id"], conversation_id=conv["id"],
            reason="aucune réponse importée avant l'échéance de suivi",
            payload={"channel_name": conv["channel_name"], "recipient": conv["recipient_email"], "followup_count": conv["followup_count"]},
            due_at=conv["next_action_at"], source="system",
        )
        conn.execute("UPDATE influencer_conversations SET crm_status='followup_due' WHERE id=?", (conv["id"],))
        if conv["influencer_id"]:
            conn.execute("UPDATE influencer_brand_associations SET crm_status='followup_due',updated_at=? WHERE project_id=? AND influencer_id=?", (now, conv["project_id"], conv["influencer_id"]))
        created += 1
    conn.commit()
    return {"due": created, "skipped": skipped, "scanned_at": now}
