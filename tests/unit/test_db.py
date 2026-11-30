"""Tests de persistance — anti-doublons, isolation projets, migrations."""
import sys, sqlite3
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from engine.db import connect, migrate, insert_gsc_rows


def fresh():
    conn = connect(Path(":memory:")) if False else sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    migrate(conn)
    return conn


def test_migrations_idempotentes():
    conn = fresh()
    v1 = migrate(conn)
    v2 = migrate(conn)
    assert v1 == v2 >= 1


def test_anti_doublons_gsc():
    conn = fresh()
    rows = [{"keys": ["q", "https://p"], "clicks": 1, "impressions": 10, "ctr": 10.0, "position": 5.0}]
    n1 = insert_gsc_rows(conn, "proj", "2026-01-01T00:00:00Z", "2026-01-01", "2026-01-28", "query,page", rows, "real")
    n2 = insert_gsc_rows(conn, "proj", "2026-01-01T01:00:00Z", "2026-01-01", "2026-01-28", "query,page", rows, "real")
    assert n1 == 1 and n2 == 0
    total = conn.execute("SELECT COUNT(*) c FROM gsc_stats").fetchone()["c"]
    assert total == 1


def test_isolation_natures_fixture_vs_real():
    """Les memes lignes en fixture et en reel sont des entites DISTINCTES — jamais confondues."""
    conn = fresh()
    rows = [{"keys": ["q", "https://p"], "clicks": 1, "impressions": 10, "ctr": 10.0, "position": 5.0}]
    insert_gsc_rows(conn, "proj", "t", "2026-01-01", "2026-01-28", "query,page", rows, "fixture")
    insert_gsc_rows(conn, "proj", "t", "2026-01-01", "2026-01-28", "query,page", rows, "real")
    natures = {r["data_nature"] for r in conn.execute("SELECT data_nature FROM gsc_stats").fetchall()}
    assert natures == {"fixture", "real"}


def test_isolation_multi_projets():
    conn = fresh()
    rows = [{"keys": ["q", "https://p"], "clicks": 1, "impressions": 10, "ctr": 10.0, "position": 5.0}]
    insert_gsc_rows(conn, "projet_a", "t", "2026-01-01", "2026-01-28", "query,page", rows, "real")
    insert_gsc_rows(conn, "projet_b", "t", "2026-01-01", "2026-01-28", "query,page", rows, "real")
    n_a = conn.execute("SELECT COUNT(*) c FROM gsc_stats WHERE project_id='projet_a'").fetchone()["c"]
    assert n_a == 1
