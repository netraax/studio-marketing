"""Regression tests for Git target identity, no external writes."""
import pytest
from engine.project_target import normalize_repo, implementation_target
from engine import github_sync as gh

@pytest.mark.parametrize("remote", ["https://github.com/Owner/Repo.git", "git@github.com:Owner/Repo.git", "ssh://git@github.com/Owner/Repo", "owner/repo"])
def test_normalized_repo(remote):
    assert normalize_repo(remote) == "owner/repo"

@pytest.mark.parametrize("remote", ["https://other.example/owner/repo", "https://github.com/owner/repo/extra", "owner/..", ""])
def test_invalid_repo(remote):
    with pytest.raises(ValueError):
        normalize_repo(remote)

def test_target_mismatch(monkeypatch):
    monkeypatch.setattr("engine.project_target.config_target", lambda project: ("owner/piano", "release/web", "/repo"))
    impl = {"project_id": "third", "target_repo": "owner/vinta", "base_branch": "release/web", "target_local_path": "/repo", "base_commit": "a"*40}
    with pytest.raises(ValueError):
        implementation_target(impl)
    impl["target_repo"] = "owner/piano"
    assert implementation_target(impl) == ("owner/piano", "release/web")

def test_merge_refuses_wrong_pr(monkeypatch):
    monkeypatch.setattr(gh, "pr_status", lambda *a: {"ok": True, "head_repo": "owner/other", "base_repo": "owner/third", "head_sha": "a"*40, "head_ref": "seo/test", "base_ref": "release/web"})
    def no_write(*a, **k):
        pytest.fail("unexpected GitHub mutation")
    monkeypatch.setattr(gh, "_req", no_write)
    assert not gh.merge_pr("owner/third", 1, head="seo/test", base="release/web", expected_sha="a"*40)["ok"]


def _matching_pr_status(**overrides):
    st = {
        "ok": True, "state": "open", "merged": False, "mergeable": True,
        "checks_state": "pending",
        "head_repo": "owner/repo", "base_repo": "owner/repo",
        "head_sha": "a" * 40, "head_ref": "seo/test", "base_ref": "master",
        "checks": [{"name": "Vercel", "status": "queued", "conclusion": None}],
    }
    st.update(overrides)
    return st


def test_merge_pending_names_unfinished_checks(monkeypatch):
    monkeypatch.setattr(gh, "pr_status", lambda *a: _matching_pr_status())
    def no_write(*a, **k):
        pytest.fail("unexpected GitHub mutation")
    monkeypatch.setattr(gh, "_req", no_write)

    res = gh.merge_pr("owner/repo", 1, head="seo/test", base="master", expected_sha="a" * 40)

    assert not res["ok"]
    assert res["blocked"]
    assert "Vercel" in res["error"]
    assert "pas encore termines" in res["error"]


def test_merge_failure_names_failed_checks(monkeypatch):
    monkeypatch.setattr(gh, "pr_status", lambda *a: _matching_pr_status(
        checks_state="failure",
        checks=[{"name": "Vercel", "status": "completed", "conclusion": "failure"}],
    ))
    def no_write(*a, **k):
        pytest.fail("unexpected GitHub mutation")
    monkeypatch.setattr(gh, "_req", no_write)

    res = gh.merge_pr("owner/repo", 1, head="seo/test", base="master", expected_sha="a" * 40)

    assert not res["ok"]
    assert res["blocked"]
    assert "Vercel" in res["error"]
    assert "en echec" in res["error"]
