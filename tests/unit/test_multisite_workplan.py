"""Cross-project workplan regression tests; isolated SQLite, no network."""
import sqlite3
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from dashboard.backend import app as api

@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / "test.sqlite"
    def connect():
        c = sqlite3.connect(path)
        c.row_factory = sqlite3.Row
        return c
    with connect() as c:
        c.executescript("""
        CREATE TABLE projects(project_id TEXT PRIMARY KEY, active INTEGER);
        INSERT INTO projects VALUES ('alpha',1),('beta',1),('third-site',1);
        CREATE TABLE workplan_missions(id INTEGER PRIMARY KEY, project_id TEXT,
            status TEXT, verify_spec_json TEXT, evidence_json TEXT, ignore_reason TEXT,
            status_updated_at TEXT, plan_date TEXT);
        INSERT INTO workplan_missions(id,project_id,status) VALUES
            (1,'alpha','a_faire'),(2,'beta','a_faire'),(3,'third-site','a_faire');
        CREATE TABLE workplan_state(project_id TEXT PRIMARY KEY, active_mission_id INTEGER,
            guided INTEGER DEFAULT 0, budget_minutes INTEGER, updated_at TEXT);
        CREATE TABLE workplan_manual_steps(mission_id INTEGER, step_id TEXT, validated_at TEXT,
            PRIMARY KEY(mission_id,step_id));
        """)
    monkeypatch.setattr(api, "db", connect)
    monkeypatch.setattr(api.wp, "get_daily_plan", lambda *args: None)
    return connect

def test_foreign_active_mission_is_rejected(store):
    with pytest.raises(HTTPException) as exc:
        api.put_workplan_state("alpha", api.WorkplanStateInput(active_mission_id=2, guided=True))
    assert exc.value.status_code == 404
    with store() as c:
        assert c.execute("SELECT COUNT(*) FROM workplan_state").fetchone()[0] == 0

def test_third_project_can_activate_own_mission(store):
    assert api.put_workplan_state("third-site", api.WorkplanStateInput(active_mission_id=3, guided=True))["ok"]
    with store() as c:
        assert c.execute("SELECT active_mission_id FROM workplan_state WHERE project_id='third-site'").fetchone()[0] == 3

def test_corrupt_active_link_is_cleared(store):
    with store() as c:
        c.execute("INSERT INTO workplan_state VALUES ('alpha',2,1,30,'now')")
    result = api.get_workplan_state("alpha")
    assert result["active_mission"] is None
    assert result["active_mission_id"] is None
    assert result["guided"] is False

@pytest.mark.parametrize("action", ["validate","unvalidate","ignore","postpone","reactivate"])
def test_foreign_mission_mutations_are_rejected(store, action):
    actions = {
        "validate": lambda: api.validate_manual_step(2, api.ManualStepInput(step_id="review"), "alpha"),
        "unvalidate": lambda: api.unvalidate_manual_step(2, "review", "alpha"),
        "ignore": lambda: api.ignore_workplan_mission(2, api.IgnoreInput(reason="not relevant"), "alpha"),
        "postpone": lambda: api.postpone_workplan_mission(2, "alpha"),
        "reactivate": lambda: api.reactivate_workplan_mission(2, "alpha"),
    }
    with pytest.raises(HTTPException) as exc:
        actions[action]()
    assert exc.value.status_code == 404
    with store() as c:
        assert c.execute("SELECT status FROM workplan_missions WHERE id=2").fetchone()[0] == "a_faire"

def test_active_devin_runs_filtered_on_server(monkeypatch):
    def run(project):
        return SimpleNamespace(project_id=project, status="running", events=[],
                               to_dict=lambda **kw: {"project_id": project})
    monkeypatch.setattr(api.manager, "runs", {"a":run("alpha"),"b":run("beta"),"c":run("third-site")})
    monkeypatch.setattr(api.manager, "history", lambda project: [])
    assert api.list_devin_missions("third-site")["active"] == [{"project_id":"third-site"}]
