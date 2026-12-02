"""Gestion des worktrees Git pour l'isolation des missions SEO.

REGLE ABSOLUE : le working tree personnel de l'utilisateur (ex: Vintalyze_New)
n'est JAMAIS touche par les missions du studio. Chaque implementation travaille
dans un worktree separe (git worktree add) base sur la branche principale,
avec une branche seo/<id>-<slug> dediee. Aucune modification personnelle n'est
jamais supprimee, reinitialisee ou commitee par le studio.

Les worktrees sont crees dans <repo>/.seo-worktrees/ — a l'interieur du depot
pour rester sur le meme volume, mais ignores si .gitignore les couvre (sinon
signale honnetement).
"""
from __future__ import annotations

import re
from pathlib import Path

from engine.git_auth import AUTH_HINT, git_env, run_isolated


def git(repo: Path, args: list[str], timeout: int = 60) -> dict:
    """Operation git du studio — non-interactive et insensible au blocage par
    petits-fils (popups GCM). Le token stocke est injecte via http.extraheader,
    le credential helper est desactive : aucune popup GUI ne peut apparaitre,
    et le timeout s'applique reellement."""
    res = run_isolated(["git"] + args, timeout=timeout, cwd=str(repo), env=git_env())
    if not res["ok"] and ("could not read" in res["stderr"] or "Authentication failed" in res["stderr"]):
        res["stderr"] = res["stderr"] + " — " + AUTH_HINT
    return res


def slugify(text: str, maxlen: int = 30) -> str:
    import unicodedata
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    slug = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return slug[:maxlen].strip("-") or "action"


def create_seo_worktree(repo_path: str, impl_id: int, title: str,
                        base_branch: str = "master") -> dict:
    """Cree un worktree isole + branche seo dediee. Ne touche JAMAIS le working
    tree personnel — git worktree add opere en dehors."""
    repo = Path(repo_path)
    if not (repo / ".git").exists():
        return {"ok": False, "error": "pas un depot git"}

    slug = slugify(title)
    branch = f"seo/impl-{impl_id}-{slug}"
    wt_dir = repo / ".seo-worktrees" / f"impl-{impl_id}"

    if wt_dir.exists():
        return {"ok": False, "error": f"le worktree existe deja: {wt_dir}"}

    # rafraichir la reference distante — lecture seule, aucune ecriture sur le working tree
    fetched = git(repo, ["fetch", "origin", base_branch], timeout=120)
    if not fetched["ok"]:
        return {"ok": False, "error": "actualisation de la branche distante impossible"}

    base = f"refs/remotes/origin/{base_branch}"
    check = git(repo, ["rev-parse", "--verify", base + "^{commit}"])
    if not check["ok"]:
        return {"ok": False, "error": f"branche de base distante introuvable: {base_branch}"}
    base_commit = check["stdout"].strip()

    res = git(repo, ["worktree", "add", str(wt_dir), "-b", branch, base_commit], timeout=120)
    if not res["ok"]:
        return {"ok": False, "error": f"echec worktree add: {res['stderr'][:300]}"}

    # verifier que .seo-worktrees est ignore — sinon le signaler honnetement
    ign = git(repo, ["check-ignore", ".seo-worktrees"])
    ignored = ign["ok"]

    return {
        "ok": True, "worktree_path": str(wt_dir), "branch": branch, "base": base, "base_commit": base_commit,
        "gitignore_covered": ignored,
        "note": None if ignored else ".seo-worktrees n'est pas dans .gitignore — invisible dans le working tree personnel uniquement si ignore",
    }


def worktree_status(wt_path: str) -> dict:
    """Etat reel d'un worktree : branche, modifications, diff stat — lecture seule."""
    wt = Path(wt_path)
    if not wt.exists():
        return {"ok": False, "error": "worktree introuvable"}
    branch = git(wt, ["branch", "--show-current"])
    status = git(wt, ["status", "--porcelain"])
    files = [l.strip() for l in status["stdout"].splitlines() if l.strip()] if status["ok"] else []
    diffstat = git(wt, ["diff", "--stat", "HEAD"])
    log = git(wt, ["log", "--oneline", "-5"])
    return {
        "ok": True, "branch": branch["stdout"], "modified_files": files,
        "diff_stat": diffstat["stdout"], "recent_commits": log["stdout"].splitlines(),
        "uncommitted_count": len(files),
    }


def worktree_diff(wt_path: str, max_chars: int = 30000, *, base_commit: str | None = None) -> dict:
    """Diff des modifications — non commitees d'abord ; si tout est deja commite,
    diff de la branche entiere vs master (le contenu reel de l'implementation).
    Sans ce repli, impossible de relire les modifications apres le commit."""
    wt = Path(wt_path)
    if not wt.exists():
        return {"ok": False, "error": "worktree introuvable"}
    if not base_commit or not re.fullmatch(r"[0-9a-f]{40,64}", base_commit):
        return {"ok": False, "error": "commit de base non atteste — diff complet indisponible"}
    d = git(wt, ["diff", base_commit, "--"], timeout=30)
    if not d["ok"]:
        return {"ok": False, "error": "diff impossible"}
    text = d["stdout"] or ""
    # les fichiers nouvellement crees (non suivis) ne sont pas dans git diff —
    # sans eux, un sitemap.xml fraichement genere serait invisible a la relecture
    untracked = git(wt, ["ls-files", "--others", "--exclude-standard"], timeout=15)
    for f in (untracked["stdout"] or "").strip().splitlines():
        f = f.strip()
        if not f:
            continue
        fp = wt / f
        try:
            if fp.exists() and fp.stat().st_size < 100000:
                content = fp.read_text(encoding="utf-8", errors="replace")
                lines = content.splitlines()
                header = "\ndiff --git a/" + f + " b/" + f + "\nnew file\n--- /dev/null\n+++ b/" + f + "\n"
                body = "\n".join("+" + ln for ln in lines[:400]) + "\n"
                text += header + body
        except (OSError, UnicodeDecodeError):
            pass
    source = "branche_vs_commit_base"
    return {"ok": True, "diff": text[:max_chars], "truncated": len(text) > max_chars, "source": source}


def remove_worktree(repo_path: str, wt_path: str) -> dict:
    """Supprime un worktree proprement — UNIQUEMENT apres validation explicite
    (merge effectue ou abandon confirmé). Jamais automatique."""
    repo = Path(repo_path)
    res = git(repo, ["worktree", "remove", wt_path, "--force"], timeout=60)
    return {"ok": res["ok"], "error": res["stderr"][:300] if not res["ok"] else None}
