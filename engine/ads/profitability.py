"""Suivi honnête de la rentabilité publicitaire et des événements business."""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone

FACT_TYPES = {"signup_free", "paid_subscription", "revenue", "refund"}
SOURCES = {"manual_unverified", "site_backend", "payment_provider", "google_ads"}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def add_conversion_fact(conn: sqlite3.Connection, project_id: str, *, occurred_at: str,
                        fact_type: str, source: str = "manual_unverified", external_id: str = "",
                        campaign_id: str | None = None, value_minor=None, currency: str = "EUR",
                        attribution_note: str = "") -> dict:
    if fact_type not in FACT_TYPES or source not in SOURCES:
        raise ValueError("type ou source de conversion invalide")
    datetime.fromisoformat(occurred_at.replace("Z", "+00:00"))
    if not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValueError("devise invalide")
    if value_minor is not None and (type(value_minor) is not int or not 0 <= value_minor <= 10**12):
        raise ValueError("valeur invalide")
    if external_id and not re.fullmatch(r"[A-Za-z0-9_.:@-]{1,128}", external_id):
        raise ValueError("identifiant externe invalide")
    nature = "manual_unverified" if source == "manual_unverified" else "real"
    cur = conn.execute(
        """INSERT INTO ads_conversion_facts
           (project_id, occurred_at, fact_type, source, external_id, campaign_id, value_minor,
            currency, attribution_note, data_nature, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(project_id, fact_type, source, external_id) DO NOTHING""",
        (project_id, occurred_at, fact_type, source, external_id, campaign_id, value_minor,
         currency, attribution_note[:1000], nature, now_iso()),
    )
    conn.commit()
    return {"created": bool(cur.rowcount), "id": cur.lastrowid, "data_nature": nature}


def profitability_summary(conn: sqlite3.Connection, project_id: str, *, start: str, end: str, customer_id: str | None = None) -> dict:
    sql = """SELECT COALESCE(SUM(clicks),0), COALESCE(SUM(cost_micros),0), COALESCE(SUM(conversions),0),
                  COALESCE(SUM(conversions_value),0), COUNT(*)
           FROM ads_performance_daily WHERE project_id=? AND data_nature='real' AND date BETWEEN ? AND ?"""
    params = [project_id, start, end]
    if customer_id is not None:
        sql += " AND customer_id=?"
        params.append(customer_id)
    perf = conn.execute(sql, params).fetchone()
    clicks, cost, platform_conversions, platform_value, rows_count = perf
    facts = {}
    for row in conn.execute(
        """SELECT fact_type, source, COUNT(*), COALESCE(SUM(value_minor),0) FROM ads_conversion_facts
           WHERE project_id=? AND occurred_at BETWEEN ? AND ? GROUP BY fact_type, source""",
        (project_id, start, end + "T23:59:59"),
    ).fetchall():
        item = facts.setdefault(row[0], {"count": 0, "value_minor": 0, "sources": {}})
        item["count"] += row[2]
        item["value_minor"] += row[3]
        item["sources"][row[1]] = {"count": row[2], "value_minor": row[3]}
    paid = facts.get("paid_subscription", {"count": 0, "value_minor": 0})
    revenue = facts.get("revenue", {"count": 0, "value_minor": 0})
    refunds = facts.get("refund", {"count": 0, "value_minor": 0})
    net_revenue = revenue["value_minor"] - refunds["value_minor"]
    return {
        "project_id": project_id, "period": {"start": start, "end": end}, "data_nature": "real",
        "ads_platform": {"rows": rows_count, "clicks": clicks, "cost_micros": cost,
                         "conversions": platform_conversions, "conversions_value": platform_value,
                         "warning": "conversions rapportées par Google Ads — pas nécessairement des abonnements payants"},
        "business_facts": facts,
        "comparison": {
            "free_signups": facts.get("signup_free", {}).get("count", 0),
            "paid_subscriptions": paid["count"],
            "paid_subscription_value_minor": paid["value_minor"],
            "net_revenue_minor": net_revenue,
            "cost_per_paid_subscription_micros": int(cost / paid["count"]) if paid["count"] else None,
            "roas_business_net": (net_revenue / cost) if cost and net_revenue else None,
            "reconciled": bool(paid["count"] or revenue["count"]),
        },
        "missing": [] if paid["count"] or revenue["count"] else ["aucun événement business payant réconcilié sur la période"],
    }


def tracking_checklist(config: dict) -> list[dict]:
    tracking = (config.get("google_ads") or {}).get("tracking") or {}
    def item(key, title, why):
        state = tracking.get(key, {})
        return {"key": key, "title": title, "status": state.get("status", "missing"),
                "evidence": state.get("evidence"), "why": why,
                "action_required": state.get("status") != "verified"}
    return [
        item("google_conversion_action", "Action de conversion Google Ads distincte", "mesurer l'inscription et/ou l'abonnement sans confondre les définitions"),
        item("consent_mode", "Consent mode et signaux de consentement", "les données refusées ou modélisées ne sont pas des conversions observées"),
        item("deduplication", "ID d'événement et déduplication navigateur/serveur", "éviter le double comptage des mêmes abonnements"),
        item("subscription_reconciliation", "Réconciliation abonnements payants", "relier paiement, annulation/remboursement et revenu accepté"),
        item("attribution_windows", "Fenêtres et modèles d'attribution documentés", "ne pas additionner des définitions incompatibles"),
        item("landing_test", "Test d'un événement réel de bout en bout", "une capture d'écran de configuration n'est pas une preuve de mesure"),
    ]
