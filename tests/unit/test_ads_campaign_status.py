"""Offline SDK-shaped tests for explicit campaign enable/pause; no network."""
import sqlite3
from types import SimpleNamespace

import pytest

from engine.db import migrate
from engine.ads import campaign_status as module
from engine.ads.drafts import review_draft, save_draft

CONFIG = {"project_id": "alpha", "name": "Alpha", "site_url": "https://example.com",
          "google_ads": {"drafts_enabled": True, "max_daily_budget_minor": 5000, "customer_id": "1234567890"}}


def v2():
    return {"schema_version": 2, "project_id": "alpha", "campaign_name": "Alpha Search",
            "objective": "paid_subscription", "platform": "google_search", "currency": "EUR",
            "geo_targets": [{"location_id": "2250", "name": "France"}],
            "language_targets": [{"language_id": "1002", "name": "français"}],
            "daily_budget_minor": 3000, "start_date": "2027-01-01", "end_date": "2027-01-07",
            "ad_groups": [{"name": "Gestion", "keywords": [{"text": "logiciel gestion vinted", "match_type": "exact"}],
                           "headlines": ["Gérez votre activité", "Logiciel pour vendeurs", "Pilotez vos annonces"],
                           "descriptions": ["Un outil clair pour suivre vos annonces et votre stock.",
                                            "Préparez vos campagnes avec des données mesurées."],
                           "landing_url": "https://example.com/produit", "cpc_bid_micros": 500000}],
            "bidding_strategy": "manual_cpc", "measurement_status": "planned",
            "assumptions": {"conversion_rate_bps": 200, "contribution_minor": 1500}}


@pytest.fixture
def conn():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    migrate(db)
    yield db
    db.close()


class FakeMask:
    def __init__(self):
        self.paths = []


class FakeOperation:
    def __init__(self):
        self.update = SimpleNamespace()
        self.update_mask = FakeMask()


class FakeClient:
    def __init__(self, row):
        self.row = row
        self.mutations = []
        self.enums = SimpleNamespace(
            CampaignStatusEnum=SimpleNamespace(PAUSED=2, ENABLED=3),
            AdvertisingChannelTypeEnum=SimpleNamespace(SEARCH=2),
        )

    def get_type(self, name):
        if name == "Campaign":
            return SimpleNamespace(start_date_time="")
        if name == "CampaignOperation":
            return FakeOperation()
        raise AssertionError(name)

    def get_service(self, name):
        if name == "GoogleAdsService":
            return SimpleNamespace(search=lambda **kwargs: [self.row])
        if name == "CampaignService":
            def mutate_campaigns(*, request, retry, timeout):
                self.mutations.append(dict(request))
                if not request["validate_only"]:
                    self.row.campaign.status = request["operations"][0].update.status
                return SimpleNamespace()
            return SimpleNamespace(mutate_campaigns=mutate_campaigns)
        raise AssertionError(name)


def make_row(resource, *, status=2, amount_micros=30_000_000, shared=False):
    return SimpleNamespace(
        campaign=SimpleNamespace(
            resource_name=resource, name="Alpha Search", status=status,
            advertising_channel_type=2, start_date_time="2027-01-01 00:00:00",
            end_date_time="2027-01-07 23:59:59",
        ),
        campaign_budget=SimpleNamespace(amount_micros=amount_micros, explicitly_shared=shared),
    )


def prepared(conn):
    saved = save_draft(conn, CONFIG, v2())
    cid = saved["campaign"]["campaign_id"]
    digest = saved["campaign"]["digest"]
    review_draft(conn, CONFIG, cid, version=1, digest=digest,
                 decision="reviewed_local", reason="Relu sans lancement")
    conn.execute("UPDATE ads_write_policy SET write_enabled=1 WHERE project_id='alpha'")
    resource = "customers/1234567890/campaigns/777"
    conn.execute(
        """INSERT INTO ads_external_campaigns
           (project_id,local_campaign_id,customer_id,external_campaign_id,resource_name,status,created_at)
           VALUES (?,?,?,?,?,?,?)""",
        ("alpha", cid, "1234567890", "777", resource, "created_paused", "t"),
    )
    conn.execute(
        """INSERT INTO ads_operations
           (project_id,local_campaign_id,operation,status,validate_only,payload_digest,actor,created_at)
           VALUES (?,?,?,?,?,?,?,?)""",
        ("alpha", cid, "create_search_campaign", "created_paused", 0, digest, "local-owner", "t"),
    )
    conn.commit()
    return cid, digest, resource


def install_client(monkeypatch, client):
    monkeypatch.setattr(module, "load_client", lambda: client)
    monkeypatch.setattr(module, "fetch_customer_info", lambda *a: {"currency_code": "EUR"})


def test_enable_validates_then_updates_only_status(conn, monkeypatch):
    cid, digest, resource = prepared(conn)
    client = FakeClient(make_row(resource))
    install_client(monkeypatch, client)

    result = module.change_campaign_status(conn, CONFIG, cid, action="enable", version=1, digest=digest)

    assert result["status"] == "enabled"
    assert [request["validate_only"] for request in client.mutations] == [True, False]
    assert all(request["partial_failure"] is False for request in client.mutations)
    operation = client.mutations[-1]["operations"][0]
    assert operation.update.resource_name == resource
    assert operation.update.status == client.enums.CampaignStatusEnum.ENABLED
    assert operation.update_mask.paths == ["status"]
    assert conn.execute("SELECT status FROM ads_external_campaigns").fetchone()[0] == "enabled"


def test_enable_rejects_modified_remote_budget_before_mutation(conn, monkeypatch):
    cid, digest, resource = prepared(conn)
    client = FakeClient(make_row(resource, amount_micros=31_000_000))
    install_client(monkeypatch, client)

    result = module.change_campaign_status(conn, CONFIG, cid, action="enable", version=1, digest=digest)

    assert result["status"] == "blocked"
    assert client.mutations == []
    assert any("Budget distant" in reason for reason in result["reasons"])


def test_pause_is_allowed_even_if_draft_changed(conn, monkeypatch):
    cid, digest, resource = prepared(conn)
    save_draft(conn, CONFIG, {**v2(), "campaign_name": "Alpha Search renommée"},
               campaign_id=cid, expected_version=1)
    client = FakeClient(make_row(resource, status=3))
    install_client(monkeypatch, client)

    result = module.change_campaign_status(conn, CONFIG, cid, action="pause", version=2, digest="0" * 64)

    assert result["status"] == "paused"
    assert [request["validate_only"] for request in client.mutations] == [True, False]
    assert conn.execute("SELECT status FROM ads_external_campaigns").fetchone()[0] == "paused"


def test_disabled_write_policy_never_loads_google_client(conn, monkeypatch):
    cid, digest, resource = prepared(conn)
    conn.execute("UPDATE ads_write_policy SET write_enabled=0 WHERE project_id='alpha'")
    conn.commit()
    monkeypatch.setattr(module, "load_client", lambda: (_ for _ in ()).throw(AssertionError("client appelé")))

    result = module.change_campaign_status(conn, CONFIG, cid, action="enable", version=1, digest=digest)

    assert result["status"] == "blocked"
    assert any("non autorisée" in reason for reason in result["reasons"])


def test_status_route_rejects_missing_owner_token(monkeypatch):
    from fastapi import HTTPException
    from dashboard.backend import app as api
    monkeypatch.delenv("MARKETING_STUDIO_ADS_OWNER_TOKEN_SHA256", raising=False)
    inp = api.AdsStatusInput(action="enable", version=1, digest="0" * 64, confirm=True, owner_token=None)
    with pytest.raises(HTTPException) as exc:
        api.ads_change_remote_status("alpha", "campaign", inp)
    assert exc.value.status_code == 403


def test_status_route_delegates_only_after_owner_confirmation(monkeypatch):
    from pydantic import SecretStr
    from dashboard.backend import app as api
    import dashboard.backend.ads_owner as owner

    calls = []
    monkeypatch.setattr(owner, "verify_owner_token", lambda token: token == "secret")
    monkeypatch.setattr(api, "_ads_project_config", lambda project_id: CONFIG)
    monkeypatch.setattr(api, "db", lambda: sqlite3.connect(":memory:"))

    def fake_change(conn, config, campaign_id, *, action, version, digest):
        calls.append((config["project_id"], campaign_id, action, version, digest))
        return {"status": "paused", "operation_id": 1}

    monkeypatch.setattr(module, "change_campaign_status", fake_change)
    inp = api.AdsStatusInput(action="pause", version=2, digest="1" * 64,
                             confirm=True, owner_token=SecretStr("secret"))
    result = api.ads_change_remote_status("alpha", "campaign", inp)

    assert result["status"] == "paused"
    assert calls == [("alpha", "campaign", "pause", 2, "1" * 64)]
