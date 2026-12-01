"""Offline tests; no account, network, or production SQLite."""
import sqlite3
import pytest

from engine.ads.contracts import validate_draft, draft_digest
from engine.ads.economics import observed_metrics, break_even_cpc
from engine.ads.policy import require_offline_operation, AdsPolicyError
from engine.ads.repository import initialize, save_draft, read_draft


def sample():
    return {"schema_version": 1, "project_id": "demo", "objective": "paid_subscription",
            "platform": "google_search", "currency": "EUR", "country": "FR",
            "language": "fr", "budget_minor": 3000, "start_date": "2027-01-01",
            "end_date": "2027-01-07", "keywords": [{"text": "demo logiciel", "match_type": "exact"}],
            "landing_url": "https://example.com/product"}


def validate(data):
    return validate_draft(data, project_id="demo", site_url="https://example.com",
                          ceiling_minor=3000)


@pytest.mark.parametrize("operation", ["apply", "launch", "publish", "mutate", "change_budget",
                                         "sync", "delete", "shell", "approve", "unknown", None])
def test_denied(operation):
    with pytest.raises(AdsPolicyError):
        require_offline_operation(operation)


@pytest.mark.parametrize("key,value", [
    ("budget_minor", 3001), ("budget_minor", True), ("budget_minor", -1),
    ("project_id", "other"), ("platform", "meta"), ("currency", "USD"),
    ("end_date", "2026-01-01"), ("landing_url", "https://example.com.evil.test"),
    ("landing_url", "https://example.com@evil.test"), ("keywords", []),
    ("keywords", [{"text": "demo", "match_type": "broad"}]),
    ("schema_version", True), ("objective", "clicks")])
def test_invalid_drafts(key, value):
    data = sample()
    data[key] = value
    with pytest.raises(ValueError):
        validate(data)


def test_unknown_fields_and_detached_copy():
    data = sample()
    result = validate(data)
    data["keywords"][0]["text"] = "changed"
    assert result["keywords"][0]["text"] == "demo logiciel"
    assert draft_digest(result) != draft_digest(data)
    data["approved"] = True
    with pytest.raises(ValueError):
        validate(data)


def test_metrics():
    m = observed_metrics(spend_minor=3000, clicks=60, paid_subscribers=2,
                         attributed_revenue_minor=3000)
    assert m["cpc_eur"] == "0.5000"
    assert m["cac_eur"] == "15.0000"
    assert m["roas"] == "1.0000"
    assert observed_metrics(spend_minor=0, clicks=0, paid_subscribers=0)["cac_eur"] is None
    assert break_even_cpc(contribution_minor=1500, conversion_rate_bps=200)["break_even_cpc_eur"] == "0.3000"


def test_store_immutable_isolated_idempotent():
    conn = sqlite3.connect(":memory:")
    initialize(conn)
    initialize(conn)
    args = dict(project_id="demo", campaign_id="one", data=sample(),
                site_url="https://example.com", ceiling_minor=3000)
    digest = save_draft(conn, **args)
    assert save_draft(conn, **args) == digest
    assert conn.execute("SELECT COUNT(*) FROM ads_offline_drafts").fetchone()[0] == 1
    assert read_draft(conn, project_id="other", campaign_id="one", digest=digest) is None
    assert read_draft(conn, project_id="demo", campaign_id="one", digest=digest) == sample()
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE ads_offline_drafts SET payload_json='{}'")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("DELETE FROM ads_offline_drafts")
    conn.close()
