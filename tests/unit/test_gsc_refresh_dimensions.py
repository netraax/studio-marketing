"""Le refresh GSC doit collecter tous les jeux de dimensions consommes par les ecrans :
date (vue d'ensemble), query,page (opportunites), date,query (mots-cles), date,page (pages).
Regression : avant, seuls date + query,page etaient collectes — les ecrans mots-cles/pages
restaient vides pour un projet nouveau comme Pianity."""
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from engine.db import migrate, ensure_columns


@pytest.fixture()
def studio(tmp_path, monkeypatch):
    db_path = tmp_path / "test.db"
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    migrate(conn)
    ensure_columns(conn)
    conn.execute(
        "INSERT INTO projects (project_id, name, site_url, gsc_property, created_at) VALUES (?,?,?,?,?)",
        ("pianity", "Pianity", "https://www.pianity.fr", "https://www.pianity.fr/", "t"))
    conn.commit()
    conn.close()

    from dashboard.backend import app as backend
    monkeypatch.setattr(backend, "DB_PATH", db_path)

    calls = []

    def fake_collect(property_url, days=28, dimensions="query,page", allow_fixture=True):
        calls.append({"property_url": property_url, "days": days, "dimensions": dimensions,
                      "allow_fixture": allow_fixture})
        return {
            "data_nature": "real",
            "rows": [{"keys": ["2026-11-30", "pianity"] if "date" in dimensions else ["pianity", "https://www.pianity.fr/"],
                      "clicks": 2, "impressions": 50, "ctr": 0.04, "position": 3.5}],
            "totals": None,
            "period": {"start": "2026-11-03", "end": "2026-11-30", "days": days},
            "errors": [], "warnings": [],
        }

    import engine.gsc as gsc_mod
    monkeypatch.setattr(gsc_mod, "collect_search_analytics", fake_collect)
    return backend, calls, db_path


def test_refresh_collecte_les_quatre_dimensions(studio):
    backend, calls, db_path = studio
    body = backend.refresh_gsc("pianity")
    assert body["ok"] is True, body.get("error")

    dims = {c["dimensions"] for c in calls}
    assert dims == {"date", "query,page", "date,query", "date,page"}
    assert all(c["allow_fixture"] is False for c in calls)
    assert all(c["property_url"] == "https://www.pianity.fr/" for c in calls)

    conn = sqlite3.connect(str(db_path))
    stored = {r[0] for r in conn.execute(
        "SELECT DISTINCT dimensions FROM gsc_stats WHERE project_id='pianity' AND data_nature='real'")}
    conn.close()
    assert {"date", "query,page", "date,query", "date,page"} <= stored


def test_refresh_necrit_rien_si_collecte_en_erreur(studio):
    backend, calls, db_path = studio

    import engine.gsc as gsc_mod
    def failing_collect(property_url, days=28, dimensions="query,page", allow_fixture=True):
        return {"data_nature": "error", "rows": [], "totals": None,
                "period": {"days": days}, "errors": ["Permission denied"], "warnings": []}
    gsc_mod.collect_search_analytics = failing_collect

    body = backend.refresh_gsc("pianity")
    assert body["ok"] is False

    conn = sqlite3.connect(str(db_path))
    n = conn.execute("SELECT COUNT(*) FROM gsc_stats WHERE project_id='pianity'").fetchone()[0]
    conn.close()
    assert n == 0
