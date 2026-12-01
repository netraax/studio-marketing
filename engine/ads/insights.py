"""Analyses déterministes inspirées des méthodes Claude Ads.

Ces contrôles ne remplacent pas le jugement de Devin: ils produisent des
observations datées, des entrées manquantes et des pistes réversibles à valider.
Aucune règle universelle de pause, budget ou benchmark n'est appliquée.
"""
from __future__ import annotations

from engine.dedup import upsert_recommendation


def analyze_account_performance(overview: dict, profitability: dict | None = None) -> dict:
    summary = overview.get("summary") or {}
    rows = overview.get("row_count") or 0
    observations = []
    missing = []
    recommendations = []
    if not rows:
        observations.append({"severity": "info", "code": "no_delivery_rows",
                             "text": "aucune ligne de diffusion persistée sur la fenêtre demandée"})
        missing.append("impossible d'évaluer CTR, CPA ou ROAS sans diffusion mesurée")
    else:
        if summary.get("cost_micros", 0) > 0 and not summary.get("clicks"):
            observations.append({"severity": "warning", "code": "spend_without_clicks",
                                 "text": "dépense positive sans clic: vérifier diffusion, ciblage et rapports avant toute action"})
        if summary.get("clicks", 0) > 0 and not summary.get("conversions"):
            observations.append({"severity": "info", "code": "no_platform_conversion",
                                 "text": "clics sans conversion Google Ads rapportée; ce constat ne prouve ni échec ni problème de tracking"})
            missing.append("fenêtre de conversion, définition d'action principale et volume mature nécessaires")
        if summary.get("conversions", 0) > 0 and not summary.get("conversions_value"):
            observations.append({"severity": "warning", "code": "conversion_value_missing",
                                 "text": "conversions sans valeur: ROAS plateforme non interprétable"})
        if profitability and not profitability.get("comparison", {}).get("reconciled"):
            observations.append({"severity": "critical", "code": "business_reconciliation_missing",
                                 "text": "aucun abonnement payant/revenu business réconcilié: la rentabilité réelle est inconnue"})
            recommendations.append({"type": "measurement", "priority": "haute",
                                    "title": "Mettre en place la réconciliation abonnements payants avant optimisation",
                                    "reversible": True, "mutation": False})
    if rows and summary.get("cost_micros", 0) == 0:
        missing.append("aucune dépense sur la fenêtre — les ratios CPC/CPA ne sont pas significatifs")
    if recommendations == [] and rows:
        recommendations.append({"type": "monitoring", "priority": "moyenne",
                                "title": "Comparer une fenêtre mature avant toute modification",
                                "reversible": True, "mutation": False})
    return {"status": "completed", "data_nature": "derived",
            "methodology": "contrôles Claude Ads adaptés: measurement, monitoring, budget, attribution; aucune mutation",
            "observations": observations, "missing_inputs": missing, "recommendations": recommendations,
            "guardrail": "toute modification reste un brouillon soumis à validation humaine"}


def persist_analysis_recommendations(conn, project_id: str, analysis: dict) -> dict:
    created = []
    for rec in analysis.get("recommendations", []):
        detail = ("Analyse publicitaire déterministe. " + rec["title"] +
                  ". Aucune mutation Google Ads n'est autorisée; préparer un brouillon puis validation humaine.")
        result = upsert_recommendation(conn, project_id, rec["title"], "ads_optimization",
                                       detail=detail, priority=rec.get("priority", "moyenne"),
                                       evidence="analyse Claude Ads intégrée")
        created.append({"id": result["id"], "created": result["created"], "title": rec["title"]})
    return {"count": len(created), "recommendations": created}
