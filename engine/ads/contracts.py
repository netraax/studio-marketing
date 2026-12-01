"""Strict local draft contract; structural validity never means ready to launch."""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import date
from urllib.parse import urlsplit

from .policy import require_offline_operation

FIELDS = {"schema_version", "project_id", "objective", "platform", "currency",
          "country", "language", "budget_minor", "start_date", "end_date",
          "keywords", "landing_url"}
FIELDS_V2 = {"schema_version", "project_id", "campaign_name", "objective", "platform",
             "currency", "geo_targets", "language_targets", "daily_budget_minor",
             "start_date", "end_date", "ad_groups", "bidding_strategy",
             "measurement_status", "assumptions"}
AD_GROUP_FIELDS = {"name", "keywords", "headlines", "descriptions", "landing_url", "cpc_bid_micros"}
TARGET_FIELDS = {"location_id", "name"}
LANGUAGE_TARGET_FIELDS = {"language_id", "name"}
ASSUMPTION_FIELDS = {"cpc_micros", "conversion_rate_bps", "contribution_minor"}
MAX_BUDGET_MINOR = 100_000_000
BIDDING_STRATEGIES = {"manual_cpc", "maximize_clicks", "maximize_conversions"}
MEASUREMENT_STATUSES = {"missing", "planned", "verified"}


def valid_project_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", value):
        raise ValueError("Invalid project identifier")
    return value


def _clean_text(value, label, minimum=1, maximum=100):
    if (not isinstance(value, str) or not minimum <= len(value.strip()) <= maximum
            or value != value.strip() or any(ord(c) < 32 for c in value)):
        raise ValueError(f"Invalid {label}")
    return value


def _width(value: str) -> int:
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in value)


def _normalized(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def _validate_keywords(terms, *, maximum=50):
    if type(terms) is not list or not 1 <= len(terms) <= maximum:
        raise ValueError(f"Select 1 to {maximum} keywords")
    seen = set()
    for item in terms:
        if type(item) is not dict or set(item) != {"text", "match_type"}:
            raise ValueError("Invalid keyword fields")
        word = item["text"]
        if (not isinstance(word, str) or not 1 <= len(word.strip()) <= 100
                or any(ord(c) < 32 for c in word)
                or item["match_type"] not in ("exact", "phrase")):
            raise ValueError("Invalid keyword or unsupported match type")
        key = (_normalized(word), item["match_type"])
        if key in seen:
            raise ValueError("Duplicate keyword")
        seen.add(key)


def _validate_landing(landing_url: str, site_url: str):
    if not isinstance(landing_url, str) or not isinstance(site_url, str):
        raise ValueError("Missing URL")
    url, site = urlsplit(landing_url), urlsplit(site_url)
    if (url.scheme != "https" or site.scheme != "https" or not site.hostname
            or url.hostname != site.hostname or url.username or url.password
            or url.port not in (None, 443) or url.fragment
            or any(ord(c) < 32 for c in landing_url)):
        raise ValueError("Landing must use the configured HTTPS host")


def _validate_dates(data):
    dates = []
    for key in ("start_date", "end_date"):
        value = data[key]
        if value is None and key == "end_date":
            dates.append(None)
            continue
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError("Invalid date format")
        dates.append(date.fromisoformat(value))
    if dates[1] is not None and dates[1] < dates[0]:
        raise ValueError("End before start")


def _validate_assets(lines, *, minimum, maximum, width, label):
    if type(lines) is not list or not minimum <= len(lines) <= maximum:
        raise ValueError(f"Invalid number of {label}")
    seen = set()
    for line in lines:
        _clean_text(line, label, maximum=300)
        if _width(line) > width:
            raise ValueError(f"{label} too long")
        key = _normalized(line)
        if key in seen:
            raise ValueError(f"Duplicate {label}")
        seen.add(key)


def _validate_targets(values, *, fields, id_key, label):
    if type(values) is not list or not 1 <= len(values) <= 20:
        raise ValueError(f"Select 1 to 20 {label}")
    seen = set()
    for item in values:
        if type(item) is not dict or set(item) != fields:
            raise ValueError(f"Invalid {label} fields")
        target_id = item[id_key]
        if not isinstance(target_id, str) or not re.fullmatch(r"[0-9]{1,10}", target_id):
            raise ValueError(f"Invalid {label} id")
        _clean_text(item["name"], f"{label} name", maximum=100)
        if target_id in seen:
            raise ValueError(f"Duplicate {label}")
        seen.add(target_id)


def _validate_v1(data: dict, *, project_id: str, site_url: str, ceiling_minor: int) -> dict:
    if type(data) is not dict or set(data) != FIELDS:
        raise ValueError("Missing or unknown draft fields")
    if data["project_id"] != project_id or data["schema_version"] != 1 or type(data["schema_version"]) is not int:
        raise ValueError("Wrong project or schema")
    if data["platform"] != "google_search" or data["objective"] not in ("signup", "paid_subscription"):
        raise ValueError("Unsupported platform or objective")
    if data["currency"] != "EUR":
        raise ValueError("Only EUR supported in this offline version")
    for key, pattern in (("country", r"[A-Z]{2}"), ("language", r"[a-z]{2}")):
        if not isinstance(data[key], str) or not re.fullmatch(pattern, data[key]):
            raise ValueError("Invalid market/language format")
    budget = data["budget_minor"]
    if (type(ceiling_minor) is not int or type(budget) is not int
            or not 0 < budget <= ceiling_minor <= MAX_BUDGET_MINOR):
        raise ValueError("Budget exceeds explicit local ceiling or is invalid")
    if data["end_date"] is None:
        raise ValueError("Invalid date format")
    _validate_dates(data)
    _validate_keywords(data["keywords"], maximum=50)
    _validate_landing(data["landing_url"], site_url)
    return json.loads(canonical_json(data))


def _validate_v2(data: dict, *, project_id: str, site_url: str, ceiling_minor: int) -> dict:
    if type(data) is not dict or set(data) != FIELDS_V2:
        raise ValueError("Missing or unknown draft fields")
    if data["project_id"] != project_id or data["schema_version"] != 2 or type(data["schema_version"]) is not int:
        raise ValueError("Wrong project or schema")
    _clean_text(data["campaign_name"], "campaign name", minimum=3, maximum=100)
    if data["platform"] != "google_search" or data["objective"] not in ("signup", "paid_subscription"):
        raise ValueError("Unsupported platform or objective")
    if data["currency"] != "EUR":
        raise ValueError("Only EUR supported in this version")
    _validate_targets(data["geo_targets"], fields=TARGET_FIELDS, id_key="location_id", label="geo target")
    _validate_targets(data["language_targets"], fields=LANGUAGE_TARGET_FIELDS, id_key="language_id", label="language target")
    budget = data["daily_budget_minor"]
    if (type(ceiling_minor) is not int or type(budget) is not int
            or not 0 < budget <= ceiling_minor <= MAX_BUDGET_MINOR):
        raise ValueError("Daily budget exceeds explicit backend ceiling or is invalid")
    _validate_dates(data)
    if data["bidding_strategy"] not in BIDDING_STRATEGIES:
        raise ValueError("Unsupported bidding strategy")
    if data["measurement_status"] not in MEASUREMENT_STATUSES:
        raise ValueError("Unsupported measurement status")
    assumptions = data["assumptions"]
    if type(assumptions) is not dict or not set(assumptions).issubset(ASSUMPTION_FIELDS):
        raise ValueError("Invalid assumptions")
    for key, value in assumptions.items():
        if value is not None and (type(value) is not int or not 0 <= value <= 1_000_000_000):
            raise ValueError(f"Invalid assumption {key}")
    if assumptions.get("conversion_rate_bps") is not None and assumptions["conversion_rate_bps"] > 10000:
        raise ValueError("Conversion rate above 100 percent")

    groups = data["ad_groups"]
    if type(groups) is not list or not 1 <= len(groups) <= 10:
        raise ValueError("Select 1 to 10 ad groups")
    names = set()
    for group in groups:
        if type(group) is not dict or set(group) != AD_GROUP_FIELDS:
            raise ValueError("Invalid ad group fields")
        name = _normalized(_clean_text(group["name"], "ad group name", minimum=2, maximum=80))
        if name in names:
            raise ValueError("Duplicate ad group name")
        names.add(name)
        _validate_keywords(group["keywords"], maximum=20)
        _validate_assets(group["headlines"], minimum=3, maximum=15, width=30, label="headline")
        _validate_assets(group["descriptions"], minimum=2, maximum=4, width=90, label="description")
        _validate_landing(group["landing_url"], site_url)
        bid = group["cpc_bid_micros"]
        if bid is not None and (type(bid) is not int or not 0 < bid <= MAX_BUDGET_MINOR):
            raise ValueError("Invalid ad group CPC bid")
    return json.loads(canonical_json(data))


def validate_draft(data: dict, *, project_id: str, site_url: str,
                   ceiling_minor: int) -> dict:
    require_offline_operation("validate_draft")
    valid_project_id(project_id)
    if type(data) is dict and data.get("schema_version") == 2:
        return _validate_v2(data, project_id=project_id, site_url=site_url, ceiling_minor=ceiling_minor)
    return _validate_v1(data, project_id=project_id, site_url=site_url, ceiling_minor=ceiling_minor)


def canonical_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def draft_digest(data: dict) -> str:
    return hashlib.sha256(canonical_json(data).encode("utf-8")).hexdigest()
