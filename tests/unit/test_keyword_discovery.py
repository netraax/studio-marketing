"""Tests sans réseau ni credentials; base temporaire uniquement."""
import json

import pytest

from engine.db import get_connection, upsert_project
from engine import keyword_discovery as kd


@pytest.fixture
def setup(tmp_path):
    config = {
        "project_id": "test", "name": "Test", "site_url": "https://example.org",
        "keyword_discovery": {"enabled": True, "seeds": ["outil test"],
                              "language_id": "1002", "location_id": "2250"},
    }
    conn = get_connection(tmp_path / "test.db")
    upsert_project(conn, config)
    yield conn, config
    conn.close()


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
