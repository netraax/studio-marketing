"""Regression : une mission Devin terminee sans aucune modification ne doit plus
rester coincee en "en_cours" (aucun bouton d'action dans le dashboard).

Attendu :
- run termine + worktree identique a la base => statut sans_modification et
  recommandation redevenue implementable (lifecycle approuvee)
- run termine + modifications non commitees => modifications_pretes (comportement existant)
- run termine + commits sur la branche malgre la consigne => modifications_pretes
  (ne jamais masquer un travail reel)
"""
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from engine.db import migrate, ensure_columns
from dashboard.backend.implementations import implementation_detail, ensure_revision_table


def sh(args, cwd):
    return subprocess.run(["git"] + args, cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


@pytest.fixture()
def workspace(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    sh(["init", "-b", "master"], repo)
    sh(["config", "user.email", "test@example.com"], repo)
    sh(["config", "user.name", "Test"], repo)
    (repo / "file.txt").write_text("base\n", encoding="utf-8")
    sh(["add", "file.txt"], repo)
    sh(["commit", "-m", "base"], repo)
    base = sh(["rev-parse", "HEAD"], repo)

    wt = tmp_path / "wt-impl"
    sh(["worktree", "add", str(wt), "-b", "seo/impl-test", base], repo)

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    migrate(conn)
    ensure_columns(conn)
    ensure_revision_table(conn)
    conn.executescript("""
        CREATE TABLE devin_runs(run_id TEXT PRIMARY KEY, project_id TEXT, mission_type TEXT,
                                status TEXT, mode TEXT, session_id TEXT, started_at TEXT,
                                ended_at TEXT, usage_json TEXT, error TEXT, events_json TEXT);
    """)
    conn.execute(
        "INSERT INTO recommendations(id,project_id,created_at,action_type,lifecycle,validation_status,title,detail) "
        "VALUES (2,'vintalyze','t','technical_fix','en_cours','approved','Ajouter canonical','detail')")
    conn.execute(
        """INSERT INTO implementations (id, project_id, run_id, branch, worktree_path, base_branch,
           created_at, status, base_commit) VALUES (9,'vintalyze','run-9','seo/impl-test',?, 'master','t','en_cours',?)""",
        (str(wt), base))
    conn.execute("INSERT INTO implementation_recs VALUES (9, 2)")
    conn.commit()
    return conn, wt, base


def set_run(conn, status):
    conn.execute("DELETE FROM devin_runs")
    conn.execute("INSERT INTO devin_runs(run_id,project_id,status) VALUES ('run-9','vintalyze',?)", (status,))
    conn.commit()


def test_mission_terminee_sans_modification(workspace):
    conn, wt, base = workspace
    set_run(conn, "completed")
    detail = implementation_detail(conn, 9)
    assert detail["status"] == "sans_modification"
    row = conn.execute("SELECT status FROM implementations WHERE id=9").fetchone()
    assert row["status"] == "sans_modification"
    # la recommandation redevient implementable au lieu de rester en_cours
    rec = conn.execute("SELECT lifecycle FROM recommendations WHERE id=2").fetchone()
    assert rec["lifecycle"] == "approuvee"
    ev = conn.execute(
        "SELECT event_type FROM recommendation_events WHERE recommendation_id=2 ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert ev["event_type"] == "mission_terminee_sans_modification"
    conn.close()


def test_mission_terminee_avec_modifications_non_commitees(workspace):
    conn, wt, base = workspace
    (wt / "seo.txt").write_text("travail seo\n", encoding="utf-8")
    set_run(conn, "completed")
    detail = implementation_detail(conn, 9)
    assert detail["status"] == "modifications_pretes"
    conn.close()


def test_mission_terminee_avec_commits_sur_la_branche(workspace):
    conn, wt, base = workspace
    (wt / "seo.txt").write_text("travail seo\n", encoding="utf-8")
    sh(["add", "seo.txt"], wt)
    sh(["commit", "-m", "travail seo"], wt)
    set_run(conn, "completed")
    detail = implementation_detail(conn, 9)
    assert detail["status"] == "modifications_pretes"
    conn.close()


def test_mission_echouee_reste_bloquee(workspace):
    conn, wt, base = workspace
    set_run(conn, "interrupted")
    detail = implementation_detail(conn, 9)
    assert detail["status"] == "bloquee"
    conn.close()
