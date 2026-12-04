"""Contrat du resolveur ProjectContext unique : coherence DB/config exigee,
capacites honnetes, aucun fallback, IDs non traversables."""
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from engine.project_context import (
    resolve_project, UnknownProjectError, ProjectConfigError, validate_project_id,
)


@pytest.fixture()
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE projects (
        project_id TEXT PRIMARY KEY, name TEXT, site_url TEXT, gsc_property TEXT,
        market TEXT, language TEXT, config_json TEXT, created_at TEXT, active INTEGER DEFAULT 1)""")
    c.execute("INSERT INTO projects VALUES ('vintalyze','Vintalyze','https://www.vintalyze.fr','sc-domain:vintalyze.fr','fr-FR','fr','{}','t',1)")
    c.execute("INSERT INTO projects VALUES ('pianity','Pianity','https://www.pianity.fr','https://www.pianity.fr/','fr-FR','fr','{}','t',1)")
    c.commit()
    return c


def test_resolution_complete_vintalyze(conn):
    ctx = resolve_project(conn, "vintalyze")
    assert ctx.project_id == "vintalyze"
    assert ctx.source["repo"] == "netraax/vintalyze"
    assert ctx.source["branch"] == "master"
    assert "www.vintalyze.fr" in ctx.hosts and "vintalyze.fr" in ctx.hosts
    assert ctx.has("gsc") and ctx.has("git")
    assert ctx.has("ads")  # compte 5949376709 explicitement associe dans clients/vintalyze/config.json
    ctx.require("gsc")  # ne leve rien
    ctx.require("ads")  # ne leve rien non plus : la capacite est desormais configuree


def test_resolution_pianity_branche_main(conn):
    ctx = resolve_project(conn, "pianity")
    assert ctx.source["branch"] == "main"
    assert ctx.source["repo"] == "netraax/pianity-v2-"
    assert ctx.objectives  # objectifs metier charges


@pytest.mark.parametrize("bad", ["../vintalyze", "vintalyze/..", "", "A" * 100,
                                 "vintalyze.json", "..", "vintalyze\x00", "Vintalyze"])
def test_identifiants_invalides_refuses_avant_tout_acces(bad):
    with pytest.raises(UnknownProjectError):
        validate_project_id(bad)


def test_projet_inconnu_refus_explicite(conn):
    with pytest.raises(UnknownProjectError):
        resolve_project(conn, "projet-inexistant")


def test_incoherence_site_url_refusee(conn):
    conn.execute("UPDATE projects SET site_url='https://autre-domaine.fr' WHERE project_id='vintalyze'")
    conn.commit()
    with pytest.raises(ProjectConfigError, match="diverge"):
        resolve_project(conn, "vintalyze")


def test_projet_absent_de_la_base_refuse(conn):
    conn.execute("DELETE FROM projects WHERE project_id='pianity'")
    conn.commit()
    with pytest.raises(ProjectConfigError, match="absent de la base"):
        resolve_project(conn, "pianity")


def test_capacites_avec_raisons_honnetes(conn):
    ctx = resolve_project(conn, "pianity")
    assert ctx.capabilities["ads"]["reason"]
    assert ctx.capabilities["planner"]["reason"]
    assert ctx.capabilities["git"]["available"] is True
    assert ctx.capabilities["git"]["reason"] is None
