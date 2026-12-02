"""Tests sans réseau ni credentials; base temporaire uniquement."""
import importlib.metadata
import json
import sys
import types
from types import SimpleNamespace

import pytest

from engine.db import get_connection, insert_gsc_rows, upsert_project
from engine import keyword_discovery as kd


@pytest.fixture
def setup(tmp_path):
    config = {
        "project_id": "test", "name": "Test", "site_url": "https://example.org",
        "keyword_discovery": {"enabled": True, "seeds": ["outil test"],
                              "language_id": "1002", "location_id": "2250", "customer_id": "1234567890"},
    }
    conn = get_connection(tmp_path / "test.db")
    upsert_project(conn, config)
    yield conn, config
    conn.close()


def fake_idea(text, volume):
    return SimpleNamespace(
        text=text,
        keyword_idea_metrics=SimpleNamespace(avg_monthly_searches=volume),
    )


def install_fake_google(monkeypatch, ideas=None, error=None):
    """Installe un faux module google.ads.googleads.client, sans réseau."""
    requests = []
    calls = []
    loads = []

    class FakeRequest:
        def __init__(self):
            self.customer_id = ""
            self.language = ""
            self.geo_target_constants = []
            self.keyword_plan_network = None
            self.include_adult_keywords = None
            self.page_size = None
            self.keyword_seed = SimpleNamespace(keywords=[])

    class FakeService:
        def generate_keyword_ideas(self, **kwargs):
            calls.append(kwargs)
            if error is not None:
                raise error
            return ideas or []

    class FakeClient:
        enums = SimpleNamespace(
            KeywordPlanNetworkEnum=SimpleNamespace(GOOGLE_SEARCH="GOOGLE_SEARCH")
        )

        def __init__(self):
            self.service = FakeService()

        def get_service(self, name):
            assert name == "KeywordPlanIdeaService"
            return self.service

        def get_type(self, name):
            assert name == "GenerateKeywordIdeasRequest"
            request = FakeRequest()
            requests.append(request)
            return request

    class FakeGoogleAdsClient:
        @classmethod
        def load_from_storage(cls, path):
            loads.append(path)
            return FakeClient()

    module = types.ModuleType("google.ads.googleads.client")
    module.GoogleAdsClient = FakeGoogleAdsClient
    monkeypatch.setitem(sys.modules, "google.ads.googleads.client", module)
    return {"requests": requests, "calls": calls, "loads": loads}


def available_config(monkeypatch):
    monkeypatch.setattr(
        kd.keyword_planner, "configuration_status",
        lambda: {"available": True, "reason": "test"},
    )


def test_store_deduplicates_and_preserves_rejection(setup):
    conn, config = setup
    ideas = [{"keyword": "  Outil Test ", "avg_monthly_searches": 100},
             {"keyword": "outil test", "avg_monthly_searches": 200},
             {"keyword": "unknown", "avg_monthly_searches": None}]
    assert kd.store_ideas(conn, config, ideas)["created"] == 1
    row = conn.execute("SELECT * FROM opportunities").fetchone()
    assert row["score"] == 0 and row["page_url"] == ""
    assert json.loads(row["evidence_json"])["avg_monthly_searches"] == 200
    conn.execute("UPDATE opportunities SET status='rejected'")
    conn.commit()
    assert kd.store_ideas(conn, config, ideas)["updated"] == 1
    assert conn.execute("SELECT COUNT(*) FROM opportunities").fetchone()[0] == 1
    assert conn.execute("SELECT status FROM opportunities").fetchone()[0] == "rejected"


def test_qualification_and_isolation(setup):
    conn, config = setup
    kd.store_ideas(conn, config, [{"keyword": "outil test", "avg_monthly_searches": 100}])
    oid = conn.execute("SELECT id FROM opportunities").fetchone()[0]
    note = "La demande correspond au produit; vérifier la page et ses concurrents."
    with pytest.raises(ValueError):
        kd.qualify(conn, config, oid, "edit_page", "commercial", note,
                   ["https://example.com/comparison"], "https://other.example/page")
    with pytest.raises(ValueError):
        kd.qualify(conn, {**config, "project_id": "other"}, oid, "new_article",
                   "informational", note, ["https://example.com/comparison"])
    kd.qualify(conn, config, oid, "edit_page", "commercial", note,
               ["https://example.com/comparison"], "https://example.org/page")
    row = conn.execute("SELECT * FROM opportunities").fetchone()
    assert row["status"] == "proposed"
    assert json.loads(row["evidence_json"])["qualification"]["action"] == "edit_page"
    kd.store_ideas(conn, config, [{"keyword": "outil test", "avg_monthly_searches": 110}])
    assert json.loads(conn.execute("SELECT evidence_json FROM opportunities").fetchone()[0])["qualification"]["action"] == "edit_page"


@pytest.mark.parametrize("dimensions,keys", [
    ("query,page", ["Outil Test", "https://example.org/page"]),
    ("query", ["Outil Test"]),
    ("date,query", ["2026-11-01", "Outil Test"]),
])
def test_store_skips_queries_already_known_in_gsc(setup, dimensions, keys):
    conn, config = setup
    insert_gsc_rows(conn, "test", "2026-11-01T00:00:00+00:00", "2026-11-01", "2026-11-28",
                    dimensions, [{"keys": keys, "clicks": 1, "impressions": 10,
                                  "ctr": 0.1, "position": 5}], "real")
    result = kd.store_ideas(conn, config, [{"keyword": "outil   test", "avg_monthly_searches": 100}])
    assert result == {"created": 0, "updated": 0, "candidates": 0}
    assert conn.execute("SELECT COUNT(*) FROM opportunities").fetchone()[0] == 0


def test_store_limits_candidates_and_ignores_missing_or_zero_volume(setup):
    conn, config = setup
    ideas = [{"keyword": f"mot {i}", "avg_monthly_searches": i * 10} for i in range(1, 14)]
    ideas += [{"keyword": "absent", "avg_monthly_searches": None},
              {"keyword": "zero", "avg_monthly_searches": 0}]
    result = kd.store_ideas(conn, config, ideas)
    rows = conn.execute("SELECT query,evidence_json FROM opportunities ORDER BY query").fetchall()
    volumes = [json.loads(row[1])["avg_monthly_searches"] for row in rows]
    assert result["candidates"] == 10 and len(rows) == 10
    assert min(volumes) == 40 and max(volumes) == 130


def test_market_change_preserves_previous_evidence(setup):
    conn, config = setup
    kd.store_ideas(conn, config, [{"keyword": "outil test", "avg_monthly_searches": 100}])
    changed = json.loads(json.dumps(config))
    changed["keyword_discovery"] = {**config["keyword_discovery"], "language_id": "1000", "location_id": "2840"}
    kd.store_ideas(conn, changed, [{"keyword": "outil test", "avg_monthly_searches": 140}])
    evidence = json.loads(conn.execute("SELECT evidence_json FROM opportunities").fetchone()[0])
    assert evidence["language_id"] == "1000" and evidence["location_id"] == "2840"
    assert evidence["avg_monthly_searches"] == 140
    history = evidence.get("market_observations", [])
    assert any(item.get("language_id") == "1002" and item.get("location_id") == "2250"
               and item.get("avg_monthly_searches") == 100 for item in history)


def test_run_discovery_with_mocked_success(monkeypatch, tmp_path):
    config = {
        "project_id": "test", "name": "Test", "site_url": "https://example.org",
        "keyword_discovery": {"enabled": True, "seeds": ["outil test"],
                              "language_id": "1002", "location_id": "2250", "customer_id": "1234567890"},
    }
    db_path = tmp_path / "discovery.db"
    monkeypatch.setattr(kd, "project_config", lambda project_id: config)
    monkeypatch.setattr(kd, "discovery_status", lambda cfg: {"available": True, "reason": "test"})
    monkeypatch.setattr(
        kd.keyword_planner, "generate_keyword_ideas",
        lambda seeds, language_id, location_id, **kwargs: {
            "status": "completed",
            "ideas": [{"keyword": "outil test", "avg_monthly_searches": 120}],
        },
    )
    monkeypatch.setattr(kd, "get_connection", lambda: get_connection(db_path))
    result = kd.run_discovery("test")
    assert result["status"] == "completed" and result["created"] == 1 and result["received"] == 1
    check = get_connection(db_path)
    try:
        row = check.execute("SELECT query,type,status,evidence_json FROM opportunities").fetchone()
        assert row["query"] == "outil test" and row["type"] == "keyword_discovery"
        assert json.loads(row["evidence_json"])["avg_monthly_searches"] == 120
    finally:
        check.close()


def test_run_discovery_error_stores_nothing(monkeypatch):
    config = {"project_id": "test", "keyword_discovery": {"enabled": True, "seeds": ["outil test"],
                                                          "language_id": "1002", "location_id": "2250", "customer_id": "1234567890"}}
    monkeypatch.setattr(kd, "project_config", lambda project_id: config)
    monkeypatch.setattr(kd, "discovery_status", lambda cfg: {"available": True, "reason": "test"})
    monkeypatch.setattr(
        kd.keyword_planner, "generate_keyword_ideas",
        lambda *args, **kwargs: {"status": "error", "reason": "Google Ads : TimeoutError", "ideas": []},
    )
    assert kd.run_discovery("test")["created"] == 0


def test_generate_keyword_ideas_builds_scoped_request_and_maps_volume(monkeypatch):
    available_config(monkeypatch)
    monkeypatch.setenv("MARKETING_STUDIO_ADS_CUSTOMER_ID", "123-456-7890")
    fake = install_fake_google(monkeypatch, ideas=[
        fake_idea("volume positif", 120),
        fake_idea("volume absent", None),
        fake_idea("volume zéro", 0),
    ])
    result = kd.keyword_planner.generate_keyword_ideas(["outil test"], "1002", "2250", limit=25, customer_id="1234567890")
    assert result["status"] == "completed"
    assert result["ideas"] == [
        {"keyword": "volume positif", "avg_monthly_searches": 120, "competition": None,
         "competition_index": None, "low_top_of_page_bid_micros": None, "high_top_of_page_bid_micros": None},
        {"keyword": "volume absent", "avg_monthly_searches": None, "competition": None,
         "competition_index": None, "low_top_of_page_bid_micros": None, "high_top_of_page_bid_micros": None},
        {"keyword": "volume zéro", "avg_monthly_searches": None, "competition": None,
         "competition_index": None, "low_top_of_page_bid_micros": None, "high_top_of_page_bid_micros": None},
    ]
    request = fake["requests"][0]
    assert request.customer_id == "1234567890"
    assert request.language == "languageConstants/1002"
    assert request.geo_target_constants == ["geoTargetConstants/2250"]
    assert request.keyword_plan_network == "GOOGLE_SEARCH"
    assert request.include_adult_keywords is False
    assert request.page_size == 25
    assert request.keyword_seed.keywords == ["outil test"]
    assert fake["calls"][0]["timeout"] == 30


@pytest.mark.parametrize("error", [
    PermissionError("secret-value dans le message"),
    TimeoutError("refresh_token=secret-value"),
    RuntimeError("quota secret-value"),
])
def test_generate_keyword_ideas_sanitizes_google_errors(monkeypatch, error):
    available_config(monkeypatch)
    monkeypatch.setenv("MARKETING_STUDIO_ADS_CUSTOMER_ID", "1234567890")
    install_fake_google(monkeypatch, error=error)
    result = kd.keyword_planner.generate_keyword_ideas(["outil test"], "1002", "2250", customer_id="1234567890")
    assert result["status"] == "error" and result["ideas"] == []
    assert "secret-value" not in result["reason"]
    assert type(error).__name__ in result["reason"]


@pytest.mark.parametrize("seeds,limit", [
    ([], 100),
    (["x"] * 11, 100),
    ([""], 100),
    (["x" * 81], 100),
    (["x"], 0),
    (["x"], 101),
    (["x"], True),
    (["x"], 1.5),
])
def test_generate_keyword_ideas_validates_inputs(monkeypatch, seeds, limit):
    available_config(monkeypatch)
    monkeypatch.setenv("MARKETING_STUDIO_ADS_CUSTOMER_ID", "1234567890")
    install_fake_google(monkeypatch)
    with pytest.raises(ValueError):
        kd.keyword_planner.generate_keyword_ideas(seeds, "1002", "2250", limit=limit)


def test_generate_keyword_ideas_validates_market_ids(monkeypatch):
    available_config(monkeypatch)
    monkeypatch.setenv("MARKETING_STUDIO_ADS_CUSTOMER_ID", "1234567890")
    fake = install_fake_google(monkeypatch)
    with pytest.raises(ValueError):
        kd.keyword_planner.generate_keyword_ideas(["outil test"], "fr", "2250")
    with pytest.raises(ValueError):
        kd.keyword_planner.generate_keyword_ideas(["outil test"], "1002", "FR")
    assert fake["requests"] == []


def test_store_preserves_accepted_status(setup):
    conn, config = setup
    ideas = [{"keyword": "outil test", "avg_monthly_searches": 100}]
    kd.store_ideas(conn, config, ideas)
    conn.execute("UPDATE opportunities SET status='accepted'")
    conn.commit()
    assert kd.store_ideas(conn, config, ideas)["updated"] == 1
    assert conn.execute("SELECT status FROM opportunities").fetchone()[0] == "accepted"


def test_configuration_status_rejects_invalid_customer(monkeypatch, tmp_path):
    path = tmp_path / "google-ads.yaml"
    path.write_text("developer_token: local-test\n", encoding="utf-8")
    monkeypatch.setenv("MARKETING_STUDIO_ADS_CONFIG", str(path))
    monkeypatch.setenv("MARKETING_STUDIO_ADS_CUSTOMER_ID", "12345")
    status = kd.keyword_planner.configuration_status()
    assert status["available"] is False and "identifiant client" in status["reason"]


def test_configuration_status_rejects_config_inside_repository(monkeypatch):
    inside = kd.keyword_planner.ROOT / "requirements-keyword-discovery.txt"
    monkeypatch.setenv("MARKETING_STUDIO_ADS_CONFIG", str(inside))
    monkeypatch.setenv("MARKETING_STUDIO_ADS_CUSTOMER_ID", "1234567890")
    status = kd.keyword_planner.configuration_status()
    assert status["available"] is False and "interdite dans le dépôt" in status["reason"]


def test_configuration_status_reports_missing_optional_package(monkeypatch, tmp_path):
    path = tmp_path / "google-ads.yaml"
    path.write_text("developer_token: local-test\n", encoding="utf-8")
    monkeypatch.setenv("MARKETING_STUDIO_ADS_CONFIG", str(path))
    monkeypatch.setenv("MARKETING_STUDIO_ADS_CUSTOMER_ID", "1234567890")

    def missing(name):
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(kd.keyword_planner.importlib.metadata, "version", missing)
    status = kd.keyword_planner.configuration_status()
    assert status["available"] is False and "google-ads absente" in status["reason"]


def test_disabled_does_not_use_google(monkeypatch):
    def forbidden():
        raise AssertionError("Google must not be called")
    monkeypatch.setattr(kd.keyword_planner, "configuration_status", forbidden)
    assert kd.discovery_status({})["available"] is False


def test_missing_config_blocks_without_call(monkeypatch, tmp_path):
    monkeypatch.setenv("MARKETING_STUDIO_ADS_CONFIG", str(tmp_path / "missing.yaml"))
    monkeypatch.setenv("MARKETING_STUDIO_ADS_CUSTOMER_ID", "1234567890")
    res = kd.keyword_planner.generate_keyword_ideas(["test"], "1002", "2250")
    assert res["status"] == "blocked" and res["ideas"] == []


def use_backend_db(monkeypatch, conn):
    from dashboard.backend import app as backend_app
    db_path = conn.execute("PRAGMA database_list").fetchone()[2]
    monkeypatch.setattr(backend_app, "DB_PATH", db_path)
    return backend_app


def test_keyword_discovery_endpoint_delegates_and_maps_errors(monkeypatch):
    from fastapi import HTTPException
    from dashboard.backend import app as backend_app
    expected = {"status": "blocked", "reason": "pas configuré", "created": 0}
    monkeypatch.setattr(kd, "run_discovery", lambda project_id: expected)
    assert backend_app.keyword_discovery("test") == expected

    def invalid(project_id):
        raise ValueError("projet inconnu")

    monkeypatch.setattr(kd, "run_discovery", invalid)
    with pytest.raises(HTTPException) as exc:
        backend_app.keyword_discovery("inconnu")
    assert exc.value.status_code == 400


def test_opportunities_api_exposes_discovery_without_gsc_metrics(setup, monkeypatch):
    conn, config = setup
    backend_app = use_backend_db(monkeypatch, conn)
    kd.store_ideas(conn, config, [{"keyword": "outil test", "avg_monthly_searches": 120}])
    monkeypatch.setattr(kd, "project_config", lambda project_id: config)
    monkeypatch.setattr(kd, "discovery_status", lambda cfg: {"available": False, "reason": "test bloqué"})
    data = backend_app.opportunities("test")
    row = next(item for item in data["opportunities"] if item["type"] == "keyword_discovery")
    assert row["type_label"] == "nouvelle demande (Keyword Planner)"
    assert row["metrics_28d"] is None
    assert row["evidence"]["avg_monthly_searches"] == 120
    assert data["keyword_discovery"] == {"available": False, "reason": "test bloqué"}


def test_keyword_recommendation_requires_qualification_then_uses_evidence(setup, monkeypatch):
    from fastapi import HTTPException
    conn, config = setup
    backend_app = use_backend_db(monkeypatch, conn)
    kd.store_ideas(conn, config, [{"keyword": "outil test", "avg_monthly_searches": 120}])
    oid = conn.execute("SELECT id FROM opportunities").fetchone()[0]

    with pytest.raises(HTTPException) as exc:
        backend_app.opportunity_to_recommendation(oid)
    assert exc.value.status_code == 409

    note = "La demande correspond au produit; vérifier la page et ses concurrents."
    kd.qualify(conn, config, oid, "edit_page", "commercial", note,
               ["https://example.com/comparison"], "https://example.org/page")
    result = backend_app.opportunity_to_recommendation(oid)
    assert result["ok"] is True
    rec = conn.execute("SELECT * FROM recommendations WHERE id=?", (result["recommendation"]["id"],)).fetchone()
    assert rec["action_type"] == "edit_page" and rec["opportunity_id"] == oid
    assert "Source Google Keyword Planner" in rec["detail"]
    assert "120 recherches/mois" in rec["detail"]
    assert "https://example.org/page" in rec["detail"]
    assert conn.execute("SELECT status FROM opportunities WHERE id=?", (oid,)).fetchone()[0] == "accepted"


def test_recommendation_dedup_preserves_status_and_backfills_opportunity(setup):
    from engine.dedup import upsert_recommendation
    conn, config = setup
    kd.store_ideas(conn, config, [{"keyword": "outil test", "avg_monthly_searches": 120}])
    oid = conn.execute("SELECT id FROM opportunities").fetchone()[0]
    first = upsert_recommendation(
        conn, "test", "Créer le contenu ciblant « outil test »", "new_article",
        detail="première preuve", priority="moyenne")
    conn.execute("UPDATE recommendations SET validation_status='approved' WHERE id=?", (first["id"],))
    conn.commit()
    second = upsert_recommendation(
        conn, "test", "Créer le contenu ciblant « outil test »", "new_article",
        detail="preuve actualisée", priority="haute", opportunity_id=oid)
    assert second["created"] is False and second["id"] == first["id"]
    row = conn.execute("SELECT validation_status,opportunity_id,priority,detail FROM recommendations WHERE id=?",
                       (first["id"],)).fetchone()
    assert row["validation_status"] == "approved"
    assert row["opportunity_id"] == oid
    assert row["priority"] == "haute"
    assert "preuve actualisée" in row["detail"]


def test_planner_does_not_inherit_global_account(monkeypatch):
    available_config(monkeypatch)
    monkeypatch.setenv("MARKETING_STUDIO_ADS_CUSTOMER_ID", "1234567890")
    fake = install_fake_google(monkeypatch)
    result = kd.keyword_planner.generate_keyword_ideas(["test"], "1002", "2250")
    assert result["status"] == "blocked"
    assert fake["requests"] == []
