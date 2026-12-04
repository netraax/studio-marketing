"""Persistance et scoring transparent du module Influenceurs."""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from dashboard.backend.settings import load_config
from engine.influencer_youtube import normalize_email, valid_email

ROOT = Path(__file__).resolve().parent.parent


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _j(value) -> str:
    return json.dumps(value or [], ensure_ascii=False)


def _loads(value, default=None):
    if value in (None, ""):
        return default if default is not None else []
    try:
        return json.loads(value)
    except Exception:
        return default if default is not None else []


def record_event(conn, project_id, influencer_id, event_type, summary, detail=None, actor="system"):
    conn.execute(
        "INSERT INTO influencer_events (project_id,influencer_id,occurred_at,event_type,actor,summary,detail_json) VALUES (?,?,?,?,?,?,?)",
        (project_id, influencer_id, utcnow(), event_type, actor, summary, json.dumps(detail or {}, ensure_ascii=False)),
    )


def words(text: str) -> set[str]:
    return {w for w in re.split(r"[^\wàâäçéèêëîïôöùûüÿñæœ]+", (text or "").lower()) if len(w) >= 3}


def get_language_settings(conn, project_id: str) -> dict:
    r = conn.execute("SELECT * FROM influencer_language_settings WHERE project_id=?", (project_id,)).fetchone()
    if not r: return {"target_languages": [], "exclude_other_languages": 0, "exclude_unknown_language": 0}
    return {"target_languages": _loads(r["target_languages_json"], []), "exclude_other_languages": r["exclude_other_languages"], "exclude_unknown_language": r["exclude_unknown_language"], "updated_at": r["updated_at"]}


def influencer_profile_config(project_id: str) -> dict:
    cfg = load_config(project_id) or {}
    inf = cfg.get("influencers") or {}
    keywords = list(inf.get("keywords") or [])
    if not keywords:
        keywords.extend((cfg.get("keyword_discovery") or {}).get("seeds") or [])
    if not keywords:
        keywords.extend((cfg.get("business") or {}).get("objectives") or [])
    return {
        "brand_name": cfg.get("name") or project_id,
        "brand_website": cfg.get("site_url") or "",
        "language": cfg.get("language") or "fr",
        "keywords": keywords,
        "themes": inf.get("themes") or [],
        "target_countries": inf.get("target_countries") or [],
        "min_subscribers": inf.get("min_subscribers"),
        "max_subscribers": inf.get("max_subscribers"),
        "signature": inf.get("signature") or "",
    }


def compute_relevance(profile: dict, project_id: str, source_query: str | None = None,
                      min_subs=None, max_subs=None) -> tuple[int, list[str], list[str], str]:
    """Heuristique documentée : thématique 40 + requête 20 + activité 15 + locale 15 + taille 10."""
    cfg = influencer_profile_config(project_id)
    hay = " ".join([
        profile.get("channel_name") or "", profile.get("description") or "",
        " ".join(profile.get("topics") or []),
        " ".join(v.get("title") or "" for v in profile.get("videos") or []),
    ]).lower()
    hay_words = words(hay)
    reasons: list[str] = []
    themes: list[str] = []
    score = 0

    thematic = 0
    for kw in (cfg.get("keywords") or []) + (cfg.get("themes") or []):
        kwl = str(kw).lower().strip()
        if not kwl:
            continue
        kw_words = words(kwl)
        if kwl in hay:
            thematic += 10
            themes.append(kwl)
        elif kw_words and len(kw_words & hay_words) / len(kw_words) >= 0.6:
            thematic += 6
            themes.append(kwl)
    thematic = min(40, thematic)
    if thematic:
        score += thematic
        reasons.append(f"thématiques proches ({thematic}/40) : {', '.join(themes[:4])}")

    if source_query:
        qw = words(source_query)
        overlap = qw & hay_words
        if qw:
            query_score = round(20 * len(overlap) / len(qw))
            if query_score:
                score += query_score
                reasons.append(f"correspondance avec la recherche « {source_query} » ({query_score}/20)")

    last = profile.get("last_video_published_at")
    if last:
        try:
            days = (datetime.now(timezone.utc).date() - datetime.fromisoformat(last).date()).days
            activity = 15 if days <= 30 else 10 if days <= 90 else 5 if days <= 180 else 0
        except ValueError:
            activity = 0
        if activity:
            score += activity
            reasons.append(f"activité récente (+{activity}/15)")
    elif profile.get("videos_sampled"):
        reasons.append("dates de publication indisponibles — activité non scorée")

    if cfg.get("target_countries") and profile.get("country"):
        if profile["country"].lower() in [str(c).lower() for c in cfg["target_countries"]]:
            score += 10
            reasons.append(f"pays cible observé : {profile['country']} (+10)")
    if cfg.get("language") and profile.get("language"):
        if profile["language"].lower().startswith(cfg["language"].lower()):
            score += 5
            reasons.append(f"langue cible observée : {profile['language']} (+5)")

    targets=[str(x).lower() for x in (profile.get("target_languages") or [])]
    lang=(profile.get("language") or "").lower() or None
    if targets:
        if lang and lang in targets: score+=10;reasons.append(f"langue cible marque {lang} (+10, confiance {profile.get('language_confidence') or 0}%)")
        elif lang:
            pen=30 if profile.get("exclude_other_languages") else 12;score-=pen;reasons.append(f"langue {lang} hors cible ({', '.join(targets)}) (-{pen})")
        elif profile.get("exclude_unknown_language"): score-=18;reasons.append("langue indéterminée alors que la marque exclut l'indéterminé (-18)")
        else: reasons.append("langue indéterminée — critère linguistique non scoré")

    minb = min_subs if min_subs is not None else cfg.get("min_subscribers")
    maxb = max_subs if max_subs is not None else cfg.get("max_subscribers")
    subs = profile.get("subscribers")
    if subs is not None and (minb is not None or maxb is not None):
        ok = (minb is None or subs >= int(minb)) and (maxb is None or subs <= int(maxb))
        if ok:
            score += 10
            reasons.append("taille de chaîne dans les bornes choisies (+10)")
        else:
            reasons.append("taille de chaîne hors bornes choisies")
    return max(0,min(100, score)), reasons, sorted(set(themes)), "score local transparent: thématique 40 + requête 20 + activité 15 + locale 15 + taille 10; données absentes=0"


def upsert_influencer(conn: sqlite3.Connection, profile: dict) -> int:
    now = utcnow()
    cid = profile.get("youtube_channel_id")
    handle = profile.get("handle") or ""
    hnorm = handle.lower().lstrip("@") or None
    row = None
    if cid:
        row = conn.execute("SELECT id FROM influencers WHERE youtube_channel_id=?", (cid,)).fetchone()
    if row is None and hnorm:
        row = conn.execute("SELECT id FROM influencers WHERE handle_normalized=?", (hnorm,)).fetchone()
    vals = {
        "youtube_channel_id": cid, "handle_normalized": hnorm, "handle": handle or None,
        "channel_name": profile.get("channel_name") or "chaîne inconnue",
        "channel_url": profile.get("channel_url") or "",
        "description": profile.get("description"), "avatar_url": profile.get("avatar_url"), "banner_url": profile.get("banner_url"),
        "subscribers": profile.get("subscribers"), "subscribers_text": profile.get("subscribers_text"),
        "video_count": profile.get("video_count"), "video_count_text": profile.get("video_count_text"),
        "total_views": profile.get("total_views"), "total_views_text": profile.get("total_views_text"),
        "avg_views": profile.get("avg_views"), "median_views": profile.get("median_views"),
        "min_views": profile.get("min_views"), "max_views": profile.get("max_views"),
        "videos_sampled": profile.get("videos_sampled") or 0,
        "regular_videos_count": profile.get("regular_videos_count") or 0, "short_videos_count": profile.get("short_videos_count") or 0,
        "avg_regular_views": profile.get("avg_regular_views"), "avg_short_views": profile.get("avg_short_views"),
        "last_video_published_at": profile.get("last_video_published_at"),
        "country": profile.get("country"), "language": profile.get("language"), "language_method": profile.get("language_method"), "joined_at_text": profile.get("joined_at_text"),
        "verified": 1 if profile.get("verified") else 0,
        "language_secondary_json": _j(profile.get("language_secondary")), "language_confidence": profile.get("language_confidence"),
        "language_sources_json": json.dumps(profile.get("language_sources") or {}, ensure_ascii=False), "language_analyzed_at": profile.get("language_analyzed_at"),
        "topics_json": _j(profile.get("topics")), "external_links_json": _j(profile.get("external_links")),
        "socials_json": json.dumps(profile.get("socials") or {}, ensure_ascii=False),
        "analysis_status": "complete" if not profile.get("collection_errors") else "partial",
        "analysis_error": "; ".join(profile.get("collection_errors") or [])[:900] or None,
        "last_analyzed_at": now, "updated_at": now,
    }
    if row:
        iid = row["id"]
        assignments = ",".join(f"{k}=?" for k in vals)
        conn.execute(f"UPDATE influencers SET {assignments} WHERE id=?", (*vals.values(), iid))
    else:
        vals.update({"first_seen_at": now, "created_at": now})
        cur = conn.execute(f"INSERT INTO influencers ({','.join(vals)}) VALUES ({','.join('?' for _ in vals)})", tuple(vals.values()))
        iid = cur.lastrowid

    conn.execute(
        """INSERT OR IGNORE INTO influencer_stats_snapshots
        (influencer_id,captured_at,subscribers,video_count,total_views,avg_views,median_views,min_views,max_views,videos_sampled,data_nature,source)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (iid, now, vals["subscribers"], vals["video_count"], vals["total_views"], vals["avg_views"], vals["median_views"],
         vals["min_views"], vals["max_views"], vals["videos_sampled"], "real", "youtube_public"),
    )
    for v in profile.get("videos") or []:
        if not v.get("youtube_video_id"):
            continue
        conn.execute(
            """INSERT INTO influencer_videos
            (influencer_id,youtube_video_id,title,url,thumbnail_url,published_at,published_text,duration_seconds,view_count,like_count,comment_count,description,tags_json,data_nature,fetched_at,is_short,video_format)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(influencer_id,youtube_video_id) DO UPDATE SET title=excluded.title,url=excluded.url,thumbnail_url=excluded.thumbnail_url,
              published_at=excluded.published_at,published_text=excluded.published_text,duration_seconds=excluded.duration_seconds,
              view_count=excluded.view_count,like_count=excluded.like_count,comment_count=excluded.comment_count,
              description=excluded.description,tags_json=excluded.tags_json,fetched_at=excluded.fetched_at,is_short=excluded.is_short,video_format=excluded.video_format""",
            (iid, v.get("youtube_video_id"), v.get("title") or "vidéo", v.get("url") or "", v.get("thumbnail_url"),
             v.get("published_at"), v.get("published_text"), v.get("duration_seconds"), v.get("view_count"),
             v.get("like_count"), v.get("comment_count"), v.get("description"), _j(v.get("tags")), "real", now, 1 if v.get("is_short") else 0, v.get("video_format") or "unknown"),
        )
    for e in profile.get("emails") or []:
        addr = normalize_email(e.get("email") or e.get("email_normalized") or "")
        if not valid_email(addr):
            continue
        conn.execute(
            """INSERT INTO influencer_emails
            (influencer_id,email,email_normalized,source_type,source_url,context_snippet,status,syntax_valid,is_primary,first_seen_at,last_seen_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(influencer_id,email_normalized) DO UPDATE SET last_seen_at=excluded.last_seen_at,
              source_type=excluded.source_type,source_url=excluded.source_url,context_snippet=excluded.context_snippet,
              status=CASE WHEN influencer_emails.status='validated_manual' THEN 'validated_manual' ELSE excluded.status END""",
            (iid, addr, addr, e.get("source_type") or "unknown", e.get("source_url"), e.get("context_snippet"),
             e.get("status") or "found", 1 if e.get("syntax_valid", True) else 0, 0, now, now),
        )
    return iid


def associate_influencer(conn: sqlite3.Connection, project_id: str, influencer_id: int, profile: dict,
                         source_query: str | None = None, min_subs=None, max_subs=None) -> tuple[int, list[str]]:
    settings=get_language_settings(conn,project_id);profile=dict(profile);profile["target_languages"]=settings["target_languages"];profile["exclude_other_languages"]=settings["exclude_other_languages"];profile["exclude_unknown_language"]=settings["exclude_unknown_language"]
    score, reasons, themes, method = compute_relevance(profile, project_id, source_query, min_subs, max_subs)
    now = utcnow()
    conn.execute(
        """INSERT INTO influencer_brand_associations
        (project_id,influencer_id,relevance_score,relevance_method,relevance_reasons_json,themes_json,prospect_status,first_associated_at,updated_at)
        VALUES (?,?,?,?,?,?,?,?,?)
        ON CONFLICT(project_id,influencer_id) DO UPDATE SET relevance_score=excluded.relevance_score,
          relevance_method=excluded.relevance_method,relevance_reasons_json=excluded.relevance_reasons_json,
          themes_json=excluded.themes_json,updated_at=excluded.updated_at""",
        (project_id, influencer_id, score, method, json.dumps(reasons, ensure_ascii=False), json.dumps(themes, ensure_ascii=False), "new", now, now),
    )
    return score, reasons


def decode_json_fields(d: dict) -> dict:
    mapping = {"topics_json": ("topics", []), "external_links_json": ("external_links", []),
               "relevance_reasons_json": ("relevance_reasons", []), "themes_json": ("themes", []),
               "socials_json": ("socials", {}), "config_json": ("config", {}), "errors_json": ("errors", []), "language_secondary_json": ("language_secondary", []), "language_sources_json": ("language_sources", {})}
    for key, (target, default) in mapping.items():
        if key in d:
            d[target] = _loads(d.pop(key), default)
    return d
