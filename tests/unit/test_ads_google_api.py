"""Tests sans réseau du connecteur Google Ads."""
from types import SimpleNamespace

import pytest

from engine.ads import google_api


def test_normalize_customer_id_accepts_hyphens():
    assert google_api.normalize_customer_id("123-456-7890") == "1234567890"


@pytest.mark.parametrize("value", ["12345", "abcdefghij", "12345678901"])
def test_normalize_customer_id_rejects_invalid(value):
    with pytest.raises(ValueError):
        google_api.normalize_customer_id(value)


def test_resolve_customer_id_prefers_project_configuration(monkeypatch):
    monkeypatch.setenv("MARKETING_STUDIO_ADS_CUSTOMER_ID", "1111111111")
    assert google_api.resolve_customer_id({"google_ads": {"customer_id": "2222222222"}}) == "2222222222"


def test_resolve_customer_id_does_not_auto_select_single_account(monkeypatch):
    monkeypatch.delenv("MARKETING_STUDIO_ADS_CUSTOMER_ID", raising=False)
    monkeypatch.setattr(google_api, "list_accessible_customers", lambda: ["1234567890"])
    with pytest.raises(RuntimeError, match="non configure"):
        google_api.resolve_customer_id()


def test_resolve_customer_id_requires_choice_when_multiple_accounts(monkeypatch):
    monkeypatch.delenv("MARKETING_STUDIO_ADS_CUSTOMER_ID", raising=False)
    monkeypatch.setattr(google_api, "list_accessible_customers", lambda: ["1234567890", "2234567890"])
    with pytest.raises(RuntimeError, match="non configure"):
        google_api.resolve_customer_id()


def metric_row(campaign_id="10", name="Campagne A", day="2026-12-01", impressions=100,
               clicks=5, cost=2_500_000, conversions=1.0, value=20.0):
    return SimpleNamespace(
        campaign=SimpleNamespace(id=campaign_id, name=name, status=SimpleNamespace(name="ENABLED")),
        segments=SimpleNamespace(date=day),
        metrics=SimpleNamespace(
            impressions=impressions, clicks=clicks, cost_micros=cost,
            conversions=conversions, conversions_value=value,
        ),
    )


class FakeGoogleAdsService:
    def search(self, customer_id, query):
        assert customer_id == "1234567890"
        if "FROM customer" in query:
            return [SimpleNamespace(customer=SimpleNamespace(
                id=1234567890, descriptive_name="Compte test",
                currency_code="EUR", time_zone="Europe/Paris",
            ))]
        return [
            metric_row(),
            metric_row(day="2026-12-02", impressions=300, clicks=15, cost=7_500_000,
                       conversions=3.0, value=90.0),
        ]


class FakeClient:
    def get_service(self, name):
        assert name == "GoogleAdsService"
        return FakeGoogleAdsService()


def test_fetch_campaign_performance_aggregates_real_shape(monkeypatch):
    monkeypatch.setattr(google_api, "resolve_customer_id", lambda config=None: "1234567890")
    monkeypatch.setattr(google_api, "load_client", lambda: FakeClient())
    result = google_api.fetch_campaign_performance(days=30)
    assert result["status"] == "completed"
    assert result["customer"]["currency_code"] == "EUR"
    assert result["summary"]["impressions"] == 400
    assert result["summary"]["clicks"] == 20
    assert result["summary"]["cost_micros"] == 10_000_000
    assert result["summary"]["ctr"] == pytest.approx(0.05)
    assert result["summary"]["average_cpc_micros"] == 500_000
    assert result["summary"]["cost_per_conversion_micros"] == 2_500_000
    assert result["summary"]["roas"] == pytest.approx(11.0)
    assert result["campaigns"][0]["campaign_name"] == "Campagne A"
    assert [row["date"] for row in result["daily"]] == ["2026-12-01", "2026-12-02"]


def test_overview_is_blocked_without_local_configuration(monkeypatch):
    monkeypatch.setattr(google_api, "authentication_status", lambda: {"available": False, "reason": "configuration absente"})
    result = google_api.overview()
    assert result == {"status": "blocked", "reason": "configuration absente", "authentication": {"available": False, "reason": "configuration absente"}}


def test_global_env_never_selects_account_for_unconfigured_project(monkeypatch):
    monkeypatch.setenv("MARKETING_STUDIO_ADS_CUSTOMER_ID", "1234567890")
    with pytest.raises(RuntimeError, match="non configure"):
        google_api.resolve_customer_id({"project_id": "third"})
