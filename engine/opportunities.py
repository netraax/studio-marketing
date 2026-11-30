"""Scoring des opportunites SEO — methodologie documentee.

Sources de la methode (voir docs/UPSTREAM_SOURCES.md) :
- recette content-opportunities de mcp-gsc (MIT) : positions 5-20, impressions
  elevees, CTR faible — score = impressions x (ctr_attendu - ctr_reel)
- formule open-seo (MIT, concept) : 50% demande + 30% valeur business + 20% atteignabilite
  (la valeur business GA4 est indisponible sans GA4 — non utilisee au MVP,
   la demande et l'atteignabilite sont reponderes et DOCUMENTEES comme telles)

REGLES :
- aucune heuristique presentee comme certitude : chaque score expose sa decomposition
- les fixtures produisent des opportunites marquee fixture
- positions 5-20 = zone documentee d'opportunite (visibilite existante, potentiel page 1)
"""

from __future__ import annotations

from math import log1p

# CTR organique moyen observe par position (etudes publiques type Advanced Web Ranking —
# approximation documentee, PAS une verite Google). Utilise uniquement pour estimer
# le GAP de CTR, jamais comme prediction.
CTR_REFERENCE = {1: 0.28, 2: 0.15, 3: 0.09, 4: 0.06, 5: 0.045, 6: 0.035, 7: 0.028,
                 8: 0.022, 9: 0.018, 10: 0.015}


def ctr_reference(position: float) -> float:
    """CTR de reference interpole pour une position moyenne. Heuristique documentee."""
    if position is None or position <= 0:
        return 0.0
    if position <= 10:
        low = int(position)
        high = min(low + 1, 10)
        frac = position - low
        return CTR_REFERENCE.get(low, 0.015) * (1 - frac) + CTR_REFERENCE.get(high, 0.012) * frac
    if position <= 20:
        return 0.01  # page 2 basse
    return 0.005


def score_row(row: dict) -> dict | None:
    """Score une ligne query/page GSC. Retourne None si pas d'opportunite.

    Decomposition explicite :
    - demande : impressions log1p normalisees (0-1 sur le lot, fait par rank_opportunities)
    - atteignabilite : (20 - position) / 15 pour positions 5-20 (0 a 1)
    - ctr_gap : impressions x max(0, ctr_reference - ctr_reel) = clics manquants estimes
    """
    keys = row.get("keys") or []
    position = row.get("position")
    impressions = row.get("impressions") or 0
    ctr = (row.get("ctr") or 0) / 100.0  # gsc_query donne le ctr en pourcentage

    if position is None or impressions < 20:
        return None
    if not (3.0 <= position <= 25.0):
        return None

    reachability = max(0.0, min(1.0, (20.0 - position) / 15.0))
    gap = impressions * max(0.0, ctr_reference(position) - ctr)

    opp_type = "ctr_gap" if gap > 0 and position <= 10 else "quick_win"
    return {
        "query": keys[0] if keys else None,
        "page_url": keys[1] if len(keys) > 1 else None,
        "position": position,
        "impressions": impressions,
        "clicks": row.get("clicks", 0),
        "ctr_percent": round(ctr * 100, 2),
        "type": opp_type,
        "score_parts": {
            "reachability": round(reachability, 3),
            "ctr_gap_estime": round(gap, 2),
            "demande_log": round(log1p(impressions), 3),
        },
        "note": "heuristique — pas une prediction ; ctr_reference est une approximation documentee",
    }


def rank_opportunities(rows: list[dict], data_nature: str) -> list[dict]:
    """Score et classe les opportunites d'un lot de lignes GSC.

    Score final = 65% demande_normalisee + 35% atteignabilite (repondere documente,
    valeur business GA4 absente au MVP) + bonus ctr_gap.
    Les resultats portent data_nature en evidence.
    """
    scored = []
    for row in rows:
        s = score_row(row)
        if s:
            scored.append(s)
    if not scored:
        return []

    max_demand = max(s["score_parts"]["demande_log"] for s in scored) or 1.0
    max_gap = max(s["score_parts"]["ctr_gap_estime"] for s in scored) or 1.0

    for s in scored:
        demand_norm = s["score_parts"]["demande_log"] / max_demand
        gap_norm = s["score_parts"]["ctr_gap_estime"] / max_gap if max_gap else 0
        s["score"] = round(100 * (
            0.45 * demand_norm + 0.30 * s["score_parts"]["reachability"] + 0.25 * gap_norm
        ), 1)
        s["score_parts"]["demande_norm"] = round(demand_norm, 3)
        s["score_parts"]["ctr_gap_norm"] = round(gap_norm, 3)
        s["confidence"] = "faible" if data_nature == "fixture" else (
            "moyenne" if s["impressions"] >= 100 else "faible")
        s["data_nature"] = data_nature

    scored.sort(key=lambda s: -s["score"])
    return scored
