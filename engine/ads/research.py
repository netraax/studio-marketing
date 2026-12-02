"""Recherche publicitaire Keyword Planner reliée aux preuves SEO locales.

Les volumes, concurrence et enchères sont des estimations Google Ads. Elles ne
sont ni une difficulté SEO, ni une prévision de dépense, ni une recommandation
automatique de lancement.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
from datetime import datetime, timezone

from adapters.claude_seo.scripts import keyword_planner
from engine.dedup import upsert_recommendation


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_keyword(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def _market_ids(language_id, location_id) -> tuple[str, str]:
    values = (str(language_id), str(location_id))
    if any(not re.fullmatch(r"[0-9]{1,10}", value) for value in values):
        raise ValueError("marché Keyword Planner invalide")
    return values


def _int_or_none(value, *, maximum=10**12):
    if value is None:
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if 0 <= number <= maximum else None


def _competition(value) -> str | None:
    if value is None:
        return None
    text = str(value).upper()
    return text if re.fullmatch(r"[A-Z_]{2,30}", text) else None


def _metric_hash(parts: dict) -> str:
    payload = json.dumps(parts, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def persist_keyword_metrics(conn: sqlite3.Connection, project_id: str, ideas: list[dict],
                            *, language_id: str, location_id: str) -> dict:
    language_id, location_id = _market_ids(language_id, location_id)
    if not isinstance(ideas, list) or len(ideas) > 100:
        raise ValueError("liste d'idées Keyword Planner invalide")
    collected = now_iso()
    created = updated = observations = 0
    seen = set()
    with conn:
        for idea in ideas:
            text = idea.get("keyword")
            if not isinstance(text, str) or not text.strip() or len(text) > 200 or any(ord(c) < 32 for c in text):
                continue
            normalized = normalize_keyword(text)
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            metrics = {
                "avg_monthly_searches": _int_or_none(idea.get("avg_monthly_searches")),
                "competition": _competition(idea.get("competition")),
                "competition_index": _int_or_none(idea.get("competition_index"), maximum=100),
                "low_top_of_page_bid_micros": _int_or_none(idea.get("low_top_of_page_bid_micros")),
                "high_top_of_page_bid_micros": _int_or_none(idea.get("high_top_of_page_bid_micros")),
            }
            key = (project_id, normalized, language_id, location_id)
            old = conn.execute(
                """SELECT keyword_text, avg_monthly_searches, competition, competition_index,
                          low_top_of_page_bid_micros, high_top_of_page_bid_micros
                   FROM ads_keyword_metrics WHERE project_id=? AND keyword_normalized=? AND language_id=? AND location_id=?""",
                key,
            ).fetchone()
            values = (project_id, normalized, text.strip(), language_id, location_id,
                      metrics["avg_monthly_searches"], metrics["competition"], metrics["competition_index"],
                      metrics["low_top_of_page_bid_micros"], metrics["high_top_of_page_bid_micros"], collected, "real")
            if old is None:
                conn.execute(
                    """INSERT INTO ads_keyword_metrics
                       (project_id, keyword_normalized, keyword_text, language_id, location_id,
                        avg_monthly_searches, competition, competition_index,
                        low_top_of_page_bid_micros, high_top_of_page_bid_micros, collected_at, data_nature)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                    values,
                )
                created += 1
            else:
                previous = {
                    "avg_monthly_searches": old[1], "competition": old[2], "competition_index": old[3],
                    "low_top_of_page_bid_micros": old[4], "high_top_of_page_bid_micros": old[5],
                }
                if previous != metrics or old[0] != text.strip():
                    conn.execute(
                        """UPDATE ads_keyword_metrics SET keyword_text=?, avg_monthly_searches=?, competition=?,
                           competition_index=?, low_top_of_page_bid_micros=?, high_top_of_page_bid_micros=?,
                           collected_at=? WHERE project_id=? AND keyword_normalized=? AND language_id=? AND location_id=?""",
                        (text.strip(), metrics["avg_monthly_searches"], metrics["competition"], metrics["competition_index"],
                         metrics["low_top_of_page_bid_micros"], metrics["high_top_of_page_bid_micros"], collected, *key),
                    )
                    updated += 1
            digest = _metric_hash(metrics)
            cur = conn.execute(
                """INSERT OR IGNORE INTO ads_keyword_observations
                   (project_id, keyword_normalized, keyword_text, language_id, location_id,
                    avg_monthly_searches, competition, competition_index,
                    low_top_of_page_bid_micros, high_top_of_page_bid_micros, metric_hash, collected_at, data_nature)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (project_id, normalized, text.strip(), language_id, location_id,
                 metrics["avg_monthly_searches"], metrics["competition"], metrics["competition_index"],
                 metrics["low_top_of_page_bid_micros"], metrics["high_top_of_page_bid_micros"], digest, collected, "real"),
            )
            observations += cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
    return {"created": created, "updated": updated, "observations": observations, "keywords": len(seen), "collected_at": collected}


def refresh_keyword_research(conn: sqlite3.Connection, config: dict, *, seeds: list[str] | None = None,
                             limit: int = 100) -> dict:
    settings = config.get("keyword_discovery") or {}
    language_id, location_id = _market_ids(settings.get("language_id", ""), settings.get("location_id", ""))
    chosen = seeds if seeds is not None else settings.get("seeds")
    from engine.ads.google_api import resolve_customer_id
    try:
        account = resolve_customer_id(config)
    except (RuntimeError, ValueError) as exc:
        return {"status": "blocked", "reason": str(exc), "created": 0, "updated": 0, "observations": 0, "keywords": 0}
    result = keyword_planner.generate_keyword_ideas(chosen, language_id, location_id, limit=limit, customer_id=account)
    if result.get("status") != "completed":
        return {"status": result.get("status", "error"), "reason": result.get("reason"), "created": 0,
                "updated": 0, "observations": 0, "keywords": 0}
    stored = persist_keyword_metrics(
        conn, config["project_id"], result.get("ideas", []),
        language_id=language_id, location_id=location_id)
    return {"status": "completed", "received": len(result.get("ideas", [])),
            "language_id": language_id, "location_id": location_id, **stored}


def seo_metrics(conn: sqlite3.Connection, project_id: str) -> tuple[dict, dict | None]:
    """Métriques GSC 28j normalisées par requête, sans mélanger fixtures."""
    period = conn.execute(
        """SELECT start_date, end_date FROM gsc_stats
           WHERE project_id=? AND dimensions='query,page' AND data_nature='real'
           ORDER BY end_date DESC LIMIT 1""",
        (project_id,),
    ).fetchone()
    if not period:
        return {}, None
    rows = conn.execute(
        """SELECT dimension_keys, clicks, impressions, position FROM gsc_stats
           WHERE project_id=? AND dimensions='query,page' AND data_nature='real'
             AND start_date=? AND end_date=?""",
        (project_id, period[0], period[1]),
    ).fetchall()
    by_keyword: dict = {}
    pages: dict = {}
    for row in rows:
        parts = row[0].split("|", 1)
        query = normalize_keyword(parts[0])
        if not query:
            continue
        item = by_keyword.setdefault(query, {"clicks": 0, "impressions": 0, "_wpos": 0.0})
        item["clicks"] += int(row[1] or 0)
        item["impressions"] += int(row[2] or 0)
        item["_wpos"] += float(row[3] or 0) * int(row[2] or 0)
        if len(parts) > 1 and parts[1]:
            pages.setdefault(query, set()).add(parts[1])
    out = {}
    for key, item in by_keyword.items():
        impressions = item["impressions"]
        out[key] = {
            "clicks": item["clicks"], "impressions": impressions,
            "ctr": (item["clicks"] / impressions) if impressions else None,
            "position": (item["_wpos"] / impressions) if impressions else None,
            "pages": sorted(pages.get(key, set())),
        }
    return out, {"start": period[0], "end": period[1]}


def keyword_research_rows(conn: sqlite3.Connection, project_id: str, *, language_id=None, location_id=None) -> dict:
    planner_rows = [dict(r) for r in conn.execute(
        """SELECT * FROM ads_keyword_metrics WHERE project_id=? AND data_nature='real'""",
        (project_id,),
    ).fetchall()]
    if language_id is not None or location_id is not None:
        language_id, location_id = _market_ids(language_id, location_id)
        planner_rows = [r for r in planner_rows if str(r["language_id"]) == language_id
                        and str(r["location_id"]) == location_id]
    seo, period = seo_metrics(conn, project_id)
    opportunities = {}
    for row in conn.execute(
        """SELECT query, type, status, score, evidence_json FROM opportunities
           WHERE project_id=? AND status != 'rejected'""",
        (project_id,),
    ).fetchall():
        key = normalize_keyword(row[0] or "")
        if key and key not in opportunities:
            evidence = {}
            try:
                evidence = json.loads(row[4] or "{}")
            except (TypeError, json.JSONDecodeError):
                pass
            opportunities[key] = {"type": row[1], "status": row[2], "score": row[3], "evidence": evidence}
    planner = {row["keyword_normalized"]: row for row in planner_rows}
    keys = sorted(set(planner) | set(seo) | set(opportunities))
    rows = []
    for key in keys:
        p = planner.get(key)
        s = seo.get(key)
        o = opportunities.get(key)
        relation = "planner_et_seo" if p and s else "planner_sans_preuve_seo" if p else "seo_sans_donnee_planner" if s else "opportunite_seo_sans_planner"
        rows.append({
            "keyword": (p or {}).get("keyword_text") or key,
            "keyword_normalized": key,
            "planner": None if not p else {
                "avg_monthly_searches": p["avg_monthly_searches"],
                "competition": p["competition"],
                "competition_index": p["competition_index"],
                "low_top_of_page_bid_micros": p["low_top_of_page_bid_micros"],
                "high_top_of_page_bid_micros": p["high_top_of_page_bid_micros"],
                "collected_at": p["collected_at"],
                "language_id": p["language_id"],
                "location_id": p["location_id"],
            },
            "seo": s,
            "seo_opportunity": o,
            "relation": relation,
            "caution": "estimations Keyword Planner distinctes des impressions et positions GSC réelles",
        })
    def sort_key(row):
        volume = (row["planner"] or {}).get("avg_monthly_searches") or 0
        imps = (row["seo"] or {}).get("impressions") or 0
        both = 1 if row["relation"] == "planner_et_seo" else 0
        return (-both, -volume, -imps, row["keyword_normalized"])
    rows.sort(key=sort_key)
    return {"project_id": project_id, "rows": rows, "seo_period": period, "data_nature": "real",
            "planner_count": len(planner_rows), "seo_count": len(seo),
            "methodology": "jointure par requête normalisée; aucune équivalence volume publicitaire/impressions SEO n'est supposée"}


def create_keyword_recommendations(conn: sqlite3.Connection, project_id: str, keywords: list[str]) -> dict:
    if not isinstance(keywords, list) or not 1 <= len(keywords) <= 10:
        raise ValueError("1 à 10 mots-clés à recommander")
    data = keyword_research_rows(conn, project_id)
    by_key = {row["keyword_normalized"]: row for row in data["rows"]}
    created = []
    for raw in keywords:
        key = normalize_keyword(raw if isinstance(raw, str) else "")
        row = by_key.get(key)
        if not row:
            raise ValueError(f"mot-clé absent des données réelles: {raw}")
        planner = row.get("planner") or {}
        seo = row.get("seo") or {}
        volume = planner.get("avg_monthly_searches")
        low = planner.get("low_top_of_page_bid_micros")
        high = planner.get("high_top_of_page_bid_micros")
        detail = (
            f"Mot-clé « {row['keyword']} ». Keyword Planner: volume mensuel estimé "
            f"{volume if volume is not None else 'indisponible'}, concurrence {planner.get('competition') or 'indisponible'}, "
            f"enchères haut de page estimées {low if low is not None else '—'} à {high if high is not None else '—'} micros. "
            f"SEO 28j: {seo.get('impressions', 0)} impressions, {seo.get('clicks', 0)} clics. "
            "Ces données sont des estimations/observations, pas une promesse de rentabilité. "
            "Préparer un brouillon Search en validation humaine; aucune campagne réelle sans autorisation d'écriture explicite."
        )
        result = upsert_recommendation(
            conn, project_id,
            f"Évaluer une campagne Google Search sur « {row['keyword']} »",
            "ads_campaign", detail=detail,
            priority="haute" if row["relation"] == "planner_et_seo" else "moyenne",
            evidence="recommandation publicitaire générée depuis la recherche Keyword Planner/SEO",
        )
        created.append({"keyword": row["keyword"], "recommendation_id": result["id"], "created": result["created"]})
    return {"status": "completed", "recommendations": created, "count": len(created)}
