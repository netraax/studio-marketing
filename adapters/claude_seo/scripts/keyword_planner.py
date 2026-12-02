"""Google Ads Keyword Planner, portage sélectif Claude SEO (MIT).

Source: AgriciDaniel/claude-seo, scripts/keyword_planner.py,
commit 5d7d85ef32ade08dd4265cb678af8357ca6e6098.
Copyright (c) 2026 agricidaniel. Voir ../LICENSE-upstream.txt.
Adaptations: configuration Ads indépendante de GSC, idées seulement, bornes,
aucun identifiant dans les résultats, aucune opération de mutation Ads.
"""
from __future__ import annotations

import importlib.metadata
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def ads_config_path() -> Path:
    return Path(os.environ.get(
        "MARKETING_STUDIO_ADS_CONFIG",
        str(Path.home() / ".config" / "marketing-studio" / "google-ads.yaml"),
    )).expanduser().resolve()


def configuration_status() -> dict:
    try:
        path = ads_config_path()
        if path.is_relative_to(ROOT):
            return {"available": False, "reason": "configuration Ads interdite dans le dépôt"}
        if not path.is_file():
            return {"available": False, "reason": "fichier Google Ads local absent"}
        customer = os.environ.get("MARKETING_STUDIO_ADS_CUSTOMER_ID", "").replace("-", "").strip()
        if customer and (len(customer) != 10 or not customer.isascii() or not customer.isdigit()):
            return {"available": False, "reason": "identifiant client Ads local invalide"}
        importlib.metadata.version("google-ads")
    except importlib.metadata.PackageNotFoundError:
        return {"available": False, "reason": "dépendance optionnelle google-ads absente"}
    except (OSError, ValueError):
        return {"available": False, "reason": "configuration Ads locale inaccessible"}
    return {"available": True, "reason": "configuration présente — connexion non vérifiée"}


def generate_keyword_ideas(seeds: list[str], language_id: str, location_id: str,
                           limit: int = 100, *, customer_id: str | None = None) -> dict:
    if (not isinstance(seeds, list) or not 1 <= len(seeds) <= 10
            or any(not isinstance(seed, str) or not seed.strip() or len(seed) > 80
                   or any(ord(char) < 32 for char in seed) for seed in seeds)):
        raise ValueError("1 à 10 expressions métier valides maximum")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("1 à 100 résultats maximum")
    if any(not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,10}", value)
           for value in (language_id, location_id)):
        raise ValueError("identifiants langue et zone Google Ads invalides")
    status = configuration_status()
    if not status["available"]:
        return {"status": "blocked", "reason": status["reason"], "ideas": []}
    try:
        from google.ads.googleads.client import GoogleAdsClient

        client = GoogleAdsClient.load_from_storage(path=str(ads_config_path()))
        service = client.get_service("KeywordPlanIdeaService")
        request = client.get_type("GenerateKeywordIdeasRequest")
        from engine.ads.google_api import normalize_customer_id
        customer = normalize_customer_id(customer_id)
        if not customer:
            return {"status": "blocked", "reason": "compte Keyword Planner explicite requis", "ideas": []}
        request.customer_id = customer
        request.language = f"languageConstants/{language_id}"
        request.geo_target_constants.append(f"geoTargetConstants/{location_id}")
        request.keyword_plan_network = client.enums.KeywordPlanNetworkEnum.GOOGLE_SEARCH
        request.include_adult_keywords = False
        request.page_size = limit
        request.keyword_seed.keywords.extend(seeds)
        response = service.generate_keyword_ideas(request=request, retry=None, timeout=30)
        ideas = []
        for idea in response:
            metrics = idea.keyword_idea_metrics
            volume = int(metrics.avg_monthly_searches or 0)
            competition = getattr(metrics, "competition", None)
            competition_name = getattr(competition, "name", None)
            if competition_name is None and competition is not None:
                competition_name = str(competition)
            ideas.append({
                "keyword": idea.text,
                "avg_monthly_searches": volume if volume > 0 else None,
                "competition": competition_name or None,
                "competition_index": getattr(metrics, "competition_index", None),
                "low_top_of_page_bid_micros": getattr(metrics, "low_top_of_page_bid_micros", None),
                "high_top_of_page_bid_micros": getattr(metrics, "high_top_of_page_bid_micros", None),
            })
            if len(ideas) >= limit:
                break
        return {"status": "completed", "ideas": ideas}
    except Exception as exc:
        # Ne jamais retourner message/trace/credentials du SDK (même en cas d'erreur).
        return {"status": "error", "reason": f"Google Ads : {type(exc).__name__}; vérifier les accès et quotas",
                "ideas": []}
