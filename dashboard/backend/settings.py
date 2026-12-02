"""Gestion des parametres projet — lecture/ecriture config client + verification
reelle de l'acces au projet source (git, chemin, etat).

Multi-projets par construction : chaque projet a son clients/<id>/config.json.
"""
from __future__ import annotations

import json
import re
from engine.project_target import normalize_repo
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
CLIENTS = ROOT / "clients"


def config_path(project_id: str) -> Path:
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", project_id):
        raise ValueError("identifiant projet invalide")
    return CLIENTS / project_id / "config.json"


def load_config(project_id: str) -> dict | None:
    p = config_path(project_id)
    if not p.exists():
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def save_config(project_id: str, cfg: dict) -> None:
    p = config_path(project_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _git(source: Path, args: list[str], timeout: int = 20) -> dict:
    """Execute git dans le projet source. Ne leve jamais d'exception."""
    try:
        kw = {}
        if hasattr(subprocess, "CREATE_NO_WINDOW"):
            kw["creationflags"] = subprocess.CREATE_NO_WINDOW
        proc = subprocess.run(
            ["git"] + args, capture_output=True, text=True, timeout=timeout,
            cwd=str(source), encoding="utf-8", errors="replace", **kw,
        )
        return {"ok": proc.returncode == 0, "stdout": (proc.stdout or "").strip(),
                "stderr": (proc.stderr or "").strip()}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "stdout": "", "stderr": str(exc)}


def verify_source_access(project_id: str) -> dict:
    """Verification REELLE de l'acces au projet source — aucune supposition.

    Controle : existence du chemin, presence git, remote, branche courante,
    branche principale, etat des modifications locales (jamais ecrasees).
    """
    cfg = load_config(project_id)
    if not cfg:
        return {"ok": False, "error": f"pas de config pour {project_id}"}
    src = (cfg.get("source") or {}).get("local_path")
    if not src:
        return {"ok": False, "error": "source.local_path non configure"}
    path = Path(src)
    out: dict = {"configured_path": src, "checks": {}, "ok": False}

    out["checks"]["path_exists"] = path.exists()
    if not path.exists():
        out["error"] = "le chemin configure n'existe pas"
        return out
    out["checks"]["is_git_repo"] = (path / ".git").exists()
    if not out["checks"]["is_git_repo"]:
        out["error"] = "le dossier n'est pas un depot git"
        return out

    remote = _git(path, ["remote", "get-url", "origin"])
    out["checks"]["remote_url"] = remote["stdout"] if remote["ok"] else None
    branch = _git(path, ["branch", "--show-current"])
    out["checks"]["current_branch"] = branch["stdout"] if branch["ok"] else None

    main = (cfg.get("source") or {}).get("main_branch")
    exists = _git(path, ["rev-parse", "--verify", f"refs/heads/{main}"]) if main else {"ok": False}
    out["checks"]["main_branch"] = main
    out["checks"]["main_branch_exists"] = exists["ok"]

    status = _git(path, ["status", "--porcelain"])
    dirty = [l for l in status["stdout"].splitlines() if l.strip()] if status["ok"] else []
    out["checks"]["dirty_files_count"] = len(dirty)
    out["checks"]["dirty_files_sample"] = dirty[:8]
    # avertissement majeur : des modifications locales existent — jamais ecrasees,
    # mais toute intervention devra en tenir compte honnetement
    out["checks"]["clean"] = len(dirty) == 0

    configured_repo = (cfg.get("source") or {}).get("github_repo", "")
    try:
        out["checks"]["remote_matches_config"] = normalize_repo(configured_repo) == normalize_repo(out["checks"]["remote_url"])
        push = _git(path, ["remote", "get-url", "--push", "--all", "origin"])
        out["checks"]["push_remote_matches_config"] = bool(push["ok"] and push["stdout"] and all(normalize_repo(u) == normalize_repo(configured_repo) for u in push["stdout"].splitlines()))
    except ValueError:
        out["checks"]["remote_matches_config"] = False
        out["checks"]["push_remote_matches_config"] = False

    out["ok"] = all([
        out["checks"]["path_exists"], out["checks"]["is_git_repo"],
        out["checks"]["remote_matches_config"], out["checks"]["push_remote_matches_config"], out["checks"]["main_branch_exists"],
    ])
    if not out["checks"]["clean"]:
        out["warning"] = (
            f"{len(dirty)} fichier(s) avec modifications locales non commitees — "
            "toute intervention devra les preserver (jamais d'ecrasement)")
    return out
