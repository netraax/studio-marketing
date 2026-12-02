"""Tests du mecanisme d'isolation git — repos temporaires uniquement."""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from engine.db import migrate, ensure_columns
from engine.worktrees import create_seo_worktree, publication_precheck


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


def remote_seed(tmp_path: Path):
    remote = tmp_path / "remote.git"
    sh(["init", "--bare", "-b", "master", str(remote)], tmp_path)
    seed = init_repo(tmp_path / "seed")
    base = commit_file(seed, "file.txt", "base\n", "base")
    sh(["remote", "add", "origin", str(remote)], seed)
    sh(["push", "-u", "origin", "master"], seed)
    return remote, seed, base


def clone(remote: Path, dest: Path) -> Path:
    sh(["clone", str(remote), str(dest)], dest.parent)
    sh(["config", "user.email", "test@example.com"], dest)
    sh(["config", "user.name", "Test"], dest)
    return dest


def test_create_worktree_fetch_et_utilise_le_sha_distant_actuel(tmp_path):
    remote, seed, old_sha = remote_seed(tmp_path)
    workrepo = clone(remote, tmp_path / "workrepo")

    # le distant avance APRES le clone : sans fetch, origin/master local resterait ancien
    new_sha = commit_file(seed, "file.txt", "base\nnouveau master\n", "advance master")
    sh(["push", "origin", "master"], seed)
    assert new_sha != old_sha

    res = create_seo_worktree(str(workrepo), 1, "optimisation test", "master")
    assert res["ok"], res.get("error")
    assert res["base_commit"] == new_sha
    wt = Path(res["worktree_path"])
    assert sh(["rev-parse", "HEAD"], wt) == new_sha
    assert (wt / "file.txt").read_text(encoding="utf-8") == "base\nnouveau master\n"


def test_create_worktree_refuse_une_base_non_fetchable(tmp_path):
    repo = init_repo(tmp_path / "local-only")
    commit_file(repo, "file.txt", "base\n", "base")
    res = create_seo_worktree(str(repo), 2, "optimisation test", "master")
    assert not res["ok"]
    assert "git fetch origin impossible" in res["error"]


def test_publication_precheck_detecte_evolution_et_conflit_reel(tmp_path):
    remote, seed, base_sha = remote_seed(tmp_path)
    workrepo = clone(remote, tmp_path / "workrepo")

    sh(["checkout", "-b", "seo/test"], workrepo)
    commit_file(workrepo, "file.txt", "ours\n", "correction seo")

    # master avance sur la meme ligne : le merge simule doit signaler un vrai conflit
    commit_file(seed, "file.txt", "theirs\n", "changement concurrent")
    sh(["push", "origin", "master"], seed)

    pre = publication_precheck(str(workrepo), "master", base_sha)
    assert pre["ok"], pre.get("error")
    assert pre["evolved"] is True
    assert pre["current_sha"] != base_sha
    assert "file.txt" in pre["conflicts"]
    # verification non destructive : la correction locale reste exactement en place
    assert (workrepo / "file.txt").read_text(encoding="utf-8") == "ours\n"
    assert sh(["status", "--porcelain"], workrepo) == ""


def test_publication_precheck_evolution_sans_conflit(tmp_path):
    remote, seed, base_sha = remote_seed(tmp_path)
    workrepo = clone(remote, tmp_path / "workrepo")

    sh(["checkout", "-b", "seo/test"], workrepo)
    commit_file(workrepo, "seo.txt", "correction\n", "correction seo")
    commit_file(seed, "autre.txt", "master\n", "changement independent")
    sh(["push", "origin", "master"], seed)

    pre = publication_precheck(str(workrepo), "master", base_sha)
    assert pre["ok"], pre.get("error")
    assert pre["evolved"] is True
    assert pre["conflicts"] == []


def test_base_commit_est_une_colonne_additive():
    import sqlite3
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    migrate(conn)
    ensure_columns(conn)
    ensure_columns(conn)
    cols = [r[1] for r in conn.execute("PRAGMA table_info(implementations)").fetchall()]
    assert "base_commit" in cols
    conn.close()
