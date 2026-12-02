"""Google Ads API integration for Marketing Studio.

Read-only first implementation. Credentials stay outside the repository and are
never returned in API responses. No campaign mutation is implemented here.
"""
from __future__ import annotations

import importlib.metadata
import os
import re
from datetime import date, timedelta
from pathlib import Path

import yaml

from adapters.claude_seo.scripts.keyword_planner import ads_config_path, ROOT


class GoogleAdsConfigurationError(RuntimeError):
    pass


def normalize_customer_id(value) -> str:
    if value is None:
        return ""
    customer = str(value).replace("-", "").strip()
    if not re.fullmatch(r"[0-9]{10}", customer):
        raise ValueError("Customer ID Google Ads invalide: 10 chiffres attendus")
    return customer


def authentication_status() -> dict:
    try:
        path = ads_config_path()
        if path.is_relative_to(ROOT):
            return {"available": False, "reason": "configuration Ads interdite dans le dépôt"}
        if not path.is_file():
            return {"available": False, "reason": "fichier Google Ads local absent"}
        importlib.metadata.version("google-ads")
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(data, dict):
            return {"available": False, "reason": "configuration Google Ads YAML invalide"}
        key_path = data.get("json_key_file_path")
        if key_path:
            key_file = Path(str(key_path)).expanduser()
            if key_file.is_relative_to(ROOT):
                return {"available": False, "reason": "clé service account interdite dans le dépôt"}
            if not key_file.is_file():
                return {"available": False, "reason": "clé service account introuvable"}
            method = "service_account"
        elif all(data.get(key) for key in ("client_id", "client_secret", "refresh_token")):
            method = "oauth_refresh_token"
        elif data.get("use_application_default_credentials"):
            method = "application_default_credentials"
        else:
            return {"available": False, "reason": "aucune méthode OAuth Google Ads complète"}
        return {
            "available": True,
            "method": method,
            "config_path": str(path),
            "reason": "authentification configurée — connexion à vérifier",
        }
    except importlib.metadata.PackageNotFoundError:
        return {"available": False, "reason": "dépendance optionnelle google-ads absente"}
    except (OSError, ValueError, yaml.YAMLError):
        return {"available": False, "reason": "configuration Google Ads locale illisible"}


def load_client():
    status = authentication_status()
    if not status["available"]:
        raise GoogleAdsConfigurationError(status["reason"])
    try:
        from google.ads.googleads.client import GoogleAdsClient
        return GoogleAdsClient.load_from_storage(path=str(ads_config_path()))
    except GoogleAdsConfigurationError:
        raise
    except Exception as exc:
        raise GoogleAdsConfigurationError(f"initialisation Google Ads impossible ({type(exc).__name__})") from exc


def list_accessible_customers() -> list[str]:
    client = load_client()
    response = client.get_service("CustomerService").list_accessible_customers()
    customers = []
    for resource_name in response.resource_names:
        customer = str(resource_name).rsplit("/", 1)[-1]
        if re.fullmatch(r"[0-9]{10}", customer):
            customers.append(customer)
    return customers


def configured_customer_id(project_config: dict | None = None) -> str:
    settings = (project_config or {}).get("google_ads") or {}
    configured = settings.get("customer_id")
    return normalize_customer_id(configured) if configured else ""


def resolve_customer_id(project_config: dict | None = None) -> str:
    configured = configured_customer_id(project_config)
    if configured:
        project = (project_config or {}).get("project_id")
        if project:
            # Refuse the same advertising account assigned to another project.
            for path in (ROOT / "clients").glob("*/config.json"):
                if path.parent.name == project:
                    continue
                import json
                other = json.loads(path.read_text(encoding="utf-8"))
                if configured_customer_id(other) == configured:
                    raise GoogleAdsConfigurationError("Compte Google Ads deja associe a un autre projet")
        return configured
    raise GoogleAdsConfigurationError("Compte Google Ads non configure explicitement pour ce projet")


def public_error(exc: Exception) -> str:
    text = str(exc).splitlines()[0] if str(exc) else ""
    text = re.sub(r"(Bearer|token|key|secret)=?\S+", r"\1=<masqué>", text, flags=re.IGNORECASE)
    if len(text) > 180:
        text = text[:177] + "..."
    return f"{type(exc).__name__}: {text or 'erreur Google Ads'}"


def test_connection(project_config: dict | None = None) -> dict:
    auth = authentication_status()
    if not auth["available"]:
        return {"status": "blocked", "reason": auth["reason"], "authentication": auth}
    try:
        customers = list_accessible_customers()
        result = {
            "status": "completed",
            "data_nature": "real",
            "read_only": True,
            "api_operation": "CustomerService.ListAccessibleCustomers",
            "authentication": {k: auth[k] for k in ("available", "method", "reason")},
            "accessible_count": len(customers),
            "customers": [{"customer_id": customer, "resource_name": f"customers/{customer}"} for customer in customers],
        }
        try:
            result["selected_customer_id"] = resolve_customer_id(project_config)
            result["selection"] = "explicit_project_account"
        except (RuntimeError, ValueError) as exc:
            result["selection"] = "manual_configuration_required"
            result["selection_reason"] = str(exc)
        return result
    except Exception as exc:
        return {"status": "error", "data_nature": "real", "read_only": True, "reason": public_error(exc), "authentication": auth}


def _enum_name(value) -> str:
    return getattr(value, "name", str(value))


def _valid_date(value: str) -> date:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("date ISO attendue")
    return date.fromisoformat(value)


def fetch_customer_info(client, customer_id: str) -> dict:
    service = client.get_service("GoogleAdsService")
    query = """
      SELECT customer.id, customer.descriptive_name, customer.currency_code, customer.time_zone
      FROM customer
      LIMIT 1
    """
    for row in service.search(customer_id=customer_id, query=query):
        return {
            "customer_id": str(row.customer.id),
            "name": row.customer.descriptive_name,
            "currency_code": row.customer.currency_code,
            "time_zone": row.customer.time_zone,
        }
    return {"customer_id": customer_id, "name": "", "currency_code": "", "time_zone": ""}


def fetch_campaign_performance(project_config: dict | None = None, *, days: int = 30) -> dict:
    if type(days) is not int or not 1 <= days <= 365:
        raise ValueError("période de 1 à 365 jours requise")
    customer_id = resolve_customer_id(project_config)
    client = load_client()
    end = date.today()
    start = end - timedelta(days=days - 1)
    service = client.get_service("GoogleAdsService")
    query = f"""
      SELECT
        campaign.id,
        campaign.name,
        campaign.status,
        segments.date,
        metrics.impressions,
        metrics.clicks,
        metrics.cost_micros,
        metrics.conversions,
        metrics.conversions_value
      FROM campaign
      WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
      ORDER BY segments.date DESC
    """
    rows = []
    campaigns = {}
    series = {}
    for row in service.search(customer_id=customer_id, query=query):
        metrics = row.metrics
        item = {
            "campaign_id": str(row.campaign.id),
            "campaign_name": row.campaign.name,
            "campaign_status": _enum_name(row.campaign.status),
            "date": row.segments.date,
            "impressions": int(metrics.impressions),
            "clicks": int(metrics.clicks),
            "cost_micros": int(metrics.cost_micros),
            "conversions": float(metrics.conversions),
            "conversions_value": float(metrics.conversions_value),
        }
        rows.append(item)
        for bucket, key in ((campaigns, item["campaign_id"]), (series, item["date"])):
            aggregate = bucket.setdefault(key, {
                "impressions": 0, "clicks": 0, "cost_micros": 0,
                "conversions": 0.0, "conversions_value": 0.0,
            })
            for metric in ("impressions", "clicks", "cost_micros", "conversions", "conversions_value"):
                aggregate[metric] += item[metric]
        campaigns[item["campaign_id"]]["campaign_name"] = item["campaign_name"]
        campaigns[item["campaign_id"]]["campaign_status"] = item["campaign_status"]

    def enrich(aggregate):
        cost = aggregate["cost_micros"]
        clicks = aggregate["clicks"]
        conversions = aggregate["conversions"]
        value = aggregate["conversions_value"]
        return {
            **aggregate,
            "ctr": (clicks / aggregate["impressions"]) if aggregate["impressions"] else None,
            "average_cpc_micros": int(cost / clicks) if clicks else None,
            "cost_per_conversion_micros": int(cost / conversions) if conversions else None,
            "roas": (value / (cost / 1_000_000)) if cost else None,
        }

    summary = {
        "impressions": sum(item["impressions"] for item in rows),
        "clicks": sum(item["clicks"] for item in rows),
        "cost_micros": sum(item["cost_micros"] for item in rows),
        "conversions": sum(item["conversions"] for item in rows),
        "conversions_value": sum(item["conversions_value"] for item in rows),
    }
    campaign_rows = []
    for campaign_id, aggregate in campaigns.items():
        campaign_rows.append({
            "campaign_id": campaign_id,
            "campaign_name": aggregate.get("campaign_name", ""),
            "campaign_status": aggregate.get("campaign_status", ""),
            **enrich({k: aggregate[k] for k in ("impressions", "clicks", "cost_micros", "conversions", "conversions_value")}),
        })
    campaign_rows.sort(key=lambda item: (-item["cost_micros"], item["campaign_name"]))
    daily_rows = [{"date": day, **enrich(values)} for day, values in sorted(series.items())]
    return {
        "status": "completed",
        "data_nature": "real",
        "read_only": True,
        "customer": fetch_customer_info(client, customer_id),
        "period": {"start": start.isoformat(), "end": end.isoformat(), "days": days},
        "summary": enrich(summary),
        "campaigns": campaign_rows,
        "daily": daily_rows,
        "rows": rows,
        "row_count": len(rows),
    }


def overview(project_config: dict | None = None, *, days: int = 30) -> dict:
    auth = authentication_status()
    if not auth["available"]:
        return {"status": "blocked", "reason": auth["reason"], "authentication": auth}
    try:
        return fetch_campaign_performance(project_config, days=days)
    except ValueError as exc:
        return {"status": "error", "data_nature": "real", "read_only": True, "reason": str(exc)}
    except Exception as exc:
        return {"status": "error", "data_nature": "real", "read_only": True, "reason": public_error(exc)}
