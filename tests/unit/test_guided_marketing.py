"""Tests des signaux du guide et de la collecte réelle (sans appels externes)."""
from datetime import date, timedelta

from engine import workplan as wp
from engine import gsc


def base_state(**signals):
    today = date.today().isoformat()
    return {
        "signals": {"gsc_latest": today, "query_window_end": today, **signals},
        "runs": [], "active_mission_types": set(), "published": [],
        "hot_opportunities": 0,
    }


def test_low_visibility_suggests_discovery():
    out = wp.targeted_candidates(base_state(query_rows=8, query_impressions=120))
    assert len(out) == 1
    assert out[0]["links"]["devin_mission_type"] == "decouverte_mots_cles"
    assert out[0]["verify"]["steps"][1]["manual"] is True


def test_comparable_drop_suggests_competitor_analysis():
    out = wp.targeted_candidates(base_state(previous_clicks=40, recent_clicks=20))
    assert out[0]["links"]["devin_mission_type"] == "analyse_concurrentielle"


def test_no_data_is_not_a_business_conclusion():
    out = wp.targeted_candidates(base_state(gsc_latest=None, query_rows=0))
    assert [m["mission_type"] for m in out] == ["guided_gsc"]


def test_no_duplicate_active_or_recent_analysis():
    s = base_state(query_rows=8, query_impressions=120)
    s["active_mission_types"].add("guided_decouverte_mots_cles")
    assert wp.targeted_candidates(s) == []
    s["active_mission_types"].clear()
    s["runs"] = [{"mission_type": "decouverte_mots_cles", "status": "completed",
                  "ended_at": date.today().isoformat()}]
    assert wp.targeted_candidates(s) == []


def test_impact_waits_for_data():
    s = base_state()
    s["published"] = [{"validated_at": (date.today()-timedelta(days=10)).isoformat()}]
    assert wp.targeted_candidates(s) == []
    s["published"][0]["validated_at"] = (date.today()-timedelta(days=30)).isoformat()
    assert wp.targeted_candidates(s)[0]["links"]["devin_mission_type"] == "analyse_impact"


def test_guidance_routes():
    assert wp.step_action("guided_gsc", "gsc_refresh", {})["screen"] == "overview"
    assert wp.step_action("guided_ads_analysis", "ads_analysis_review", {})["screen"] == "ads"
    action = wp.step_action("guided_opportunites", "guided_run", {"devin_mission_type": "opportunites"})
    assert action["focus"]["mission_type"] == "opportunites"


def test_ads_alert_does_not_claim_unprofitability():
    s = base_state(ads_spend_without_conversion=[{"campaign_id": "123", "name": "Search", "clicks": 22}])
    s["latest_ads_sync"] = date.today().isoformat()
    out = wp.targeted_candidates(s)
    assert out[0]["mission_type"] == "guided_ads_analysis"
    assert "Search" in out[0]["reason"]


def test_json_error_is_not_real_collection(monkeypatch):
    monkeypatch.setattr(gsc, "check_credentials", lambda: {"tier": 1, "available": {"gsc": True}})
    monkeypatch.setattr(gsc, "run_adapter_script", lambda *a, **k: {"ok": True, "json": {"error": "denied"}})
    out = gsc.collect_search_analytics("sc-domain:example.com", allow_fixture=False)
    assert out["data_nature"] == "error"
    assert out["errors"]
