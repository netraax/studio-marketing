"""Tests de regression du workflow editorial article.

Ils couvrent les trous constates sur la premiere mission article : liaison
run/article, detection du fichier redige, guidage du plan, puis transmission du
contenu valide a l'implementation. Aucun acces reseau ni projet client reel.
"""
import json
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from engine import workplan as wp
from dashboard.backend import app as api
from dashboard.backend import implementations as impl_mod
from dashboard.backend import article_architecture as arch_mod


def make_article_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    conn.executescript("""
    CREATE TABLE recommendations(
        id INTEGER PRIMARY KEY, project_id TEXT, action_type TEXT, lifecycle TEXT,
        lifecycle_updated_at TEXT, validation_status TEXT, validated_at TEXT,
        title TEXT, detail TEXT, article_run_id TEXT
    );
    INSERT INTO recommendations(id,project_id,action_type,lifecycle,validation_status,title,detail,article_run_id) VALUES
        (7,'vintalyze','new_article','en_attente','pending','Guide Vinted','brief',NULL);
    CREATE TABLE devin_runs(
        run_id TEXT PRIMARY KEY, project_id TEXT, mission_type TEXT, status TEXT,
        started_at TEXT, ended_at TEXT, events_json TEXT, error TEXT
    );
    INSERT INTO devin_runs(run_id,project_id,mission_type,status,started_at,ended_at,events_json) VALUES
        ('run-redaction','vintalyze','custom','running','2026-12-03T13:00:00',NULL,'[]'),
        ('run-autre-projet','autre','custom','running','2026-12-03T13:00:00',NULL,'[]');
    CREATE TABLE workplan_missions(
        id INTEGER PRIMARY KEY, project_id TEXT, mission_key TEXT, links_json TEXT, updated_at TEXT
    );
    INSERT INTO workplan_missions VALUES (4,'vintalyze','article:7','{}','2026-12-03T00:00:00');
    CREATE TABLE workplan_manual_steps(
        mission_id INTEGER, step_id TEXT, validated_at TEXT,
        PRIMARY KEY(mission_id, step_id)
    );
    CREATE TABLE recommendation_events(
        recommendation_id INTEGER, occurred_at TEXT, event_type TEXT,
        status_from TEXT, status_to TEXT, evidence TEXT, actor TEXT
    );
    CREATE TABLE article_versions(
        id INTEGER PRIMARY KEY, recommendation_id INTEGER, version_no INTEGER, content TEXT,
        author TEXT, note TEXT, created_at TEXT
    );
    INSERT INTO article_versions(recommendation_id,version_no,content,author,note,created_at) VALUES
        (7,1,'# Contenu importe','devin','import','2026-12-03T17:00:00');
    """)
    conn.commit()
    conn.close()


@pytest.fixture()
def article_api_db(tmp_path, monkeypatch):
    path = tmp_path / "article.sqlite"
    make_article_db(path)

    def connect():
        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row
        return conn

    monkeypatch.setattr(api, "db", connect)
    return connect


def test_redaction_run_link_updates_article_and_workplan(article_api_db):
    result = api.link_article_redaction_run(7, api.ArticleRunInput(run_id="run-redaction"))
    assert result["ok"] is True

    conn = article_api_db()
    rec = conn.execute("SELECT article_run_id FROM recommendations WHERE id=7").fetchone()
    mission = conn.execute("SELECT links_json FROM workplan_missions WHERE id=4").fetchone()
    conn.close()
    assert rec["article_run_id"] == "run-redaction"
    assert json.loads(mission["links_json"])["run_id"] == "run-redaction"


def test_article_detail_exposes_editorial_architecture_state(article_api_db):
    result = api.article_detail(7)
    article = result["article"]
    assert "editorial_architecture" in article
    assert article["editorial_architecture"]["status"] == "absente"
    assert article["versions"][0]["version_no"] == 1


def test_redaction_run_link_rejects_foreign_project(article_api_db):
    with pytest.raises(HTTPException) as exc:
        api.link_article_redaction_run(7, api.ArticleRunInput(run_id="run-autre-projet"))
    assert exc.value.status_code == 409

    conn = article_api_db()
    rec = conn.execute("SELECT article_run_id FROM recommendations WHERE id=7").fetchone()
    conn.close()
    assert rec["article_run_id"] is None


def test_prepare_architecture_launches_readonly_run_and_links_workplan(article_api_db, monkeypatch):
    calls = []

    class FakeManager:
        def start(self, project_id, mission_type, mode, model, thought, prompt):
            calls.append((project_id, mission_type, mode, prompt))
            return SimpleNamespace(run_id="run-architecture", status="starting")

    monkeypatch.setattr(api, "manager", FakeManager())
    monkeypatch.setattr(
        arch_mod.proj_settings, "load_config",
        lambda project_id: {"source": {"local_path": "C:/site", "frontend_dir": "front", "framework": "nuxt"}},
    )
    monkeypatch.setattr(
        arch_mod, "export_source_snapshot",
        lambda project_id: {"path": "C:/studio/storage/architecture-inspection/vintalyze",
                            "branch": "master", "commit": "a" * 40, "frontend_dir": "front", "file_count": 10},
    )
    result = api.prepare_editorial_architecture(
        "vintalyze", api.ArchitecturePrepareInput(recommendation_id=7))
    assert result["ok"] is True
    assert result["run_id"] == "run-architecture"
    assert calls and calls[0][1] == "custom" and calls[0][2] == "plan"
    assert "STRICTEMENT READ-ONLY" in calls[0][3]
    assert "COPIE EN LECTURE SEULE DU CODE COMMITÉ" in calls[0][3]
    assert "architecture-inspection" in calls[0][3]

    conn = article_api_db()
    arch = conn.execute(
        "SELECT status,run_id,source_recommendation_id FROM editorial_architectures WHERE project_id='vintalyze'").fetchone()
    mission = conn.execute("SELECT links_json FROM workplan_missions WHERE id=4").fetchone()
    conn.close()
    assert dict(arch) == {
        "status": "preparation_en_cours",
        "run_id": "run-architecture",
        "source_recommendation_id": 7,
    }
    assert json.loads(mission["links_json"])["architecture_run_id"] == "run-architecture"


def test_editorial_validation_marks_human_review_step(article_api_db):
    result = api.validate_article_content(7)
    assert result["ok"] is True

    conn = article_api_db()
    rec = conn.execute("SELECT lifecycle, validation_status FROM recommendations WHERE id=7").fetchone()
    step = conn.execute(
        "SELECT step_id FROM workplan_manual_steps WHERE mission_id=4 AND step_id='relecture'").fetchone()
    conn.close()
    assert rec["lifecycle"] == "approuvee"
    assert rec["validation_status"] == "approved"
    assert step is not None


def test_article_run_fallback_uses_real_file_trace(article_api_db):
    conn = article_api_db()
    conn.execute(
        "UPDATE devin_runs SET events_json=? WHERE run_id='run-redaction'",
        (json.dumps([{"text": "ecriture de content/vintalyze/article-7.md"}]),),
    )
    conn.commit()
    info = api._article_run_info(conn, "vintalyze", 7)
    conn.close()
    assert info["run_id"] == "run-redaction"
    assert info["status"] == "running"


def test_run_for_article_detects_existing_markdown_file(tmp_path, monkeypatch):
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE article_versions(recommendation_id INTEGER)")
    monkeypatch.setattr(wp, "Path", lambda _ignored: tmp_path / "engine" / "workplan.py")

    step_spec = {"type": "run_for_article", "rec_id": 7}
    assert wp.eval_step(conn, "vintalyze", {}, step_spec)[0] is False

    article = tmp_path / "content" / "vintalyze" / "article-7.md"
    article.parent.mkdir(parents=True)
    article.write_text("# Article\n" + "contenu editorial suffisamment long " * 8, encoding="utf-8")

    ok, evidence = wp.eval_step(conn, "vintalyze", {}, step_spec)
    conn.close()
    assert ok is True
    assert "article-7.md" in evidence


def versions_conn(with_content=True):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE article_versions(
        recommendation_id INTEGER, version_no INTEGER, content TEXT, author TEXT, created_at TEXT
    )""")
    if with_content:
        conn.execute(
            "INSERT INTO article_versions VALUES (7,1,'ancien brouillon','devin','2026-12-03T13:00:00')")
        conn.execute(
            "INSERT INTO article_versions VALUES (7,2,'# Guide valide\n\nContenu relu par utilisateur','utilisateur','2026-12-03T15:00:00')")
    conn.commit()
    return conn


def test_attach_latest_article_version_and_prompt_contains_validated_content(monkeypatch):
    conn = versions_conn()
    recs, missing = impl_mod.attach_latest_article_versions(conn, [
        {"id": 7, "action_type": "new_article", "title": "Guide Vinted", "detail": "brief"}
    ])
    conn.close()
    assert missing == []
    assert recs[0]["article_version_no"] == 2
    assert recs[0]["article_author"] == "utilisateur"

    monkeypatch.setattr(
        impl_mod.proj_settings, "load_config",
        lambda project_id: {"site_url": "https://example.test", "business": {"objectives": ["trafic qualifie"]}},
    )
    prompt = impl_mod.build_implementation_prompt(
        "vintalyze", recs, "C:/worktree", "seo/impl-1-test", "master", "a" * 40)
    assert "# Guide valide" in prompt
    assert "Contenu relu par utilisateur" in prompt
    assert "ancien brouillon" not in prompt
    assert "CONTENU EDITORIAL VALIDE" in prompt
    assert "architecture editoriale" in prompt
    assert "sitemap" in prompt
    assert "maillage interne" in prompt

    architecture = {
        "status": "approuvee",
        "route_base": "/blog",
        "user_notes": "garde exactement le style de la homepage",
        "proposal": {
            "blog_existant": False,
            "route_index": "/guides",
            "route_article": "/guides/<slug>",
            "slug_propose": "vendre-plus-sur-vinted",
            "layout_a_reutiliser": "layout principal",
            "styles_a_reutiliser": "tokens CSS existants",
        },
    }
    prompt = impl_mod.build_implementation_prompt(
        "vintalyze", recs, "C:/worktree", "seo/impl-1-test", "master", "a" * 40,
        architecture=architecture,
        article_options={"article_slug": "guide-vinted", "article_instructions": "lien vers /features"})
    assert "ARCHITECTURE EDITORIALE VALIDEE" in prompt
    assert "route editoriale validee : /blog" in prompt
    assert '"route_index": "/blog"' in prompt
    assert '"route_article": "/blog/<slug>"' in prompt
    assert "garde exactement le style de la homepage" in prompt
    assert "layout principal" in prompt
    assert "slug impose pour cet article : guide-vinted" in prompt
    assert "lien vers /features" in prompt


def test_attach_latest_article_version_reports_missing_content():
    conn = versions_conn(with_content=False)
    recs, missing = impl_mod.attach_latest_article_versions(conn, [
        {"id": 7, "action_type": "new_article", "title": "Guide Vinted", "detail": "brief"}
    ])
    conn.close()
    assert missing == [7]
    assert "article_content" not in recs[0]


def test_start_implementation_refuses_article_without_editorial_content(monkeypatch):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
    CREATE TABLE recommendations(
        id INTEGER, project_id TEXT, title TEXT, detail TEXT, action_type TEXT, priority TEXT, lifecycle TEXT
    );
    INSERT INTO recommendations VALUES (7,'vintalyze','Guide Vinted','brief','new_article','haute','approuvee');
    CREATE TABLE implementations(id INTEGER);
    CREATE TABLE article_versions(
        recommendation_id INTEGER, version_no INTEGER, content TEXT, author TEXT, created_at TEXT
    );
    """)
    monkeypatch.setattr(
        "engine.project_context.resolve_project",
        lambda conn_arg, project_id: SimpleNamespace(
            raw_config={}, require=lambda capability: None),
    )
    monkeypatch.setattr(impl_mod, "config_target", lambda project_id: ("owner/repo", "master", "C:/repo"))
    monkeypatch.setattr(impl_mod.proj_settings, "verify_source_access", lambda project_id: {"ok": True})

    result = impl_mod.start_implementation(conn, object(), "vintalyze", [7])
    conn.close()
    assert result["ok"] is False
    assert "contenu editorial introuvable" in result["error"]


def test_export_source_snapshot_uses_committed_code_only(tmp_path, monkeypatch):
    import subprocess
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "front" / "pages").mkdir(parents=True)
    (repo / "front" / "pages" / "index.vue").write_text("<template>home</template>", encoding="utf-8")

    def git(*args):
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)

    git("init", "-b", "master")
    git("-c", "user.email=test@test", "-c", "user.name=test", "add", ".")
    git("-c", "user.email=test@test", "-c", "user.name=test", "commit", "-m", "init")
    # travail local non commité — ne doit JAMAIS apparaître dans l'export d'inspection
    (repo / "front" / "pages" / "dirty.vue").write_text("dirty", encoding="utf-8")

    snap_root = tmp_path / "snapshots"
    monkeypatch.setattr(arch_mod, "SNAPSHOT_ROOT", snap_root)
    monkeypatch.setattr(
        arch_mod.proj_settings, "load_config",
        lambda project_id: {"source": {"local_path": str(repo), "main_branch": "master", "frontend_dir": "front"}},
    )
    snap = arch_mod.export_source_snapshot("vintalyze")
    assert (Path(snap["path"]) / "front" / "pages" / "index.vue").exists()
    assert not (Path(snap["path"]) / "front" / "pages" / "dirty.vue").exists()
    assert snap["branch"] == "master"
    assert snap["file_count"] == 1
    # reexport idempotent : pas d'erreur si le dossier existe déjà
    snap2 = arch_mod.export_source_snapshot("vintalyze")
    assert snap2["file_count"] == 1


def test_export_source_snapshot_refuses_missing_path(tmp_path, monkeypatch):
    monkeypatch.setattr(
        arch_mod.proj_settings, "load_config",
        lambda project_id: {"source": {"local_path": str(tmp_path / "inexistant")}},
    )
    with pytest.raises(ValueError):
        arch_mod.export_source_snapshot("vintalyze")


def architecture_conn():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE devin_runs(
        run_id TEXT PRIMARY KEY, project_id TEXT, status TEXT, events_json TEXT, error TEXT
    )""")
    arch_mod.ensure_table(conn)
    return conn


def test_architecture_sync_extracts_proposal_and_human_validation():
    conn = architecture_conn()
    arch_mod.upsert_preparation(conn, "vintalyze", "run-arch", 7)
    payload = {
        "blog_existant": False,
        "niveau_confiance": "moyen",
        "preuves": ["front/pages/index.vue"],
        "route_index": "/guides",
        "route_article": "/guides/<slug>",
        "slug_propose": "vendre-plus-sur-vinted",
        "layout_a_reutiliser": "layout principal",
        "styles_a_reutiliser": "tokens existants",
        "navigation": "lien discret",
        "sitemap": "ajouter les routes",
        "dependances": "aucune",
        "risques": [],
        "resume": "créer un minimum éditorial",
    }
    tagged = f"<{arch_mod.TAG}>\n{json.dumps(payload, ensure_ascii=False)}\n</{arch_mod.TAG}>"
    conn.execute(
        "INSERT INTO devin_runs VALUES ('run-arch','vintalyze','completed',?,NULL)",
        (json.dumps([
            {"kind": "message", "text": "Voici le résultat. "},
            {"kind": "message", "text": tagged},
        ]),),
    )
    conn.commit()

    state = arch_mod.sync_from_run(conn, "vintalyze")
    assert state["status"] == "a_valider"
    assert state["route_base"] == "/guides"
    assert state["proposal"]["blog_existant"] is False
    assert state["proposal"]["layout_a_reutiliser"] == "layout principal"

    result = arch_mod.validate(conn, "vintalyze", "/blog", "garder le style homepage")
    assert result["ok"] is True
    approved = result["architecture"]
    assert approved["status"] == "approuvee"
    assert approved["route_base"] == "/blog"
    assert approved["user_notes"] == "garder le style homepage"
    conn.close()


def test_architecture_validation_requires_completed_proposal():
    conn = architecture_conn()
    result = arch_mod.validate(conn, "vintalyze", "/blog", None)
    conn.close()
    assert result["ok"] is False
    assert "lancez d'abord l'inspection" in result["error"]


def test_editorial_architecture_step_requires_approved_state():
    conn = sqlite3.connect(":memory:")
    conn.execute("""CREATE TABLE editorial_architectures(
        project_id TEXT PRIMARY KEY, status TEXT, run_id TEXT, proposal_text TEXT,
        proposal_json TEXT, parse_error TEXT, route_base TEXT, user_notes TEXT,
        source_recommendation_id INTEGER, approved_at TEXT, created_at TEXT, updated_at TEXT
    )""")
    conn.execute("INSERT INTO editorial_architectures VALUES ('vintalyze','a_valider',NULL,NULL,NULL,NULL,'/blog',NULL,NULL,NULL,'','')")
    spec = {"type": "editorial_architecture"}
    assert wp.eval_step(conn, "vintalyze", {}, spec)[0] is False
    conn.execute("UPDATE editorial_architectures SET status='approuvee' WHERE project_id='vintalyze'")
    ok, evidence = wp.eval_step(conn, "vintalyze", {}, spec)
    conn.close()
    assert ok is True
    assert "/blog" in evidence


def test_architecture_step_is_rechecked_if_user_relaunches_inspection():
    conn = sqlite3.connect(":memory:")
    conn.execute("""CREATE TABLE workplan_missions(
        id INTEGER PRIMARY KEY, project_id TEXT, mission_key TEXT, links_json TEXT,
        evidence_json TEXT, completed_steps INTEGER, status TEXT, verify_spec_json TEXT,
        updated_at TEXT, status_updated_at TEXT
    )""")
    conn.execute("""CREATE TABLE editorial_architectures(
        project_id TEXT PRIMARY KEY, status TEXT, route_base TEXT
    )""")
    spec = {"steps": [{"id": "architecture", "label": "Architecture", "type": "editorial_architecture", "manual": False}]}
    evidence = {"architecture": {"at": "2026-12-03", "proof": "ancienne validation", "mode": "auto"}}
    conn.execute(
        "INSERT INTO workplan_missions VALUES (1,'vintalyze','article:7','{}',?,1,'en_cours',?,'','')",
        (json.dumps(evidence), json.dumps(spec)))
    conn.execute("INSERT INTO editorial_architectures VALUES ('vintalyze','preparation_en_cours','/blog')")
    conn.commit()

    wp.reconcile(conn, "vintalyze")
    row = conn.execute("SELECT evidence_json,completed_steps,status FROM workplan_missions WHERE id=1").fetchone()
    conn.close()
    assert json.loads(row[0]) == {}
    assert row[1] == 0
    assert row[2] == "a_faire"


def test_article_template_has_architecture_before_integration():
    candidate = wp.tmpl_article({"id": 7, "title": "Guide Vinted"}, 0)
    ids = [s["id"] for s in candidate["verify"]["steps"]]
    assert ids == ["redaction", "import", "relecture", "validation", "architecture", "integration"]
    assert any("architecture éditoriale" in line for line in candidate["instructions"])


def test_upsert_missions_refreshes_existing_article_spec_with_architecture_step():
    conn = sqlite3.connect(":memory:")
    conn.execute("""CREATE TABLE workplan_missions(
        id INTEGER PRIMARY KEY, project_id TEXT, mission_key TEXT, plan_date TEXT, theme TEXT,
        title TEXT, mission_type TEXT, priority TEXT, status TEXT, estimated_minutes INTEGER,
        reason TEXT, instructions_json TEXT, verify_spec_json TEXT, links_json TEXT,
        evidence_json TEXT, completion_mode TEXT, total_steps INTEGER, created_at TEXT, updated_at TEXT,
        completed_steps INTEGER DEFAULT 0
    )""")
    old_spec = {"steps": [{"id": x} for x in ["redaction", "import", "relecture", "validation", "integration"]]}
    conn.execute("""INSERT INTO workplan_missions VALUES
        (1,'vintalyze','article:7','2026-12-03','contenu','Guide','article','moyenne','a_faire',50,
         'raison','[]',?, '{}', ?, 'mixte',5,'','',2)""",
        (json.dumps(old_spec), json.dumps({"validation": "ok"})))
    conn.commit()

    wp.upsert_missions(conn, "vintalyze", [wp.tmpl_article({"id": 7, "title": "Guide Vinted"}, 0)])
    row = conn.execute(
        "SELECT verify_spec_json,total_steps,completed_steps FROM workplan_missions WHERE id=1").fetchone()
    conn.close()
    spec = json.loads(row[0])
    assert row[1] == 6
    assert row[2] == 2
    assert [s["id"] for s in spec["steps"]] == [
        "redaction", "import", "relecture", "validation", "architecture", "integration"]


def test_start_implementation_refuses_article_without_validated_architecture(monkeypatch):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
    CREATE TABLE recommendations(
        id INTEGER, project_id TEXT, title TEXT, detail TEXT, action_type TEXT, priority TEXT, lifecycle TEXT
    );
    INSERT INTO recommendations VALUES (7,'vintalyze','Guide Vinted','brief','new_article','haute','approuvee');
    CREATE TABLE implementations(id INTEGER);
    CREATE TABLE article_versions(
        recommendation_id INTEGER, version_no INTEGER, content TEXT, author TEXT, created_at TEXT
    );
    INSERT INTO article_versions VALUES (7,1,'# Guide valide\n\nContenu relu','utilisateur','2026-12-03T15:00:00');
    """)
    monkeypatch.setattr(
        "engine.project_context.resolve_project",
        lambda conn_arg, project_id: SimpleNamespace(
            raw_config={}, require=lambda capability: None),
    )
    monkeypatch.setattr(impl_mod, "config_target", lambda project_id: ("owner/repo", "master", "C:/repo"))
    monkeypatch.setattr(impl_mod.proj_settings, "verify_source_access", lambda project_id: {"ok": True})

    result = impl_mod.start_implementation(conn, object(), "vintalyze", [7])
    conn.close()
    assert result["ok"] is False
    assert "architecture éditoriale non validée" in result["error"]
