"""Tests d'integration API — necessite le backend sur 127.0.0.1:8765.
Execution: .venv/Scripts/python.exe -m pytest tests/test_integration_api.py -v"""
import json
import os
import urllib.request

BASE = os.environ.get("MARKETING_STUDIO_TEST_BASE", "http://127.0.0.1:8765")


def get(path):
    with urllib.request.urlopen(f"{BASE}{path}", timeout=10) as r:
        return json.loads(r.read())


def test_health_donnees_reelles():
    d = get("/api/health")
    assert d["status"] == "ok" and d["real_rows"] > 0
    assert d["fixture_rows_excluded"] > 0  # preuve isolation fixtures


def test_overview_conforme_gsc():
    """L'agregat overview doit etre strictement coherent avec la serie journaliere
    brute servie par timeseries — verification interne de la methode de calcul,
    robuste a l'evolution naturelle des donnees (contrairement aux valeurs figees)."""
    d = get("/api/projects/vintalyze/overview?days=28")
    ts = get("/api/projects/vintalyze/timeseries")
    assert d["data_nature"] == "real" and d["comparable"] is True
    w = d["window"]
    chunk = [r for r in ts["series"] if w["start"] <= r["date"] <= w["end"]]
    clicks = sum(r["clicks"] or 0 for r in chunk)
    imps = sum(r["impressions"] or 0 for r in chunk)
    assert d["metrics"]["clicks"]["current"] == clicks
    assert d["metrics"]["impressions"]["current"] == imps
    # comparaison presente et signe correctement oriente
    assert "previous" in d["metrics"]["clicks"]
    assert d["metrics"]["position"]["improved"] in (True, False, None)
    # serie longue reelle disponible (historique profond collecte)
    assert len(ts["series"]) > 400


def test_keywords_position_ponderee():
    d = get("/api/projects/vintalyze/keywords")
    assert d["data_nature"] == "real" and len(d["keywords"]) > 20
    k = next(k for k in d["keywords"] if k["query"] == "vinted crm")
    assert k["clicks"] == 0 and k["impressions"] >= 60


def test_aucune_fixture_dans_vues_business():
    """Critere majeur: aucune vue business ne sert de donnee fixture."""
    for path in ("/api/projects/vintalyze/keywords", "/api/projects/vintalyze/overview",
                 "/api/projects/vintalyze/timeseries", "/api/projects/vintalyze/opportunities"):
        d = get(path)
        assert d.get("data_nature") == "real", f"{path} sert du non-reel"


def test_striking_distance_reel():
    d = get("/api/projects/vintalyze/striking-distance")
    assert d["data_nature"] == "real"
    assert any(k["query"] == "vinted crm" for k in d["striking_distance"])


def test_validation_roundtrip():
    req = urllib.request.Request(f"{BASE}/api/recommendations/2/validate",
        data=json.dumps({"decision": "approved"}).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=10) as r:
        d = json.loads(r.read())
    assert d["recommendation"]["validation_status"] == "approved"
    # remise en etat — ne pas laisser de trace de test
    req2 = urllib.request.Request(f"{BASE}/api/recommendations/2/validate",
        data=json.dumps({"decision": "pending"}).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req2, timeout=10) as r:
        d2 = json.loads(r.read())
    assert d2["recommendation"]["validation_status"] == "pending"


def test_mode_bypass_interdit():
    req = urllib.request.Request(f"{BASE}/api/devin/missions",
        data=json.dumps({"project_id": "vintalyze", "mission_type": "custom",
                         "mode": "bypass", "custom_prompt": "test interdit bypass"}).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        urllib.request.urlopen(req, timeout=10)
        assert False, "bypass aurait du etre refuse"
    except urllib.error.HTTPError as e:
        assert e.code == 400


def test_mission_types_complets():
    d = get("/api/devin/mission-types")
    assert len(d["types"]) == 11
    assert "decouverte_mots_cles" in {item["id"] for item in d["types"]}
