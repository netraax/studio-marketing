"""Offline Google Search daily projection; no persistence or network.
MIT-derived approach: Claude Ads native_export.py and mappings_v1.py, fc3908e.
The explicit extended projection is NOT a localized Google Ads UI export.
"""
import csv
import hashlib
import io
import re
from datetime import date
from decimal import Decimal

from .contracts import valid_project_id

HEADERS = ("segments.date", "customer.id", "customer.currency_code", "campaign.id",
           "campaign.advertising_channel_type", "metrics.impressions", "metrics.clicks",
           "metrics.cost_micros", "metrics.conversions")


def _id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,20}", value):
        raise ValueError("Invalid numeric identifier")
    return value


def _day(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Invalid date")
    return date.fromisoformat(value)


def _integer(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,15}", value):
        raise ValueError("Invalid integer metric")
    return int(value)


def normalize_report(raw, *, project_id, account_id, campaign_ids, start, end,
                     account_timezone, data_nature):
    """Scope supplied by trusted caller; account ownership is NOT verified here."""
    valid_project_id(project_id)
    if not isinstance(account_id, str) or not re.fullmatch(r"[0-9]{10}", account_id):
        raise ValueError("Invalid customer ID")
    if not isinstance(campaign_ids, (list, tuple)) or not 1 <= len(campaign_ids) <= 100:
        raise ValueError("Explicit campaign scope required")
    allowed = {_id(c) for c in campaign_ids}
    if len(allowed) != len(campaign_ids):
        raise ValueError("Duplicate campaign ID")
    first, last = _day(start), _day(end)
    if not 0 <= (last - first).days <= 365:
        raise ValueError("Invalid report window")
    if not isinstance(account_timezone, str) or not re.fullmatch(r"[A-Za-z0-9_+/-]{1,80}", account_timezone):
        raise ValueError("Account timezone required")
    if data_nature not in ("fixture", "user_import"):
        raise ValueError("Explicit import provenance required")
    if type(raw) is not bytes or not 0 < len(raw) <= 2_000_000:
        raise ValueError("Invalid CSV size")
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if tuple(next(reader, [])) != HEADERS:
        raise ValueError("Unsupported CSV projection")
    rows = []
    seen = set()
    for cells in reader:
        if len(rows) >= 10000 or len(cells) != len(HEADERS):
            raise ValueError("Invalid CSV row or row limit")
        d, acct, currency, cid, channel, impressions, clicks, cost, conversions = cells
        if acct != account_id or currency != "EUR" or cid not in allowed or channel != "SEARCH":
            raise ValueError("Report outside account, campaign, currency or channel scope")
        if not first <= _day(d) <= last or (d, cid) in seen:
            raise ValueError("Duplicate or out-of-window daily row")
        seen.add((d, cid))
        if not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,12})?", conversions):
            raise ValueError("Invalid conversion metric")
        rows.append({"date": d, "campaign_id": cid, "impressions": _integer(impressions),
                     "clicks": _integer(clicks), "cost_micros": _integer(cost),
                     "google_ads_conversions": str(Decimal(conversions))})
    if not rows:
        raise ValueError("Empty report; missing is not zero")
    rows.sort(key=lambda r: (r["date"], r["campaign_id"]))
    return {"project_id": project_id, "account_id": account_id, "currency": "EUR",
            "account_timezone": account_timezone, "start": start, "end": end,
            "data_nature": data_nature, "source": "google_search_daily_projection_v1",
            "source_sha256": hashlib.sha256(raw).hexdigest(), "rows": rows,
            "coverage_complete": len(rows) == len(allowed) * ((last-first).days+1),
            "paid_subscribers": None, "cac_eur": None}
