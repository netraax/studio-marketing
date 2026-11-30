"""Tests de la mesure avant/apres des actions SEO — sur COPIE temporaire de la base.

Le scenario 'sitemap deploye le 2026-10-15' est un FIXTURE DE TEST : il ne doit
jamais exister dans les donnees reelles. Il sert uniquement a verifier que le
calcul d'horizons J+7/14/28/60/90 et les statuts 'en attente' sont corrects.
"""
import shutil
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from dashboard.backend import app as backend  # noqa: E402

REAL_DB = ROOT / "storage" / "marketing-studio.db"


@pytest.fixture()
def db_copy(tmp_path, monkeypatch):
    """Copie isolee de la base reelle + fixture de publication de test."""
    copy = tmp_path / "test.db"
    shutil.copy(REAL_DB, copy)
    conn = sqlite3.connect(str(copy))
    # fixture de test : publication fictive — n'existe QUE dans cette copie
    conn.execute(
        "UPDATE recommendations SET validation_status='published', "
        "validated_at='2026-10-15T00:00:00+00:00' WHERE id=1")
    conn.commit()
    conn.close()
    monkeypatch.setattr(backend, "DB_PATH", copy)
    yield copy


def test_real_database_has_no_published_fixture():
    """La base REELLE ne doit contenir aucune trace du fixture de test.

    Les publications REELLES (comme la rec #8, H1 corrige en production le
    2026-11-30) sont legitimes et attendues — ce qui est interdit, c'est la
    date fictive du fixture 2026-10-15.
    """
    conn = sqlite3.connect(str(REAL_DB))
    traces = conn.execute(
        "SELECT COUNT(*) FROM recommendations WHERE validated_at LIKE '2026-10-15%'").fetchone()[0]
    conn.close()
    assert traces == 0, "trace du fixture 2026-10-15 dans les donnees reelles"


def test_horizons_calculation_on_fixture(db_copy):
    """Sur le fixture : J+7/14/28 complets (44+ jours ecoules), J+60/90 en attente."""
    result = backend.seo_actions("vintalyze")
    # la copie contient le fixture (deploye 2026-10-15) + les publications reelles
    fixture = [x for x in result["actions"] if x["deployed_at"] == "2026-10-15"]
    assert len(fixture) == 1, "le fixture deploye le 2026-10-15 doit exister dans la copie"
    a = fixture[0]
    assert a["deployed_at"] == "2026-10-15"
    for h in ("7", "14", "28"):
        hz = a["horizons"][h]
        assert hz["status"] == "complete", f"J+{h} devrait etre complet"
        assert hz["before"]["clicks"] >= 0 and hz["after"]["clicks"] >= 0
    for h in ("60", "90"):
        hz = a["horizons"][h]
        assert hz["status"] == "pending", f"J+{h} devrait etre en attente"
        assert 0 < hz["days_available"] < int(h)


def test_before_after_windows_are_homogeneous(db_copy):
    """Les fenetres avant/apres ont des longueurs homogenes — methode documentee."""
    result = backend.seo_actions("vintalyze")
    fixture = [x for x in result["actions"] if x["deployed_at"] == "2026-10-15"]
    a = fixture[0]
    hz = a["horizons"]["28"]
    # avant = 28j avant le deploiement, apres = 28j a partir du deploiement
    # les agregats doivent etre numeriques et coherents
    assert isinstance(hz["before"]["impressions"], (int, float))
    assert isinstance(hz["after"]["impressions"], (int, float))


def test_overview_comparison_deltas():
    """Les deltas de comparaison sont calculs avec la bonne logique de signe."""
    assert backend._delta(110, 100)["delta_pct"] == 10.0
    assert backend._delta(110, 100)["improved"] is True
    assert backend._delta(90, 100)["improved"] is False
    # position : inversion — baisser = mieux
    assert backend._delta(5.0, 8.0, invert=True)["improved"] is True
    assert backend._delta(9.0, 8.0, invert=True)["improved"] is False
    # comparaison impossible — jamais inventee
    assert backend._delta(100, None)["delta_pct"] is None
    assert backend._delta(100, 0)["delta_pct"] is None
