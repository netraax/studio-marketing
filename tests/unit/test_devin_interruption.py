"""Unit tests for interrupted revision recovery; no Devin session or network."""
import sqlite3
from unittest.mock import Mock, patch
from dashboard.backend import implementations as impl

def database():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE implementations(id INTEGER PRIMARY KEY, status TEXT);
        INSERT INTO implementations VALUES(1,'correction_en_cours');
        CREATE TABLE devin_runs(run_id TEXT PRIMARY KEY, status TEXT, mode TEXT);
        INSERT INTO devin_runs VALUES('old','interrupted','accept-edits');
    """)
    impl.ensure_revision_table(conn)
    conn.execute("INSERT INTO implementation_revisions(implementation_id,feedback,run_id,status,created_at,extra_prompt) VALUES(1,'Corriger le titre','old','en_cours','now','Conserver le texte')")
    conn.commit()
    return conn

def test_interrupted_revision_unblocks():
    conn = database()
    impl.revision_status_sync(conn, 1)
    assert conn.execute("SELECT status FROM implementations").fetchone()[0] == "correction_echouee"
    assert conn.execute("SELECT status FROM implementation_revisions").fetchone()[0] == "echouee"
    conn.close()

def test_resume_preserves_feedback_and_extra_prompt():
    conn = database()
    with patch.object(impl, "implementation_detail", return_value={"status":"correction_echouee"}), patch.object(impl, "start_correction", return_value={"ok": True}) as start:
        assert impl.resume_implementation(conn, Mock(), 1)["ok"]
        assert start.call_args.args[3] == "Corriger le titre"
        assert "Conserver le texte" in start.call_args.args[4]
        assert not start.call_args.kwargs["resume_initial"]
    conn.close()

def test_no_retry_while_running():
    conn = database()
    with patch.object(impl, "implementation_detail", return_value={"status":"correction_en_cours"}), patch.object(impl, "start_correction") as start:
        assert not impl.resume_implementation(conn, Mock(), 1)["ok"]
        start.assert_not_called()
    conn.close()
