import pytest
from engine.ads.report_import import HEADERS, normalize_report
from engine.ads.keyword_inputs import combine_keywords
from engine.ads.copy_review import check_copy

ROW = "2026-11-01,1234567890,EUR,123,SEARCH,100,10,4250000,1.5"


def report(rows=ROW, **kw):
    args = dict(project_id="demo", account_id="1234567890", campaign_ids=["123"],
                start="2026-11-01", end="2026-11-02", account_timezone="Europe/Paris",
                data_nature="fixture")
    args.update(kw)
    return normalize_report((",".join(HEADERS)+"\n"+rows+"\n").encode(), **args)


def test_report_exact_units_and_no_fake_subscriber():
    data = report()
    assert data["rows"][0]["cost_micros"] == 4250000
    assert data["rows"][0]["google_ads_conversions"] == "1.5"
    assert data["cac_eur"] is None and data["paid_subscribers"] is None
    assert not data["coverage_complete"]
    assert report(ROW+"\n"+ROW.replace("11-01", "11-02"))["coverage_complete"]
    assert report()["source_sha256"] == data["source_sha256"]


@pytest.mark.parametrize("rows", [ROW+"\n"+ROW, ROW.replace("EUR", "USD"),
    ROW.replace("SEARCH", "VIDEO"), ROW.replace(",123,", ",456,"),
    ROW.replace("1234567890", "9999999999"), ROW.replace("1.5", "NaN"),
    ROW.replace("4250000", "-1"), ROW.replace("11-01", "10-31"), ROW+",extra", ""])
def test_bad_report(rows):
    with pytest.raises(ValueError):
        report(rows)


def test_source_must_be_explicit():
    with pytest.raises(ValueError):
        report(data_nature="real")


def snapshots():
    gsc = {"project_id": "demo", "data_nature": "real", "period": {"start": "2026-11-01", "end": "2026-11-28"},
           "keywords": [{"query": "CRM Vinted", "clicks": 2, "impressions": 50}]}
    planner = {"project_id": "demo", "data_nature": "real", "location_id": "2250", "language_id": "1002",
               "collected_at": "2026-12-01T10:00:00+00:00", "keywords": [
               {"keyword": "crm  vinted", "avg_monthly_searches": 100},
               {"keyword": "autre", "avg_monthly_searches": None}]}
    return gsc, planner


def join(gsc, planner):
    return combine_keywords(project_id="demo", gsc=gsc, planner=planner, location_id="2250", language_id="1002")


def test_join_distinct_sources_and_missing():
    gsc, planner = snapshots()
    a, b = join(gsc, planner)
    assert a["gsc"] is None and a["planner"]["avg_monthly_searches"] is None
    assert b["gsc"]["impressions"] == 50 and b["planner"]["avg_monthly_searches"] == 100
    assert join(None, None) == []


@pytest.mark.parametrize("key,value", [("project_id", "other"), ("location_id", "9999"), ("data_nature", "fixture")])
def test_wrong_snapshot(key, value):
    gsc, planner = snapshots()
    planner[key] = value
    with pytest.raises(ValueError):
        join(gsc, planner)


def test_duplicate_keyword():
    gsc, planner = snapshots()
    gsc["keywords"].append(dict(gsc["keywords"][0]))
    with pytest.raises(ValueError):
        join(gsc, planner)


def copy(**kw):
    args = dict(headlines=["Gérez vos ventes", "Votre tableau de bord", "Analyse de boutique"],
                descriptions=["Découvrez les outils.", "Consultez les fonctionnalités."],
                evidence_ids=["feature-1"], allowed_evidence_ids={"feature-1"})
    args.update(kw)
    return check_copy(**args)


def test_copy_not_launch_ready():
    assert copy()["launch_ready"] is False


@pytest.mark.parametrize("kw", [{"headlines": ["a", "A", "b"]}, {"headlines": ["x"*31, "a", "b"]},
    {"headlines": ["a\n", "b", "c"]}, {"evidence_ids": ["invented"]}, {"descriptions": ["a"]}])
def test_bad_copy(kw):
    with pytest.raises(ValueError):
        copy(**kw)
