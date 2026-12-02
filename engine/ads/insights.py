"""Analyses déterministes inspirées des méthodes Claude Ads.

Ces contrôles ne remplacent pas le jugement de Devin: ils produisent des
observations datées, des entrées manquantes et des pistes réversibles à valider.
Aucune règle universelle de pause, budget ou benchmark n'est appliquée.
"""
from __future__ import annotations

from engine.dedup import upsert_recommendation
from datetime import datetime, timezone
import json
import hashlib


def analyze_account_performance(overview: dict, profitability: dict | None = None) -> dict:
    summary = overview.get("summary") or {}
    rows = overview.get("row_count") or 0
    observations = []
    missing = []
    recommendations = []
    strengths = []
    scope = {"campaign_id": (overview.get("filters") or {}).get("campaign_id", ""),
             "customer_id": (overview.get("customer") or {}).get("customer_id", ""),
             "period": overview.get("period") or {},
             "synced_at": (overview.get("sync") or {}).get("ended_at")}
    def advise(kind, title, reason, priority="moyenne"):
        recommendations.append({"type": kind, "priority": priority, "title": title,
                                "reason": reason, "reversible": True, "mutation": False})
    if not rows:
        observations.append({"severity": "info", "code": "no_delivery_rows",
                             "text": "aucune ligne de diffusion persistée sur la fenêtre demandée"})
        missing.append("impossible d'évaluer CTR, CPA ou ROAS sans diffusion mesurée")
    else:
        if summary.get("clicks", 0) > 0:
            strengths.append(f"{summary['clicks']} clics observés : signal de trafic, pas de rentabilité.")
        if summary.get("conversions", 0) > 0:
            strengths.append(f"{summary['conversions']:g} conversions Google Ads observées (nature à vérifier).")
        if summary.get("cost_micros", 0) > 0 and not summary.get("clicks"):
            observations.append({"severity": "warning", "code": "spend_without_clicks",
                                 "text": "dépense positive sans clic: vérifier diffusion, ciblage et rapports avant toute action"})
        if summary.get("clicks", 0) > 0 and not summary.get("conversions"):
            observations.append({"severity": "info", "code": "no_platform_conversion",
                                 "text": "clics sans conversion Google Ads rapportée; ce constat ne prouve ni échec ni problème de tracking"})
            missing.append("fenêtre de conversion, définition d'action principale et volume mature nécessaires")
            advise("measurement", "Vérifier le suivi et la page de destination", "Des clics sont rapportés sans conversion ; contrôler le délai et le suivi avant de modifier les enchères.", "haute")
        if summary.get("cost_micros", 0) > 0 and not summary.get("clicks"):
            advise("delivery", "Contrôler la diffusion et le ciblage", "Des dépenses sont rapportées sans clic ; vérifier les données avant de poursuivre.", "haute")
        if summary.get("conversions", 0) > 0 and not summary.get("conversions_value"):
            observations.append({"severity": "warning", "code": "conversion_value_missing",
                                 "text": "conversions sans valeur: ROAS plateforme non interprétable"})
        if scope["campaign_id"]:
            missing.append("rentabilité métier par campagne non attribuée ; ROAS Google distinct de la marge réelle")
        if profitability and not profitability.get("comparison", {}).get("reconciled"):
            observations.append({"severity": "critical", "code": "business_reconciliation_missing",
                                 "text": "aucun abonnement payant/revenu business réconcilié: la rentabilité réelle est inconnue"})
            recommendations.append({"type": "measurement", "priority": "haute",
                                    "title": "Mettre en place la réconciliation abonnements payants avant optimisation",
                                    "reversible": True, "mutation": False})
    if rows and summary.get("cost_micros", 0) == 0:
        missing.append("aucune dépense sur la fenêtre — les ratios CPC/CPA ne sont pas significatifs")
    if rows and summary.get("impressions") and not summary.get("clicks"):
        advise("creative", "Relire les annonces et les intentions de recherche", "Impressions sans clic observé ; vérifier le volume et la pertinence avant de conclure.")
    if rows and summary.get("conversions") and summary.get("cost_micros"):
        advise("budget", "Comparer le coût par conversion à votre objectif", "Le CPA Google est calculable, mais une conversion n'est pas nécessairement un abonnement.")
    if not rows:
        advise("monitoring", "Synchroniser les résultats avant de conclure", "Aucune ligne disponible pour cette période.")
    if recommendations == [] and rows:
        recommendations.append({"type": "monitoring", "priority": "moyenne",
                                "title": "Comparer une fenêtre mature avant toute modification",
                                "reversible": True, "mutation": False})
    return {"status": "completed", "data_nature": "derived",
            "methodology": "contrôles Claude Ads adaptés: measurement, monitoring, budget, attribution; aucune mutation",
            "scope": scope, "summary": summary if rows else None, "strengths": strengths,
            "observations": observations, "missing_inputs": missing, "recommendations": recommendations[:3],
            "guardrail": "toute modification reste un brouillon soumis à validation humaine"}


def persist_analysis_recommendations(conn, project_id: str, analysis: dict) -> dict:
    created = []
    for rec in analysis.get("recommendations", []):
        detail = ("Analyse publicitaire déterministe. " + rec["title"] +
                  ". Aucune mutation Google Ads n'est autorisée; préparer un brouillon puis validation humaine.")
        scope = analysis.get("scope") or {}
        if scope.get("campaign_id"):
            # Exact scope key; fuzzy title dedup would merge unrelated campaigns.
            key = hashlib.sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()[:20]
            action_type = "ads_campaign_" + key
            title = rec["title"]
            evidence = json.dumps({"scope": scope, "summary": analysis.get("summary"),
                                   "reason": rec.get("reason", "")}, ensure_ascii=False)
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                existing = conn.execute(
                    "SELECT id FROM recommendations WHERE project_id=? AND action_type=? AND title=?",
                    (project_id, action_type, title)).fetchone()
                if existing:
                    result = {"id": existing[0], "created": False}
                else:
                    now = datetime.now(timezone.utc).isoformat()
                    cur = conn.execute(
                        """INSERT INTO recommendations
                           (project_id, created_at, action_type, title, detail, priority,
                            validation_status, lifecycle, lifecycle_updated_at)
                           VALUES (?,?,?,?,?,?,'pending','en_attente',?)""",
                        (project_id, now, action_type, title, detail + "\\n" + evidence,
                         rec.get("priority", "moyenne"), now))
                    result = {"id": cur.lastrowid, "created": True}
        else:
            result = upsert_recommendation(conn, project_id, rec["title"], "ads_optimization",
                                           detail=detail, priority=rec.get("priority", "moyenne"),
                                           evidence="analyse Claude Ads intégrée")
        created.append({"id": result["id"], "created": result["created"], "title": rec["title"]})
    return {"count": len(created), "recommendations": created}
