"""Tests unitaires du moteur — phase 6. Execution: .venv/Scripts/python.exe -m pytest tests/unit -v"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from engine.contracts import StepEnvelope, StepStatus, DataNature, envelope, new_mission_id
from engine.opportunities import rank_opportunities, ctr_reference, score_row


def test_envelope_invariant_erreur_jamais_completed():
    """Invariant critique: une etape avec erreurs ne peut pas etre completed."""
    import pytest
    with pytest.raises(ValueError):
        StepEnvelope(project_id="x", mission_id="m", step="s",
                     status="completed", data_nature="real", errors=["boom"])


def test_envelope_completed_sans_erreur_ok():
    env = envelope("p", "m", "s", status="completed", data_nature="real")
    assert env.status == "completed"


def test_mark_error_propage_statut():
    env = envelope("p", "m", "s", status="running", data_nature="real")
    env.mark_error("echec test")
    assert env.status == "error"
    assert env.data_nature == "error"
    assert "echec test" in env.errors


def test_data_nature_invalide_rejetee():
    import pytest
    with pytest.raises(ValueError):
        envelope("p", "m", "s", data_nature="invente")


def test_mission_id_unique_et_triable():
    a, b = new_mission_id("vintalyze"), new_mission_id("vintalyze")
    assert a != b and a.startswith("vintalyze-")


def test_ctr_reference_decroissante():
    assert ctr_reference(1) > ctr_reference(5) > ctr_reference(10) > ctr_reference(25)


def test_score_row_hors_zone_opportunite():
    assert score_row({"keys": ["q", "p"], "position": 1.0, "impressions": 100}) is None
    assert score_row({"keys": ["q", "p"], "position": 8.0, "impressions": 5}) is None


def test_rank_opportunities_marque_fixture():
    rows = [{"keys": ["req", "https://x"], "position": 8.0, "impressions": 100, "clicks": 0, "ctr": 0.0}]
    out = rank_opportunities(rows, "fixture")
    assert len(out) == 1
    assert out[0]["data_nature"] == "fixture"
    assert out[0]["confidence"] == "faible"  # fixture = confiance faible explicite
    assert 0 < out[0]["score"] <= 100


def test_rank_opportunities_tri_score():
    rows = [
        {"keys": ["faible", "https://x"], "position": 20.0, "impressions": 25, "clicks": 0, "ctr": 0.0},
        {"keys": ["forte", "https://x"], "position": 6.0, "impressions": 200, "clicks": 0, "ctr": 0.0},
    ]
    out = rank_opportunities(rows, "real")
    assert out[0]["query"] == "forte"
