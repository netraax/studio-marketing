"""Retro-attestation des implementations anciennes sans instantane Git.

La revalidation ne devine rien : elle verifie le worktree reel et retient le
merge-base factuel. Refus nets sur implementation terminale, deja attestee,
remote incoherent ou worktree absent."""
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from engine.db import migrate, ensure_columns
from dashboard.backend.implementations import revalidate_target


def sh(args, cwd):
    return subprocess.run(["git"] + args, cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


def commit_file(repo: Path, name: str, content: str, message: str):
    (repo / name).write_text(content, encoding="utf-8")
    sh(["add", name], repo)
    sh(["commit", "-m", message], repo)
    return sh(["rev-parse", "HEAD"], repo)


def init_repo(path: Path) -> Path:
    path.mkdir(parents=True)
    sh(["init", "-b", "master"], path)
    sh(["config", "user.email", "test@example.com"], path)
    sh(["config", "user.name", "Test"], path)
    return path


@pytest.fixture()
def workspace(tmp_path, monkeypatch):
    """Depot distant + copie locale + worktree seo cree a l'ancienne (sans instantane)."""
    # le depot distant est local mais nomme owner/repo.git : le normaliseur de test
    # reduit chemins locaux et URLs au meme couple owner/repo (la vraie normalisation
    # GitHub est testee dans test_multisite_git_target.py)
    def fake_normalize(value):
        value = (value or "").strip().rstrip("/")
        if value.endswith(".git"):
            value = value[:-4]
        parts = value.replace("\\", "/").split("/")
        return "/".join(parts[-2:]).lower()
    monkeypatch.setattr("engine.project_target.normalize_repo", fake_normalize)

    remote = tmp_path / "owner" / "repo.git"
    sh(["init", "--bare", "-b", "master", str(remote)], tmp_path)
    seed = init_repo(tmp_path / "seed")
    fork = commit_file(seed, "file.txt", "base\n", "base commune")
    sh(["remote", "add", "origin", str(remote)], seed)
    sh(["push", "-u", "origin", "master"], seed)

    workrepo = tmp_path / "workrepo"
    sh(["clone", str(remote), str(workrepo)], tmp_path)
    sh(["config", "user.email", "test@example.com"], workrepo)
    sh(["config", "user.name", "Test"], workrepo)

    wt = workrepo / ".seo-worktrees" / "impl-7"
    wt.parent.mkdir(parents=True)
    sh(["worktree", "add", str(wt), "-b", "seo/impl-7-test", "origin/master"], workrepo)
    commit_file(wt, "seo.txt", "correction seo\n", "travail seo")

    # master avance apres la creation du worktree — le merge-base reste le fork initial
    commit_file(seed, "file.txt", "base\nmaster avance\n", "avancee master")
    sh(["push", "origin", "master"], seed)

    monkeypatch.setattr("engine.project_target.config_target",
                        lambda project_id: ("owner/repo", "master", str(workrepo)))

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    migrate(conn)
    ensure_columns(conn)
    return conn, wt, fork, workrepo


def insert_impl(conn, impl_id=7, status="modifications_pretes", wt=None, target_repo=None):
    conn.execute(
        """INSERT INTO implementations (id, project_id, branch, worktree_path, base_branch,
           created_at, status, target_repo) VALUES (?,?,?,?,?,?,?,?)""",
        (impl_id, "vintalyze", "seo/impl-7-test", str(wt) if wt else None,
         "master", "t", status, target_repo))
    conn.commit()


def test_revalidation_atteste_le_merge_base_factuel(workspace):
    conn, wt, fork, _ = workspace
    insert_impl(conn, wt=wt)
    res = revalidate_target(conn, 7)
    assert res["ok"], res.get("error")
    assert res["base_commit"] == fork
    assert res["target_repo"] == "owner/repo"
    row = conn.execute("SELECT target_repo, base_commit, target_local_path FROM implementations WHERE id=7").fetchone()
    assert row["base_commit"] == fork
    assert row["target_repo"] == "owner/repo"
    assert row["target_local_path"]


def test_revalidation_refuse_une_implementation_terminale(workspace):
    conn, wt, _, _ = workspace
    insert_impl(conn, status="production_confirmee", wt=wt)
    res = revalidate_target(conn, 7)
    assert not res["ok"]
    assert "terminale" in res["error"]


def test_revalidation_refuse_une_cible_deja_attestee(workspace):
    conn, wt, _, _ = workspace
    insert_impl(conn, wt=wt, target_repo="owner/repo")
    res = revalidate_target(conn, 7)
    assert not res["ok"]
    assert "deja attestee" in res["error"]


def test_revalidation_refuse_un_remote_incoherent(workspace, monkeypatch):
    conn, wt, _, _ = workspace
    insert_impl(conn, wt=wt)
    monkeypatch.setattr("engine.project_target.config_target",
                        lambda project_id: ("owner/autre-depot", "master", str(wt.parent.parent)))
    res = revalidate_target(conn, 7)
    assert not res["ok"]
    assert "incoherent" in res["error"]
    row = conn.execute("SELECT target_repo FROM implementations WHERE id=7").fetchone()
    assert row["target_repo"] is None  # rien n'a ete ecrit


def test_revalidation_refuse_un_worktree_absent(workspace):
    conn, wt, _, _ = workspace
    insert_impl(conn, wt=wt.parent / "impl-inexistant")
    # le chemin ne correspond pas au pattern impl-<id> attendu — refus net
    res = revalidate_target(conn, 7)
    assert not res["ok"]


def test_publication_sans_repli_master_sur_branche_absente(monkeypatch):
    """Si la branche n'est pas attestee, la verification evolution ne doit JAMAIS
    etre appelee avec master en repli — le piege multisite d'origine."""
    import dashboard.backend.implementations as impl_mod
    monkeypatch.setattr(impl_mod, "verify_worktree", lambda impl, git: ("owner/repo", "master"))
    monkeypatch.setattr(impl_mod, "git", lambda wt, args, **kw: {"ok": True, "stdout": "a" * 40 if "rev-parse" in args else "", "stderr": ""})
    calls = []
    monkeypatch.setattr(impl_mod, "publication_precheck", lambda *a, **kw: calls.append(a) or {"ok": True})
    res = impl_mod.check_before_publication(
        {"project_id": "p", "worktree_path": ".", "base_branch": None, "commit_hash": "a" * 40})
    assert not res["ok"]
    assert "branche de base" in res["error"]
    assert calls == []  # publication_precheck jamais appele avec un repli master
