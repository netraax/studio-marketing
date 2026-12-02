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
                        base_branch: str) -> dict:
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

    # rafraichir TOUTES les references distantes avant creation. Un echec est
    # bloquant : continuer sur une reference locale ou stale recreerait exactement
    # le probleme d'implementation partie d'un ancien master.
    fetch = git(repo, ["fetch", "origin"], timeout=120)
    if not fetch["ok"]:
        return {"ok": False,
                "error": "git fetch origin impossible — creation annulee pour eviter une base obsolete: "
                         + (fetch["stderr"] or fetch["stdout"] or "erreur inconnue")[:300]}

    base = f"refs/remotes/origin/{base_branch}"
    check = git(repo, ["rev-parse", "--verify", base + "^{commit}"])
    if not check["ok"]:
        return {"ok": False,
                "error": f"reference distante introuvable apres fetch: origin/{base_branch}. Creation annulee — pas de repli sur une branche locale potentiellement obsolete."}
    base_commit = check["stdout"].strip()

    # base immutable : le SHA exact est utilise plutot que la ref mobile origin/master
    res = git(repo, ["worktree", "add", str(wt_dir), "-b", branch, base_commit], timeout=120)
    if not res["ok"]:
        return {"ok": False, "error": f"echec worktree add: {res['stderr'][:300]}"}

    head = git(wt_dir, ["rev-parse", "HEAD"])
    if not head["ok"] or head["stdout"].strip() != base_commit:
        return {"ok": False,
                "error": f"worktree cree mais son HEAD ne correspond pas au SHA de depart attendu ({base_commit[:12]}) — verification humaine requise"}

    # verifier que .seo-worktrees est ignore — sinon le signaler honnetement
    ign = git(repo, ["check-ignore", ".seo-worktrees"])
    ignored = ign["ok"]

    return {
        "ok": True, "worktree_path": str(wt_dir), "branch": branch, "base": base, "base_commit": base_commit,
        "gitignore_covered": ignored,
        "note": None if ignored else ".seo-worktrees n'est pas dans .gitignore — invisible dans le working tree personnel uniquement si ignore",
    }


def _parse_merge_tree_name_only(stdout: str) -> tuple[list[str], str]:
    """Parse `git merge-tree --write-tree --name-only` : ligne 1 = arbre resultant,
    lignes suivantes avant la ligne vide = fichiers en conflit, puis messages."""
    lines = (stdout or "").splitlines()
    files: list[str] = []
    messages: list[str] = []
    in_messages = False
    for line in lines[1:]:
        if not line.strip():
            in_messages = True
            continue
        if in_messages:
            messages.append(line)
        else:
            files.append(line.strip())
    return files, "\n".join(messages)


def publication_precheck(wt_path: str, base_branch: str,
                         base_sha: str | None = None) -> dict:
    """Verification non destructive avant publication (push/PR/fusion).

    - fetch origin systematique pour eviter toute decision sur une ref stale
    - compare le SHA actuel de origin/<base_branch> au SHA de depart enregistre
    - si master a evolue, simule la fusion HEAD + origin/<base_branch> avec
      merge-tree : aucune ref ni aucun fichier du worktree n'est modifie
    - retourne les fichiers en conflit pour qu'une correction puisse integrer
      master sans ecraser les corrections precedentes.
    """
    wt = Path(wt_path)
    if not wt.exists():
        return {"ok": False, "error": "worktree introuvable"}

    fetch = git(wt, ["fetch", "origin"], timeout=120)
    if not fetch["ok"]:
        return {"ok": False,
                "error": "git fetch origin impossible avant publication — verification de fraicheur non faite: "
                         + (fetch["stderr"] or fetch["stdout"] or "erreur inconnue")[:300]}

    remote_ref = f"origin/{base_branch}"
    current = git(wt, ["rev-parse", "--verify", remote_ref])
    if not current["ok"]:
        return {"ok": False, "error": f"reference distante introuvable apres fetch: {remote_ref}"}
    current_sha = current["stdout"].strip()

    if not base_sha:
        mb = git(wt, ["merge-base", "HEAD", remote_ref])
        if mb["ok"] and mb["stdout"].strip():
            base_sha = mb["stdout"].strip()
    if not base_sha:
        return {"ok": False,
                "error": "SHA de depart absent et merge-base introuvable — publication bloquee pour eviter une fusion non verifiee"}

    result = {
        "ok": True, "base_branch": base_branch, "base_sha": base_sha,
        "current_sha": current_sha, "evolved": current_sha != base_sha,
        "conflicts": [], "overlapping_files": [], "merge_messages": "",
    }
    if not result["evolved"]:
        return result

    ours = git(wt, ["diff", "--name-only", base_sha, "HEAD"])
    theirs = git(wt, ["diff", "--name-only", base_sha, remote_ref])
    if ours["ok"] and theirs["ok"]:
        ours_files = {l.strip() for l in ours["stdout"].splitlines() if l.strip()}
        theirs_files = {l.strip() for l in theirs["stdout"].splitlines() if l.strip()}
        result["overlapping_files"] = sorted(ours_files & theirs_files)

    # le merge-base reel est calcule par git — comme le ferait GitHub lors de la fusion.
    # Forcer le SHA de depart cree des conflits fantomes quand la branche contient deja
    # la base (apres une reparation de conflits notamment) : la simulation doit refleter
    # la fusion reelle, pas rejouer l'historique depuis l'origine.
    mt = git(wt, ["merge-tree", "--write-tree", "--name-only",
                  "HEAD", remote_ref], timeout=60)
    files, messages = _parse_merge_tree_name_only(mt["stdout"])
    result["merge_messages"] = messages
    if mt["ok"]:
        return result
    if files or "CONFLICT" in mt["stdout"]:
        result["conflicts"] = files or result["overlapping_files"]
        return result

    return {"ok": False,
            "error": "simulation de fusion impossible — publication bloquee par prudence: "
                     + (mt["stderr"] or mt["stdout"] or "erreur inconnue")[:300]}


def sync_worktree_base(wt_path: str, base_branch: str) -> dict:
    """Replace la branche seo sur le dernier origin/<base_branch> SANS toucher
    aux fichiers du worktree. Operation reservee au stade avant premier commit :
    si la branche contient deja des commits propres, elle est refusee pour ne
    rien ecraser. Les corrections non commitees sont conservees telles quelles."""
    wt = Path(wt_path)
    if not wt.exists():
        return {"ok": False, "error": "worktree introuvable"}

    fetch = git(wt, ["fetch", "origin"], timeout=120)
    if not fetch["ok"]:
        return {"ok": False,
                "error": "git fetch origin impossible avant resynchronisation: "
                         + (fetch["stderr"] or fetch["stdout"] or "erreur inconnue")[:300]}

    remote_ref = f"origin/{base_branch}"
    current = git(wt, ["rev-parse", "--verify", remote_ref])
    if not current["ok"]:
        return {"ok": False, "error": f"reference distante introuvable apres fetch: {remote_ref}"}
    current_sha = current["stdout"].strip()
    head = git(wt, ["rev-parse", "HEAD"])
    if not head["ok"]:
        return {"ok": False, "error": "HEAD du worktree illisible"}
    previous_sha = head["stdout"].strip()

    if previous_sha == current_sha:
        return {"ok": True, "changed": False, "base_sha": current_sha,
                "previous_base_sha": previous_sha,
                "note": "la branche est deja sur le dernier " + remote_ref}

    # Garde-fou anti-perte : n'autoriser le deplacement que si HEAD est deja
    # un ancêtre du master distant (aucun commit propre a la branche seo).
    ancestor = git(wt, ["merge-base", "--is-ancestor", "HEAD", remote_ref])
    if ancestor.get("returncode") != 0:
        return {"ok": False,
                "error": "resynchronisation automatique refusee — la branche contient des commits propres. "
                         "Aucune correction n'a ete touchee ; une integration manuelle ou une correction ciblee est requise."}

    staged = git(wt, ["diff", "--cached", "--quiet"])
    if staged.get("returncode") == 1:
        return {"ok": False,
                "error": "des modifications sont deja indexees — resynchronisation refusee pour ne pas melanger index et worktree"}
    if staged.get("returncode") not in (0, 1):
        return {"ok": False,
                "error": "verification de l'index impossible — resynchronisation annulee: "
                         + (staged["stderr"] or "erreur inconnue")[:200]}

    # --mixed deplace la branche et l'index, mais ne reecrit aucun fichier :
    # les corrections non commitees restent presentes dans le worktree.
    res = git(wt, ["reset", "--mixed", current_sha], timeout=60)
    if not res["ok"]:
        return {"ok": False, "error": "echec resynchronisation: " + (res["stderr"] or "erreur inconnue")[:300]}
    return {"ok": True, "changed": True, "base_sha": current_sha,
            "previous_base_sha": previous_sha,
            "note": "branche resynchronisee sur le dernier " + remote_ref +
                    " — les fichiers modifies n'ont pas ete reecrits"}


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
