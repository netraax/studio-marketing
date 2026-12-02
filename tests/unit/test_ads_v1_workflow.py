"""Tests offline de la V1 ads: persistance, jointures, brouillons et blocage écriture."""
import json
import sqlite3

import pytest

from engine.db import migrate
from engine.ads.campaign_create import create_search_campaign
from engine.ads.drafts import list_drafts, review_draft, save_draft
from engine.ads.estimates import estimate_draft
from engine.ads.performance import load_performance, sync_project_performance
from engine.ads.profitability import add_conversion_fact, profitability_summary
from engine.ads.research import create_keyword_recommendations, keyword_research_rows, persist_keyword_metrics

CONFIG = {"project_id": "alpha", "name": "Alpha", "site_url": "https://example.com",
          "google_ads": {"drafts_enabled": True, "max_daily_budget_minor": 5000, "customer_id": "1234567890"}}


@pytest.fixture
def conn():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    migrate(db)
    yield db
    db.close()


def v2(budget=3000):
    return {"schema_version": 2, "project_id": "alpha", "campaign_name": "Alpha Search",
            "objective": "paid_subscription", "platform": "google_search", "currency": "EUR",
            "geo_targets": [{"location_id": "2250", "name": "France"}],
            "language_targets": [{"language_id": "1002", "name": "français"}],
            "daily_budget_minor": budget, "start_date": "2027-01-01", "end_date": "2027-01-07",
            "ad_groups": [{"name": "Gestion", "keywords": [{"text": "logiciel gestion vinted", "match_type": "exact"}],
                           "headlines": ["Gérez votre activité", "Logiciel pour vendeurs", "Pilotez vos annonces"],
                           "descriptions": ["Un outil clair pour suivre vos annonces et votre stock.",
                                            "Préparez vos campagnes avec des données mesurées."],
                           "landing_url": "https://example.com/produit", "cpc_bid_micros": 500000}],
            "bidding_strategy": "manual_cpc", "measurement_status": "planned",
            "assumptions": {"conversion_rate_bps": 200, "contribution_minor": 1500}}


def test_sync_performance_is_deduplicated_and_filterable(conn, monkeypatch):
    conn.execute("INSERT INTO projects(project_id,name,site_url,created_at) VALUES (?,?,?,?)",
                 ("alpha", "Alpha", "https://example.com", "t"))
    conn.commit()
    calls = []
    def fake_overview(config, days=30):
        calls.append(days)
        return {"status": "completed", "data_nature": "real",
                "customer": {"customer_id": "1234567890"}, "period": {"start": "2026-04-01", "end": "2026-04-01"},
                "rows": [{"campaign_id": "c1", "campaign_name": "Camp 1", "campaign_status": "PAUSED",
                          "date": "2026-04-01", "impressions": 100, "clicks": 5,
                          "cost_micros": 10000000, "conversions": 1.0, "conversions_value": 20.0}],
                "row_count": 1}
    monkeypatch.setattr("engine.ads.performance.fetch_campaign_performance", fake_overview)
    first = sync_project_performance(conn, "alpha", CONFIG, days=30)
    second = sync_project_performance(conn, "alpha", CONFIG, days=30)
    assert first["upserted_count"] == 1 and second["upserted_count"] == 1
    assert conn.execute("SELECT COUNT(*) FROM ads_performance_daily").fetchone()[0] == 1
    loaded = load_performance(conn, "alpha", start="2026-04-01", end="2026-04-01", campaign_id="c1")
    assert loaded["summary"]["clicks"] == 5
    assert loaded["summary"]["cost_micros"] == 10000000
    assert loaded["row_count"] == 1


def test_keyword_persistence_history_and_seo_join(conn):
    conn.execute("INSERT INTO projects(project_id,name,site_url,created_at) VALUES (?,?,?,?)",
                 ("alpha", "Alpha", "https://example.com", "t"))
    conn.execute("""INSERT INTO gsc_stats
        (project_id, dimensions, dimension_keys, start_date, end_date, clicks, impressions, ctr, position, data_nature, collected_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        ("alpha", "query,page", "logiciel gestion vinted|https://example.com/", "2026-04-01", "2026-04-28",
         3, 40, 0.075, 8.0, "real", "t"))
    conn.commit()
    ideas = [{"keyword": "Logiciel gestion Vinted", "avg_monthly_searches": 1000, "competition": "LOW",
              "competition_index": 21, "low_top_of_page_bid_micros": 300000, "high_top_of_page_bid_micros": 900000}]
    first = persist_keyword_metrics(conn, "alpha", ideas, language_id="1002", location_id="2250")
    duplicate = persist_keyword_metrics(conn, "alpha", ideas, language_id="1002", location_id="2250")
    assert first["created"] == 1 and duplicate["created"] == 0 and duplicate["observations"] == 0
    rows = keyword_research_rows(conn, "alpha")["rows"]
    row = next(item for item in rows if item["keyword_normalized"] == "logiciel gestion vinted")
    assert row["relation"] == "planner_et_seo"
    assert row["seo"]["impressions"] == 40
    recs = create_keyword_recommendations(conn, "alpha", ["logiciel gestion vinted"])
    assert recs["count"] == 1


def test_v2_estimate_draft_review_and_write_blocked(conn):
    planner = [{"keyword_text": "logiciel gestion vinted", "avg_monthly_searches": 1000,
                "low_top_of_page_bid_micros": 300000, "high_top_of_page_bid_micros": 900000}]
    estimate = estimate_draft(v2(), planner)
    assert estimate["scenarios"]["clicks_per_day_high"] == 100
    assert estimate["scenarios"]["conversions_per_day_high"] == 2
    saved = save_draft(conn, CONFIG, v2())
    assert saved["campaign"]["version"] == 1
    cid = saved["campaign"]["campaign_id"]
    listed = list_drafts(conn, CONFIG)["drafts"][0]
    assert listed["keyword_count"] == 1
    blocked = create_search_campaign(conn, CONFIG, cid, validate_only=True)
    assert blocked["status"] == "blocked"
    assert any("validation humaine" in reason for reason in blocked["reasons"])
    reviewed = review_draft(conn, CONFIG, cid, version=1, digest=saved["campaign"]["digest"],
                            decision="reviewed_local", reason="Relu sans lancement")
    assert reviewed["campaign"]["status"] == "reviewed_local"
    still_blocked = create_search_campaign(conn, CONFIG, cid, validate_only=True)
    assert still_blocked["status"] == "blocked"
    assert any("lecture seule" in reason for reason in still_blocked["reasons"])
    assert conn.execute("SELECT COUNT(*) FROM ads_operations").fetchone()[0] >= 2


def test_disabled_project_creation_returns_blocked_not_exception(conn):
    disabled = {**CONFIG, "google_ads": {"drafts_enabled": False, "max_daily_budget_minor": 5000}}
    result = create_search_campaign(conn, disabled, "missing", validate_only=True)
    assert result["status"] == "blocked"
    assert any("non activée" in reason or "plafond budgétaire" in reason for reason in result["reasons"])


def test_business_profitability_distinguishes_platform_and_facts(conn):
    conn.execute("INSERT INTO projects(project_id,name,site_url,created_at) VALUES (?,?,?,?)",
                 ("alpha", "Alpha", "https://example.com", "t"))
    conn.execute("""INSERT INTO ads_performance_daily
        (project_id,customer_id,campaign_id,campaign_name,campaign_status,date,impressions,clicks,cost_micros,conversions,conversions_value,collected_at,data_nature)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        ("alpha", "123", "c1", "Camp", "PAUSED", "2026-04-01", 100, 10, 500000, 2, 10.0, "t", "real"))
    conn.commit()
    first = add_conversion_fact(conn, "alpha", occurred_at="2026-04-01T10:00:00Z",
                                fact_type="paid_subscription", source="payment_provider",
                                external_id="sub_1", campaign_id="c1", value_minor=1900)
    duplicate = add_conversion_fact(conn, "alpha", occurred_at="2026-04-01T10:00:00Z",
                                    fact_type="paid_subscription", source="payment_provider",
                                    external_id="sub_1", campaign_id="c1", value_minor=1900)
    assert first["created"] and not duplicate["created"]
    summary = profitability_summary(conn, "alpha", start="2026-04-01", end="2026-04-01")
    assert summary["ads_platform"]["clicks"] == 10
    assert summary["comparison"]["paid_subscriptions"] == 1
    assert summary["comparison"]["cost_per_paid_subscription_micros"] == 500000


def test_disabled_project_policy_is_explicit_without_sql_error(conn):
    cfg = {"project_id": "alpha", "name": "Alpha", "site_url": "https://example.com",
           "google_ads": {"drafts_enabled": False}}
    listed = list_drafts(conn, cfg)
    assert listed["drafts"] == []
    assert listed["policy"]["enabled"] is False
    assert listed["policy"]["write_enabled"] is False


def test_workplan_integrates_ads_sync_and_recommendation(conn):
    from engine.dedup import upsert_recommendation
    from engine.workplan import generate_candidates, project_state
    conn.execute("INSERT INTO projects(project_id,name,site_url,created_at) VALUES (?,?,?,?)",
                 ("alpha", "Alpha", "https://example.com", "t"))
    conn.execute("""CREATE TABLE IF NOT EXISTS devin_runs (
        run_id TEXT, project_id TEXT, mission_type TEXT, status TEXT, started_at TEXT, ended_at TEXT)""")
    upsert_recommendation(conn, "alpha", "Évaluer une campagne Search", "ads_campaign",
                          detail="test", priority="haute", evidence="test")
    conn.commit()
    state = project_state(conn, "alpha")
    types = {item["mission_type"] for item in generate_candidates(state)}
    assert "ads_opportunite" in types
    assert "ads_mesure" in types


def test_creation_reservation_is_persistent_and_one_shot(conn):
    from engine.ads.campaign_create import reserve_remote_creation, record_remote_creation

    head = save_draft(conn, CONFIG, v2())["campaign"]
    cid, digest = head["campaign_id"], head["digest"]
    review_draft(conn, CONFIG, cid, version=1, digest=digest,
                 decision="reviewed_local", reason="Relu sans lancement")
    conn.execute("UPDATE ads_write_policy SET write_enabled=1 WHERE project_id=?", ("alpha",))
    conn.commit()
    assert not reserve_remote_creation(conn, "alpha", cid, "123", digest, 2, 3000)
    assert not reserve_remote_creation(conn, "alpha", cid, "123", digest, 1, 5001)
    assert reserve_remote_creation(conn, "alpha", cid, "123", digest, 1, 3000)
    assert not reserve_remote_creation(conn, "alpha", cid, "123", digest, 1, 3000)
    record_remote_creation(conn, "alpha", cid, "customers/123/campaigns/456")
    item = list_drafts(conn, CONFIG)["drafts"][0]
    assert item["remote_status"] == "created_paused"
    assert item["remote_resource_name"] == "customers/123/campaigns/456"
    assert not reserve_remote_creation(conn, "alpha", cid, "123", digest, 1, 3000)


def test_campaign_analysis_keeps_independent_scoped_recommendations(conn):
    from engine.ads.insights import analyze_account_performance, persist_analysis_recommendations
    conn.execute("INSERT INTO projects(project_id,name,site_url,created_at) VALUES (?,?,?,?)",
                 ("alpha", "Alpha", "https://example.com", "t"))
    conn.commit()
    def assessment(cid, clicks, conversions):
        return analyze_account_performance({
            "filters": {"campaign_id": cid}, "customer": {"customer_id": "123"},
            "period": {"start": "2026-04-01", "end": "2026-04-07"},
            "row_count": 1, "summary": {"clicks": clicks, "conversions": conversions,
                                         "impressions": 100, "cost_micros": 5000000},
        })
    a = assessment("A", 10, 0)
    b = assessment("B", 10, 0)
    assert a["scope"]["campaign_id"] == "A"
    assert any(r["type"] == "measurement" for r in a["recommendations"])
    assert 1 <= len(a["recommendations"]) <= 3
    first = persist_analysis_recommendations(conn, "alpha", a)
    other = persist_analysis_recommendations(conn, "alpha", b)
    repeated = persist_analysis_recommendations(conn, "alpha", a)
    assert first["recommendations"][0]["id"] != other["recommendations"][0]["id"]
    assert first["recommendations"][0]["id"] == repeated["recommendations"][0]["id"]
    assert assessment("C", 10, 2)["strengths"]


def test_no_delivery_analysis_does_not_claim_results():
    from engine.ads.insights import analyze_account_performance
    result = analyze_account_performance({"row_count": 0, "summary": {"clicks": 0}})
    assert result["summary"] is None
    assert result["strengths"] == []
    assert result["recommendations"][0]["type"] == "monitoring"


def test_keyword_market_selection_does_not_mix_bids(conn):
    conn.execute("INSERT INTO projects(project_id,name,site_url,created_at) VALUES (?,?,?,?)",
                 ("alpha", "Alpha", "https://example.com", "t"))
    conn.commit()
    for market, bid in [("2250", 300000), ("2056", 900000)]:
        persist_keyword_metrics(conn, "alpha", [{
            "keyword": "logiciel gestion vinted", "avg_monthly_searches": 100,
            "low_top_of_page_bid_micros": bid, "high_top_of_page_bid_micros": bid * 2,
        }], language_id="1002", location_id=market)
    fr = keyword_research_rows(conn, "alpha", language_id="1002", location_id="2250")
    be = keyword_research_rows(conn, "alpha", language_id="1002", location_id="2056")
    assert fr["rows"][0]["planner"]["low_top_of_page_bid_micros"] == 300000
    assert be["rows"][0]["planner"]["low_top_of_page_bid_micros"] == 900000
