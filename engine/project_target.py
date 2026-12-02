"""Explicit Git target identity; no project-name fallback."""
from __future__ import annotations

import re
from pathlib import Path


def normalize_repo(value: str) -> str:
    """Accept owner/name or canonical HTTPS/SSH GitHub remote, never substring matches."""
    value = (value or "").strip()
    for prefix in ("https://github.com/", "ssh://git@github.com/", "git@github.com:"):
        if value.startswith(prefix):
            value = value[len(prefix):]
            break
    value = value.rstrip("/")
    if value.endswith(".git"):
        value = value[:-4]
    if not re.fullmatch(r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+", value):
        raise ValueError("depot GitHub invalide")
    if any(part in (".", "..") for part in value.split("/")):
        raise ValueError("depot GitHub invalide")
    return value.lower()


def config_target(project_id: str) -> tuple[str, str, str]:
    from dashboard.backend.settings import load_config
    cfg = load_config(project_id)
    if not cfg or cfg.get("project_id") != project_id:
        raise ValueError("configuration projet inconnue")
    src = cfg.get("source") or {}
    repo = normalize_repo(src.get("github_repo"))
    branch = src.get("main_branch")
    if not isinstance(branch, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", branch) or ".." in branch or branch.endswith(("/", ".", ".lock")) or "//" in branch:
        raise ValueError("branche principale explicite invalide")
    local = src.get("local_path")
    if not local:
        raise ValueError("chemin source non configure")
    return repo, branch, str(Path(local).resolve())


def implementation_target(impl: dict) -> tuple[str, str]:
    """Old records without provenance must not be silently assigned a repository."""
    repo, branch, local = config_target(impl["project_id"])
    if (impl.get("target_repo") != repo or impl.get("base_branch") != branch
            or impl.get("target_local_path") != local):
        raise ValueError("cible non attestee ou modifiee — revalidation manuelle requise")
    if not re.fullmatch(r"[0-9a-f]{40,64}", impl.get("base_commit") or ""):
        raise ValueError("commit de base non atteste")
    return repo, branch


def verify_worktree(impl: dict, git) -> tuple[str, str]:
    repo, base = implementation_target(impl)
    root = Path(impl["target_local_path"]).resolve()
    wt = Path(impl.get("worktree_path") or "").resolve()
    expected = (root / ".seo-worktrees" / f"impl-{impl['id']}").resolve()
    if wt != expected or not wt.is_dir() or not wt.is_relative_to(root / ".seo-worktrees"):
        raise ValueError("worktree non autorise")
    def checked(args):
        result = git(wt, args)
        if not result.get("ok"):
            raise ValueError("verification Git impossible")
        return result.get("stdout", "").strip()
    if normalize_repo(checked(["remote", "get-url", "origin"])) != repo:
        raise ValueError("remote Git incoherent")
    push_urls = checked(["remote", "get-url", "--push", "--all", "origin"]).splitlines()
    if not push_urls or any(normalize_repo(url) != repo for url in push_urls):
        raise ValueError("remote de push incoherent")
    if checked(["branch", "--show-current"]) != impl.get("branch"):
        raise ValueError("branche worktree incoherente")
    if not git(wt, ["merge-base", "--is-ancestor", impl["base_commit"], "HEAD"]).get("ok"):
        raise ValueError("commit de base absent de la branche")
    return repo, base


def attest_target(impl: dict, git) -> dict:
    """Retro-attestation NON DESTRUCTIVE d'une implementation ancienne sans instantane.

    Ne modifie aucune donnee : verifie le worktree reel (chemin, remotes lecture/push,
    branche) puis calcule le commit de base effectif — le merge-base factuel entre HEAD
    et origin/<branche> apres fetch. Leve ValueError si la moindre verification echoue :
    aucune valeur n'est alors retenue, jamais de reattribution automatique.
    """
    repo, branch, local = config_target(impl["project_id"])
    if impl.get("base_branch") and impl["base_branch"] != branch:
        raise ValueError(
            f"branche enregistree ({impl['base_branch']}) differente de la configuration ({branch})"
            " — verification humaine requise, revalidation automatique refusee")
    root = Path(local).resolve()
    wt = Path(impl.get("worktree_path") or "").resolve()
    expected = (root / ".seo-worktrees" / f"impl-{impl['id']}").resolve()
    if wt != expected or not wt.is_dir() or not wt.is_relative_to(root / ".seo-worktrees"):
        raise ValueError("worktree absent ou hors du chemin attendu — impossible d'attester")
    def checked(args, timeout=30):
        result = git(wt, args, timeout=timeout)
        if not result.get("ok"):
            raise ValueError("verification Git impossible: " + (result.get("stderr") or "")[:200])
        return result.get("stdout", "").strip()
    if normalize_repo(checked(["remote", "get-url", "origin"])) != repo:
        raise ValueError("remote Git du worktree incoherent avec la configuration projet")
    push_urls = checked(["remote", "get-url", "--push", "--all", "origin"]).splitlines()
    if not push_urls or any(normalize_repo(url) != repo for url in push_urls):
        raise ValueError("remote de push incoherent avec la configuration projet")
    if checked(["branch", "--show-current"]) != impl.get("branch"):
        raise ValueError("branche courante du worktree incoherente avec l'implementation")
    if not git(wt, ["fetch", "origin"], timeout=120).get("ok"):
        raise ValueError("git fetch impossible — pas d'attestation sur une reference obsolete")
    merge_base = checked(["merge-base", "HEAD", f"origin/{branch}"])
    if not re.fullmatch(r"[0-9a-f]{40,64}", merge_base):
        raise ValueError("merge-base introuvable — la branche ne partage aucun ancetre avec la cible")
    return {"target_repo": repo, "target_local_path": str(root),
            "base_branch": branch, "base_commit": merge_base}
