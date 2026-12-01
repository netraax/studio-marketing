"""Estimations financières publicitaires explicitement hypothétiques."""
from __future__ import annotations

from .research import normalize_keyword


def _weighted_bids(rows: list[dict]) -> dict:
    low_total = high_total = weight_total = 0
    equal_count = 0
    low_equal = high_equal = 0
    used = 0
    for row in rows:
        low = row.get("low_top_of_page_bid_micros")
        high = row.get("high_top_of_page_bid_micros")
        if low is None or high is None or low <= 0 or high <= 0:
            continue
        volume = row.get("avg_monthly_searches")
        if volume and volume > 0:
            low_total += low * volume
            high_total += high * volume
            weight_total += volume
        else:
            low_equal += low
            high_equal += high
            equal_count += 1
        used += 1
    low = high = None
    method = None
    if weight_total:
        low, high = low_total / weight_total, high_total / weight_total
        method = "pondéré par volumes estimés disponibles"
    elif equal_count:
        low, high = low_equal / equal_count, high_equal / equal_count
        method = "moyenne non pondérée — volumes indisponibles"
    return {"low_cpc_micros": low, "high_cpc_micros": high, "coverage_count": used, "weighting": method}


def estimate_draft(draft: dict, planner_rows: list[dict]) -> dict:
    """Construire des bornes de calcul, jamais une prévision Google.

    Les enchères haut de page de Keyword Planner servent de proxy documenté du
    CPC possible; les conversions n'existent que si l'utilisateur fournit un
    taux d'hypothèse. Les divisions par zéro restent des inconnues.
    """
    wanted = {}
    for group in draft.get("ad_groups", []):
        for kw in group.get("keywords", []):
            wanted[normalize_keyword(kw.get("text", ""))] = kw.get("text", "")
    indexed = {normalize_keyword(row.get("keyword_text") or row.get("keyword_normalized") or ""): row for row in planner_rows}
    matched = [indexed[key] for key in wanted if key in indexed]
    missing = [text for key, text in wanted.items() if key not in indexed]
    bids = _weighted_bids(matched)
    budget = draft.get("daily_budget_minor")
    result = {
        "nature": "hypothèses de calcul — pas une prévision Google",
        "keyword_count": len(wanted), "matched_keyword_count": len(matched),
        "missing_keywords": missing, "planner_bid_proxy": bids,
        "inputs": {"daily_budget_minor": budget, "assumptions": draft.get("assumptions") or {}},
        "scenarios": None,
        "missing_inputs": [],
    }
    if not budget or bids["low_cpc_micros"] is None:
        result["missing_inputs"].append("enchères Keyword Planner utilisables ou budget quotidien")
        return result
    low_cpc = bids["low_cpc_micros"]
    high_cpc = max(bids["high_cpc_micros"], low_cpc)
    budget_micros = budget * 10_000
    clicks_high = budget_micros / low_cpc
    clicks_low = budget_micros / high_cpc
    assumptions = draft.get("assumptions") or {}
    rate_bps = assumptions.get("conversion_rate_bps")
    contribution = assumptions.get("contribution_minor")
    scenario = {
        "clicks_per_day_low": round(clicks_low, 2),
        "clicks_per_day_high": round(clicks_high, 2),
        "cpc_range_micros": [round(low_cpc), round(high_cpc)],
    }
    if rate_bps:
        conv_low = clicks_low * rate_bps / 10000
        conv_high = clicks_high * rate_bps / 10000
        scenario.update({
            "conversion_rate_bps": rate_bps,
            "conversions_per_day_low": round(conv_low, 3),
            "conversions_per_day_high": round(conv_high, 3),
            "cost_per_conversion_micros_low": round(budget_micros / conv_high) if conv_high else None,
            "cost_per_conversion_micros_high": round(budget_micros / conv_low) if conv_low else None,
        })
        if contribution:
            scenario.update({
                "contribution_minor": contribution,
                "break_even_conversion_rate_bps": round((budget / contribution) / clicks_high * 10000) if clicks_high and contribution else None,
                "daily_contribution_after_ads_minor_low": round(conv_low * contribution - budget),
                "daily_contribution_after_ads_minor_high": round(conv_high * contribution - budget),
            })
    else:
        result["missing_inputs"].append("taux de conversion hypothétique en points de base")
    result["scenarios"] = scenario
    result["caveats"] = [
        "les enchères haut de page ne sont pas le CPC réellement facturé",
        "les conversions Google Ads ne sont pas nécessairement des abonnements payants",
        "attribution, consentement, fraude, remboursements et délais de conversion non inclus",
    ]
    return result
