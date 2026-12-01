"""Strict local draft contract; structural validity never means ready to launch."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from urllib.parse import urlsplit

from .policy import require_offline_operation

FIELDS = {"schema_version", "project_id", "objective", "platform", "currency",
          "country", "language", "budget_minor", "start_date", "end_date",
          "keywords", "landing_url"}
MAX_BUDGET_MINOR = 100_000_000


def valid_project_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", value):
        raise ValueError("Invalid project identifier")
    return value


def validate_draft(data: dict, *, project_id: str, site_url: str,
                   ceiling_minor: int) -> dict:
    require_offline_operation("validate_draft")
    valid_project_id(project_id)
    if type(data) is not dict or set(data) != FIELDS:
        raise ValueError("Missing or unknown draft fields")
    if data["project_id"] != project_id or data["schema_version"] != 1 or type(data["schema_version"]) is not int:
        raise ValueError("Wrong project or schema")
    if data["platform"] != "google_search" or data["objective"] not in ("signup", "paid_subscription"):
        raise ValueError("Unsupported platform or objective")
    # First offline version supports EUR only. No FX inference.
    if data["currency"] != "EUR":
        raise ValueError("Only EUR supported in this offline version")
    for key, pattern in (("country", r"[A-Z]{2}"), ("language", r"[a-z]{2}")):
        if not isinstance(data[key], str) or not re.fullmatch(pattern, data[key]):
            raise ValueError("Invalid market/language format")
    budget = data["budget_minor"]
    if (type(ceiling_minor) is not int or type(budget) is not int
            or not 0 < budget <= ceiling_minor <= MAX_BUDGET_MINOR):
        raise ValueError("Budget exceeds explicit local ceiling or is invalid")
    dates = []
    for key in ("start_date", "end_date"):
        value = data[key]
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError("Invalid date format")
        dates.append(date.fromisoformat(value))
    if dates[1] < dates[0]:
        raise ValueError("End before start")
    terms = data["keywords"]
    if type(terms) is not list or not 1 <= len(terms) <= 50:
        raise ValueError("Select 1 to 50 keywords")
    seen = set()
    for item in terms:
        if type(item) is not dict or set(item) != {"text", "match_type"}:
            raise ValueError("Invalid keyword fields")
        word = item["text"]
        if (not isinstance(word, str) or not 1 <= len(word.strip()) <= 100
                or any(ord(c) < 32 for c in word)
                or item["match_type"] not in ("exact", "phrase")):
            raise ValueError("Invalid keyword or unsupported match type")
        key = (" ".join(word.casefold().split()), item["match_type"])
        if key in seen:
            raise ValueError("Duplicate keyword")
        seen.add(key)
    if not isinstance(data["landing_url"], str) or not isinstance(site_url, str):
        raise ValueError("Missing URL")
    url, site = urlsplit(data["landing_url"]), urlsplit(site_url)
    if (url.scheme != "https" or site.scheme != "https" or not site.hostname
            or url.hostname != site.hostname or url.username or url.password
            or url.port not in (None, 443) or url.fragment
            or any(ord(c) < 32 for c in data["landing_url"])):
        raise ValueError("Landing must use the configured HTTPS host")
    # Return a detached JSON copy, never the caller's mutable dictionary.
    return json.loads(canonical_json(data))


def canonical_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def draft_digest(data: dict) -> str:
    return hashlib.sha256(canonical_json(data).encode("utf-8")).hexdigest()
