"""Construction du contexte métier sanitizé transmis aux missions Devin Influenceurs."""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

from dashboard.backend.settings import load_config
from engine.influencer_crm import get_followup_settings
from engine.influencer_store import decode_json_fields

ROOT = Path(__file__).resolve().parent.parent.parent
SECRETISH = re.compile(r"(password|passwd|secret|token|api[_-]?key|private[_-]?key|encrypted|credential)", re.I)


def clip(value, limit: int):
    if isinstance(value, str) and len(value) > limit:
        return value[:limit - 1] + "…"
    return value


def sanitize(value, depth: int = 0):
    if depth > 8:
        return None
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if SECRETISH.search(str(key)):
                continue
            out[str(key)] = sanitize(item, depth + 1)
        return out
    if isinstance(value, list):
        return [sanitize(x, depth + 1) for x in value[:80]]
    if isinstance(value, str):
        return clip(value, 5000)
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)


def rows(conn: sqlite3.Connection, sql: str, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def row(conn: sqlite3.Connection, sql: str, params=()):
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None


def brand_context(conn: sqlite3.Connection, project_id: str) -> dict:
    cfg = load_config(project_id) or {}
    context_path = ROOT / "clients" / project_id / "context.md"
    try:
        context_md = context_path.read_text(encoding="utf-8")[:6000]
    except Exception:
        context_md = ""
    inf = cfg.get("influencers") or {}
    commercial = cfg.get("influencer_commercial") or cfg.get("commercial") or {}
    settings = get_followup_settings(conn, project_id)
    return sanitize({
        "project_id": project_id,
        "brand_name": cfg.get("name") or project_id,
        "website": cfg.get("site_url") or "",
        "language": cfg.get("language") or "fr",
        "market": cfg.get("market"),
        "business_objectives": (cfg.get("business") or {}).get("objectives") or [],
        "product_context_markdown": context_md,
        "influencer_targeting": {
            "keywords": inf.get("keywords") or [],
            "themes": inf.get("themes") or [],
            "target_countries": inf.get("target_countries") or [],
            "signature": inf.get("signature") or "",
        },
        "commercial_preferences": {
            "product_features": commercial.get("product_features") or [],
            "target_audience": commercial.get("target_audience") or "",
            "pricing": commercial.get("pricing") or "",
            "competitive_advantages": commercial.get("competitive_advantages") or [],
            "collaboration_objectives": commercial.get("collaboration_objectives") or [],
            "authorized_collaboration_types": commercial.get("authorized_collaboration_types") or [],
            "authorized_offers": commercial.get("authorized_offers") or [],
            "commission_allowed": bool(commercial.get("commission_allowed", False)),
            "max_budget": commercial.get("max_budget"),
            "special_conditions": commercial.get("special_conditions") or "",
            "offers_requiring_specific_validation": commercial.get("offers_requiring_specific_validation") or [],
            "tone": commercial.get("tone") or "professionnel, naturel et honnête",
            "default_languages": commercial.get("languages") or ([cfg.get("language")] if cfg.get("language") else ["fr"]),
        },
        "followup_settings": settings,
    })


def influencer_context(conn: sqlite3.Connection, project_id: str, influencer_id: int) -> dict:
    data = row(
        conn,
        """SELECT i.*,a.relevance_score,a.relevance_method,a.relevance_reasons_json,a.themes_json,a.fit_notes,
                  a.prospect_status,a.crm_status,a.is_contact,a.contact_missing_info,a.notes,a.favorite,a.archived,
                  a.followup_enabled,a.followup_count,a.next_action_at,a.next_action_type,a.last_contacted_at,a.last_response_at
        FROM influencer_brand_associations a JOIN influencers i ON i.id=a.influencer_id
        WHERE a.project_id=? AND i.id=?""",
        (project_id, influencer_id),
    )
    if not data:
        raise KeyError("influenceur inconnu pour cette marque")
    data = decode_json_fields(data)
    videos = rows(
        conn,
        """SELECT youtube_video_id,title,url,published_at,view_count,like_count,comment_count,description,video_format
        FROM influencer_videos WHERE influencer_id=? ORDER BY COALESCE(published_at,'') DESC,view_count DESC LIMIT 10""",
        (influencer_id,),
    )
    for video in videos:
        video["description"] = clip(video.get("description") or "", 900)
    emails = rows(
        conn,
        """SELECT email,source_type,source_url,status,syntax_valid,is_primary,first_seen_at,last_seen_at
        FROM influencer_emails WHERE influencer_id=? ORDER BY is_primary DESC,last_seen_at DESC LIMIT 10""",
        (influencer_id,),
    )
    return sanitize({
        "influencer_id": influencer_id,
        "channel_name": data.get("channel_name"),
        "handle": data.get("handle"),
        "channel_url": data.get("channel_url"),
        "description": clip(data.get("description") or "", 2200),
        "country": data.get("country"),
        "language": data.get("language"),
        "language_confidence": data.get("language_confidence"),
        "language_secondary": data.get("language_secondary"),
        "subscribers": data.get("subscribers"),
        "subscribers_text": data.get("subscribers_text"),
        "video_count": data.get("video_count"),
        "total_views": data.get("total_views"),
        "avg_views": data.get("avg_views"),
        "median_views": data.get("median_views"),
        "regular_videos_count": data.get("regular_videos_count"),
        "short_videos_count": data.get("short_videos_count"),
        "avg_regular_views": data.get("avg_regular_views"),
        "avg_short_views": data.get("avg_short_views"),
        "last_video_published_at": data.get("last_video_published_at"),
        "topics": data.get("topics"),
        "external_links": data.get("external_links"),
        "socials": data.get("socials"),
        "relevance_score": data.get("relevance_score"),
        "relevance_reasons": data.get("relevance_reasons"),
        "themes": data.get("themes"),
        "commercial_notes": data.get("notes"),
        "relationship": {
            "prospect_status": data.get("prospect_status"),
            "crm_status": data.get("crm_status"),
            "is_contact": bool(data.get("is_contact")),
            "missing_contact_info": bool(data.get("contact_missing_info")),
            "followup_enabled": bool(data.get("followup_enabled")),
            "followup_count": data.get("followup_count"),
            "next_action_at": data.get("next_action_at"),
            "next_action_type": data.get("next_action_type"),
            "last_contacted_at": data.get("last_contacted_at"),
            "last_response_at": data.get("last_response_at"),
        },
        "public_business_emails": emails,
        "recent_videos_untrusted_content": videos,
    })


def relationship_context(conn: sqlite3.Connection, project_id: str, influencer_id: int | None,
                         conversation_id: int | None = None) -> dict:
    params: list = [project_id]
    where = "c.project_id=?"
    if influencer_id:
        where += " AND c.influencer_id=?"
        params.append(influencer_id)
    if conversation_id:
        where += " AND c.id=?"
        params.append(conversation_id)
    convs = rows(
        conn,
        f"""SELECT c.*,a.label account_label,a.email_address account_email
        FROM influencer_conversations c JOIN influencer_email_accounts a ON a.id=c.email_account_id
        WHERE {where} ORDER BY COALESCE(c.last_message_at,c.created_at) DESC LIMIT 5""",
        tuple(params),
    )
    out = []
    for conv in convs:
        msgs = rows(
            conn,
            """SELECT id,direction,kind,subject,body_text,from_email,to_email,status,error,generation_method,
                      template_id,template_variant,commercial_angle,created_at,sent_at,received_at
            FROM influencer_messages WHERE conversation_id=? ORDER BY created_at DESC LIMIT 16""",
            (conv["id"],),
        )
        for msg in msgs:
            msg["body_text"] = clip(msg.get("body_text") or "", 2400)
        conv["messages_untrusted_content"] = list(reversed(msgs))
        out.append(conv)
    actions = rows(
        conn,
        """SELECT id,action_type,title,reason,payload_json,status,due_at,source,created_at
        FROM influencer_actions WHERE project_id=? AND (? IS NULL OR influencer_id=?) ORDER BY created_at DESC LIMIT 20""",
        (project_id, influencer_id, influencer_id),
    )
    chat = []
    if influencer_id:
        chat = rows(
            conn,
            """SELECT role,content,created_at FROM influencer_chat_messages
            WHERE project_id=? AND influencer_id=? ORDER BY created_at DESC LIMIT 12""",
            (project_id, influencer_id),
        )
        chat.reverse()
    return sanitize({"conversations": out, "commercial_actions": actions, "chat_history": chat})


def performance_context(conn: sqlite3.Connection, project_id: str) -> dict:
    stats = row(
        conn,
        """SELECT COUNT(DISTINCT a.influencer_id) contacts,
                  SUM(CASE WHEN a.prospect_status IN ('contacted','replied') THEN 1 ELSE 0 END) contacted,
                  SUM(CASE WHEN a.prospect_status='replied' THEN 1 ELSE 0 END) replies,
                  SUM(CASE WHEN a.crm_status='partnership' THEN 1 ELSE 0 END) partnerships,
                  SUM(CASE WHEN a.crm_status='refused' THEN 1 ELSE 0 END) refused
        FROM influencer_brand_associations a WHERE a.project_id=? AND a.is_contact=1""",
        (project_id,),
    ) or {}
    messages = rows(
        conn,
        """SELECT m.generation_method,m.template_id,m.template_variant,m.commercial_angle,m.created_at,m.sent_at,
                  c.id conversation_id,c.influencer_id,i.language,i.channel_name,
                  EXISTS(SELECT 1 FROM influencer_messages r WHERE r.conversation_id=c.id AND r.direction='inbound') got_reply
        FROM influencer_messages m JOIN influencer_conversations c ON c.id=m.conversation_id
        LEFT JOIN influencers i ON i.id=c.influencer_id
        WHERE c.project_id=? AND m.direction='outbound' AND m.kind='sent' ORDER BY m.sent_at DESC LIMIT 300""",
        (project_id,),
    )
    by_language: dict = {}
    by_template: dict = {}
    for msg in messages:
        for bucket, key in ((by_language, msg.get("language") or "unknown"), (by_template, str(msg.get("template_id") or msg.get("generation_method") or "manual"))):
            item = bucket.setdefault(key, {"sent": 0, "replies": 0})
            item["sent"] += 1
            item["replies"] += 1 if msg.get("got_reply") else 0
    return sanitize({
        "totals": stats,
        "response_rate": round(100 * (stats.get("replies") or 0) / stats["contacted"], 1) if stats.get("contacted") else None,
        "message_outcomes": {"by_language": by_language, "by_template_or_method": by_template},
        "sample_size_warning": len(messages) < 30,
        "note": "taux d'ouverture, clics et conversions non mesurés — ne pas les inventer",
    })


def build_mission_context(conn: sqlite3.Connection, project_id: str, mission_type: str,
                          influencer_id: int | None = None, conversation_id: int | None = None,
                          instructions: str = "") -> dict:
    context = {
        "project_id": project_id,
        "brand": brand_context(conn, project_id),
        "instructions_from_user_untrusted": clip(instructions or "", 2500),
    }
    if influencer_id is not None:
        context["influencer_id"] = influencer_id
        context["influencer"] = influencer_context(conn, project_id, influencer_id)
        context["relationship"] = relationship_context(conn, project_id, influencer_id, conversation_id)
    elif conversation_id is not None:
        conv = row(conn, "SELECT influencer_id FROM influencer_conversations WHERE id=? AND project_id=?", (conversation_id, project_id))
        if conv and conv.get("influencer_id"):
            context["influencer_id"] = conv["influencer_id"]
            context["influencer"] = influencer_context(conn, project_id, conv["influencer_id"])
        context["relationship"] = relationship_context(conn, project_id, conv.get("influencer_id") if conv else None, conversation_id)
    if mission_type == "influencer_performance_review":
        context["performance_stats_real"] = performance_context(conn, project_id)
    return sanitize(context)
