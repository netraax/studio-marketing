"""Synchronisation et lecture persistante des performances Google Ads.

La seule source distante est l'API officielle en lecture seule. Les lignes sont
historisées par jour/campagne sans doublon; les absences de diffusion restent
explicites et ne sont jamais transformées en zéros inventés.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta, timezone

from .google_api import fetch_campaign_performance, resolve_customer_id

METRICS = ("impressions", "clicks", "cost_micros", "conversions", "conversions_value")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _enrich(aggregate: dict) -> dict:
    cost = aggregate.get("cost_micros", 0)
    clicks = aggregate.get("clicks", 0)
    conversions = aggregate.get("conversions", 0.0)
    value = aggregate.get("conversions_value", 0.0)
    impressions = aggregate.get("impressions", 0)
    return {
        **{key: aggregate.get(key, 0) for key in METRICS},
        "ctr": (clicks / impressions) if impressions else None,
        "average_cpc_micros": int(cost / clicks) if clicks else None,
        "cost_per_conversion_micros": int(cost / conversions) if conversions else None,
        "roas": (value / (cost / 1_000_000)) if cost else None,
    }


def _clean_row(row: dict, *, project_id: str, customer_id: str, collected_at: str) -> tuple:
    for key in ("campaign_id", "date"):
        if not isinstance(row.get(key), str) or not row[key]:
            raise ValueError(f"ligne Google Ads invalide: {key} manquant")
    date.fromisoformat(row["date"])
    return (
        project_id,
        customer_id,
        str(row["campaign_id"]),
        str(row.get("campaign_name") or ""),
        str(row.get("campaign_status") or ""),
        row["date"],
        int(row.get("impressions") or 0),
        int(row.get("clicks") or 0),
        int(row.get("cost_micros") or 0),
        float(row.get("conversions") or 0.0),
        float(row.get("conversions_value") or 0.0),
        collected_at,
        "real",
    )


def persist_performance(conn: sqlite3.Connection, project_id: str, payload: dict) -> dict:
    """Persiste un résultat réel du connecteur. Idempotent par clé naturelle.

    Google peut restater une métrique: la ligne unique est alors mise à jour,
    mais jamais dupliquée. L'historique de synchronisation est conservé dans
    ads_sync_runs.
    """
    if payload.get("status") != "completed" or payload.get("data_nature") != "real":
        raise ValueError("seule une collecte Google Ads réelle complète peut être persistée")
    customer = payload.get("customer") or {}
    customer_id = str(customer.get("customer_id") or "")
    if not customer_id:
        raise ValueError("compte Google Ads absent de la collecte")
    rows = payload.get("rows")
    if not isinstance(rows, list):
        raise ValueError("lignes journalières absentes de la collecte")
    collected_at = now_iso()
    upserted = 0
    with conn:
        for row in rows:
            clean = _clean_row(row, project_id=project_id, customer_id=customer_id, collected_at=collected_at)
            conn.execute(
                """INSERT INTO ads_performance_daily
                   (project_id, customer_id, campaign_id, campaign_name, campaign_status, date,
                    impressions, clicks, cost_micros, conversions, conversions_value, collected_at, data_nature)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(project_id, customer_id, campaign_id, date, data_nature) DO UPDATE SET
                     campaign_name=excluded.campaign_name,
                     campaign_status=excluded.campaign_status,
                     impressions=excluded.impressions,
                     clicks=excluded.clicks,
                     cost_micros=excluded.cost_micros,
                     conversions=excluded.conversions,
                     conversions_value=excluded.conversions_value,
                     collected_at=excluded.collected_at""",
                clean,
            )
            upserted += 1
    return {"customer_id": customer_id, "row_count": len(rows), "upserted_count": upserted, "collected_at": collected_at}


def sync_project_performance(conn: sqlite3.Connection, project_id: str, config: dict, *, days: int = 30) -> dict:
    """Collecte distante lecture seule puis persistance locale, journalisée."""
    if type(days) is not int or not 1 <= days <= 365:
        raise ValueError("période de 1 à 365 jours requise")
    started = now_iso()
    cur = conn.execute(
        """INSERT INTO ads_sync_runs (project_id, started_at, days, status, data_nature)
           VALUES (?,?,?,?, 'real')""",
        (project_id, started, days, "running"),
    )
    sync_id = cur.lastrowid
    conn.commit()
    try:
        if config.get("project_id") != project_id:
            raise ValueError("configuration hors projet")
        expected = resolve_customer_id(config)
        payload = fetch_campaign_performance(config, days=days)
        if payload.get("status") != "completed":
            raise RuntimeError(payload.get("reason") or "collecte Google Ads incomplète")
        if str((payload.get("customer") or {}).get("customer_id")) != expected:
            raise ValueError("compte retourne different du compte projet")
        stored = persist_performance(conn, project_id, payload)
        customer = payload.get("customer") or {}
        conn.execute(
            """UPDATE ads_sync_runs SET ended_at=?, status='completed', customer_id=?,
               customer_json=?, row_count=?, upserted_count=? WHERE id=?""",
            (now_iso(), stored["customer_id"], json.dumps(customer, ensure_ascii=False),
             stored["row_count"], stored["upserted_count"], sync_id),
        )
        conn.commit()
        return {"status": "completed", "sync_id": sync_id, "customer": customer,
                "period": payload.get("period"), **stored}
    except Exception as exc:
        message = str(exc).splitlines()[0][:240]
        conn.execute(
            "UPDATE ads_sync_runs SET ended_at=?, status='error', error=? WHERE id=?",
            (now_iso(), message, sync_id),
        )
        conn.commit()
        return {"status": "error", "sync_id": sync_id, "error": message, "row_count": 0, "upserted_count": 0}


def latest_sync(conn: sqlite3.Connection, project_id: str, *, customer_id: str | None = None) -> dict | None:
    sql = "SELECT * FROM ads_sync_runs WHERE project_id=? AND status='completed'"
    params = [project_id]
    if customer_id is not None:
        sql += " AND customer_id=?"
        params.append(customer_id)
    row = conn.execute(sql + " ORDER BY started_at DESC LIMIT 1", params).fetchone()
    if not row:
        return None
    data = dict(row)
    try:
        data["customer"] = json.loads(data.pop("customer_json") or "{}")
    except (TypeError, json.JSONDecodeError):
        data["customer"] = {}
    return data


def _period(days: int, start: str | None, end: str | None) -> tuple[str, str]:
    if start or end:
        if not start or not end:
            raise ValueError("start et end doivent être fournis ensemble")
        first, last = date.fromisoformat(start), date.fromisoformat(end)
    else:
        if type(days) is not int or not 1 <= days <= 365:
            raise ValueError("période de 1 à 365 jours requise")
        last = date.today()
        first = last - timedelta(days=days - 1)
    if first > last or (last - first).days > 365:
        raise ValueError("fenêtre invalide (365 jours maximum)")
    return first.isoformat(), last.isoformat()


def load_performance(conn: sqlite3.Connection, project_id: str, *, days: int = 30,
                     start: str | None = None, end: str | None = None,
                     campaign_id: str | None = None, customer_id: str | None = None) -> dict:
    """Vue strictement issue de SQLite; aucun appel réseau."""
    first, last = _period(days, start, end)
    sync = latest_sync(conn, project_id, customer_id=customer_id)
    customer = (sync or {}).get("customer") or {}
    account = customer_id if customer_id is not None else customer.get("customer_id")
    params: list = [project_id, first, last]
    sql = """SELECT * FROM ads_performance_daily
             WHERE project_id=? AND data_nature='real' AND date BETWEEN ? AND ?"""
    sql += " AND customer_id=?"
    params.append(str(account or ""))
    if campaign_id:
        sql += " AND campaign_id=?"
        params.append(campaign_id)
    sql += " ORDER BY date, campaign_id"
    rows = [dict(r) for r in conn.execute(sql, tuple(params)).fetchall()]

    campaigns: dict = {}
    series: dict = {}
    for row in rows:
        item = {key: row[key] for key in METRICS}
        for bucket, key in ((campaigns, row["campaign_id"]), (series, row["date"])):
            aggregate = bucket.setdefault(key, {metric: 0 for metric in METRICS})
            for metric in METRICS:
                aggregate[metric] += item[metric]
        campaigns[row["campaign_id"]]["campaign_name"] = row["campaign_name"] or ""
        campaigns[row["campaign_id"]]["campaign_status"] = row["campaign_status"] or ""

    summary = {metric: sum(row[metric] for row in rows) for metric in METRICS}
    campaign_rows = []
    for cid, aggregate in campaigns.items():
        campaign_rows.append({
            "campaign_id": cid,
            "campaign_name": aggregate.get("campaign_name", ""),
            "campaign_status": aggregate.get("campaign_status", ""),
            **_enrich(aggregate),
        })
    campaign_rows.sort(key=lambda item: (-item["cost_micros"], item["campaign_name"]))
    daily_rows = [{"date": day, **_enrich(values)} for day, values in sorted(series.items())]

    campaign_sql = """SELECT DISTINCT campaign_id, campaign_name, campaign_status FROM ads_performance_daily
                     WHERE project_id=? AND data_nature='real'"""
    campaign_params = [project_id]
    campaign_sql += " AND customer_id=?"
    campaign_params.append(str(account or ""))
    all_campaigns = [dict(r) for r in conn.execute(
        campaign_sql + " ORDER BY campaign_name", campaign_params).fetchall()]
    empty_reason = None
    if not rows:
        empty_reason = ("aucune ligne synchronisée sur cette fenêtre" if sync
                        else "aucune synchronisation Google Ads persistée")
    return {
        "status": "completed",
        "data_nature": "real",
        "source": "sqlite",
        "customer": customer,
        "period": {"start": first, "end": last, "days": (date.fromisoformat(last) - date.fromisoformat(first)).days + 1},
        "summary": _enrich(summary),
        "campaigns": campaign_rows,
        "available_campaigns": all_campaigns,
        "daily": daily_rows,
        "row_count": len(rows),
        "empty_reason": empty_reason,
        "sync": sync,
        "filters": {"campaign_id": campaign_id or "", "start": first, "end": last},
    }

