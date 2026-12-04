"""Regression : la mise a niveau des specs de missions doit aussi couvrir
l'evolution d'attributs sur des etapes existantes (ex. manual passe a True).

Sans cela, une mission creee avant l'amelioration garde sa spec figee : l'etape
deploy_wait d'un suivi d'implementation edit_page restait auto-only alors que la
verification automatique est volontairement non concluante pour ce type — mission
impossible a terminer (blocage reel constate sur pianity suivi-impl:4)."""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from engine import workplan as wp


def make_conn():
    conn = sqlite3.connect(":memory:")
    conn.execute("""CREATE TABLE workplan_missions(
        id INTEGER PRIMARY KEY, project_id TEXT, mission_key TEXT, plan_date TEXT, theme TEXT,
        title TEXT, mission_type TEXT, priority TEXT, status TEXT, estimated_minutes INTEGER,
        reason TEXT, instructions_json TEXT, verify_spec_json TEXT, links_json TEXT,
        evidence_json TEXT, completion_mode TEXT, total_steps INTEGER, created_at TEXT, updated_at TEXT,
        completed_steps INTEGER DEFAULT 0
    )""")
    return conn


def candidate():
    return wp.tmpl_suivi_implementation({"id": 4, "run_id": "run-x"})


def test_attribute_evolution_upgrades_in_progress_mission():
    conn = make_conn()
    # ancienne spec figee : memes ids d'etapes mais deploy_wait sans manual=True,
    # mission deja avancee (preuves presentes) — l'ancienne condition ne upgradait pas
    new_spec = candidate()["verify"]
    old_steps = [dict(s) for s in new_spec["steps"]]
    for s in old_steps:
        if s["id"] == "deploy_wait":
            s.pop("manual", None)
    old_spec = {"steps": old_steps}
    evidence = {"devin_done": {"proof": "mission terminee"}, "_cache": {}}
    conn.execute("""INSERT INTO workplan_missions VALUES
        (1,'pianity','suivi-impl:4','2026-12-02','suivi','Finaliser','suivi_implementation','haute','en_cours',20,
         'raison','[]',?, '{}', ?, 'mixte',9,'','',7)""",
        (json.dumps(old_spec), json.dumps(evidence)))
    conn.commit()

    wp.upsert_missions(conn, "pianity", [candidate()])
    row = conn.execute(
        "SELECT verify_spec_json, completed_steps FROM workplan_missions WHERE id=1").fetchone()
    conn.close()
    spec = json.loads(row[0])
    deploy = next(s for s in spec["steps"] if s["id"] == "deploy_wait")
    assert deploy.get("manual") is True
    # la progression et les preuves ne sont pas touchees par la mise a niveau
    assert row[1] == 7


def test_no_upgrade_when_a_step_disappears():
    conn = make_conn()
    new_spec = candidate()["verify"]
    # l'ancienne spec contient une etape absente du nouveau template :
    # remplacer ferait perdre ses preuves — on conserve conservateur
    old_spec = {"steps": new_spec["steps"] + [{"id": "ancienne_etape", "type": "manual", "manual": True}]}
    conn.execute("""INSERT INTO workplan_missions VALUES
        (1,'pianity','suivi-impl:4','2026-12-02','suivi','Finaliser','suivi_implementation','haute','en_cours',20,
         'raison','[]',?, '{}', ?, 'mixte',10,'','',5)""",
        (json.dumps(old_spec), json.dumps({"ancienne_etape": {"proof": "x"}})))
    conn.commit()

    wp.upsert_missions(conn, "pianity", [candidate()])
    row = conn.execute("SELECT verify_spec_json FROM workplan_missions WHERE id=1").fetchone()
    conn.close()
    spec = json.loads(row[0])
    assert any(s["id"] == "ancienne_etape" for s in spec["steps"])


def test_final_impl_with_active_mission_regenerates_candidate():
    # implementation production_confirmee mais mission suivi encore active :
    # le candidat doit etre regenere pour que la mise a niveau de spec l'atteigne
    state = {
        "signals": {}, "recs": [], "runs": [], "versions": {}, "hot_opportunities": 0,
        "last_engine_cycle": None, "published": [], "measurements": [],
        "active_mission_types": {"suivi_implementation"},
        "active_mission_keys": {"suivi_implementation": {"suivi-impl:4"}},
        "latest_ads_sync": None, "ads_draft_count": 0,
        "impls": [{"id": 4, "status": "production_confirmee", "rec_ids": "22", "run_id": "run-x"}],
    }
    keys = [c["mission_key"] for c in wp.generate_candidates(state)]
    assert "suivi-impl:4" in keys


def test_final_impl_without_active_mission_not_regenerated():
    state = {
        "signals": {}, "recs": [], "runs": [], "versions": {}, "hot_opportunities": 0,
        "last_engine_cycle": None, "published": [], "measurements": [],
        "active_mission_types": set(),
        "active_mission_keys": {},
        "latest_ads_sync": None, "ads_draft_count": 0,
        "impls": [{"id": 4, "status": "production_confirmee", "rec_ids": "22", "run_id": "run-x"}],
    }
    keys = [c["mission_key"] for c in wp.generate_candidates(state)]
    assert "suivi-impl:4" not in keys


def test_identical_spec_not_rewritten_but_harmless():
    conn = make_conn()
    spec = candidate()["verify"]
    conn.execute("""INSERT INTO workplan_missions VALUES
        (1,'pianity','suivi-impl:4','2026-12-02','suivi','Finaliser','suivi_implementation','haute','en_cours',20,
         'raison','[]',?, '{}', '{}', 'mixte',9,'','',3)""",
        (json.dumps(spec),))
    conn.commit()
    wp.upsert_missions(conn, "pianity", [candidate()])
    row = conn.execute("SELECT verify_spec_json FROM workplan_missions WHERE id=1").fetchone()
    conn.close()
    assert json.loads(row[0])["steps"][-1]["id"] == "production"
