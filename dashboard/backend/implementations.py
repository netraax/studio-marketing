"""Chaine d'implementation des recommandations — missions Devin dans des worktrees
isoles + operations Git deterministes avec autorisations humaines explicites.

Architecture de securite :
- les missions ecrivent UNIQUEMENT dans le worktree seo dedie (jamais dans la
  copie personnelle de l'utilisateur)
- l'agent ne commit/push JAMAIS : les operations Git sont deterministes, executees
  par le backend UNIQUEMENT sur autorisation explicite via les endpoints
- chaque transition est enregistree dans recommendation_events avec preuves
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from engine.db import set_lifecycle
from engine.worktrees import (
    create_seo_worktree, worktree_status, worktree_diff, git,
)
from dashboard.backend import settings as proj_settings


def build_implementation_prompt(project_id: str, recs: list[dict], worktree_path: str,
                                branch: str, base_branch: str) -> str:
    """Prompt complet et contextualise — l'utilisateur n'a rien a rediger."""
    cfg = proj_settings.load_config(project_id) or {}
    biz = cfg.get("business") or {}
    objectives = " ; ".join(biz.get("objectives") or [])
    recs_text = "\n".join(
        f"- RECOMMANDATION #{r['id']} [{r['action_type']}] {r['title']}\n"
        f"  Detail et preuves : {(r.get('detail') or 'non fourni')[:600]}"
        for r in recs)
    return f"""Tu es Devin, agent d'implementation SEO pour le projet {project_id} ({cfg.get('site_url')}).

CONTEXTE : les recommandations suivantes ont ete approuvees par l'utilisateur.
{recs_text}

OBJECTIFS BUSINESS DU PROJET : {objectives or 'croissance organique du trafic qualifie'}

ENVIRONNEMENT DE TRAVAIL — REGLES STRICTES :
- NE crée PAS de fichier de documentation/rapport (SEO-IMPLEMENTATION.md ou similaire) dans le projet cible — les rapports restent dans le Marketing Studio.
1. Tu travailles EXCLUSIVEMENT dans le worktree isole : {worktree_path}
   (branche {branch}, basee sur {base_branch}). N'ecris AUCUN fichier en dehors.
2. NE TOUCHE JAMAIS a la copie personnelle du developpeur (elle contient du travail non commite).
3. INTERDIT de commit, push, ou toute operation git d'ecriture — ces operations seront
   effectuees par le backend apres validation humaine. Tu prepares, l'humain decide.

MISSION :
1. Examine l'architecture du projet source dans le worktree (framework, conventions, structure des pages).
2. Verifie s'il existe des regles de developpement documentees (README, AGENTS.md, docs).
3. Implemente les modifications SEO necessaires pour chaque recommandation.
4. Si le projet a des tests ou un build verifiable rapidement, execute-les et rapporte les resultats.
   Ne lance pas de processus long ou interactif.
5. Verifie l'absence de regression evidente (syntaxe, imports, coherence).
6. Produis dans {worktree_path}/SEO-IMPLEMENTATION.md : la liste exacte des fichiers modifies,
   le detail des changements par fichier, les resultats des tests, les points de vigilance,
   et ce qui resterait a faire.
7. Termine par un resume en francais clair de 5 lignes maximum : quoi, ou, resultat des tests.

Aucune invention : si une recommandation est inapplicable en l'etat, explique pourquoi
honnetement dans le rapport plutot que de forcer une modification douteuse.

EFFICACITE TOKENS : travaille de maniere ciblee — lis d'abord la structure (arborescence),
puis uniquement les fichiers directement concernes par les recommandations. Ne relis jamais
un fichier deja lu, ne liste pas les dossiers en profondeur sans necessite, et evite les
commandes exploratoires larges (find/grep recursifs complets) quand un chemin precis suffit."""


def start_implementation(conn: sqlite3.Connection, manager, project_id: str,
                         rec_ids: list[int], mode: str = "accept-edits",
                         model: str | None = None, thought: str | None = None) -> dict:
    """Cree l'implementation + worktree isole + lance la mission Devin contextualisee."""
    cfg = proj_settings.load_config(project_id)
    if not cfg or not (cfg.get("source") or {}).get("local_path"):
        return {"ok": False, "error": "projet source non configure — voir Parametres"}
    repo = cfg["source"]["local_path"]
    base = cfg["source"].get("main_branch", "master")

    recs = [dict(r) for r in conn.execute(
        f"""SELECT id, title, detail, action_type, priority, lifecycle FROM recommendations
            WHERE id IN ({','.join('?' * len(rec_ids))}) AND project_id=?""",
        (*rec_ids, project_id)).fetchall()]
    if len(recs) != len(rec_ids):
        return {"ok": False, "error": "certaines recommandations sont introuvables"}
    blocked = [r["id"] for r in recs if (r.get("lifecycle") or "en_attente") in
               ("en_cours", "modifications_pretes", "terminee", "fusionnee", "rejetee")]
    if blocked:
        return {"ok": False, "error": f"recommandations non implementables dans leur statut actuel: {blocked}"}
    # garde-fou : la mise en oeuvre exige une approbation humaine prealable
    not_approved = [r["id"] for r in recs if (r.get("lifecycle") or "en_attente") not in
                    ("approuvee", "correction_demandee")]
    if not_approved:
        return {"ok": False,
                "error": f"approbation requise avant mise en oeuvre — recommandations non approuvees: {not_approved}. Approuvez-les d'abord dans Validations."}

    now = datetime.now(timezone.utc).isoformat()
    cur = conn.execute(
        """INSERT INTO implementations (project_id, base_branch, created_at, status, notes)
           VALUES (?, ?, ?, 'creation_worktree', ?)""",
        (project_id, base, now, f"recommandations {rec_ids}"))
    impl_id = cur.lastrowid
    for rid in rec_ids:
        conn.execute("INSERT INTO implementation_recs VALUES (?, ?)", (impl_id, rid))
    conn.commit()

    title_for_branch = recs[0]["title"] if len(recs) == 1 else f"groupe-{len(recs)}-recommandations"
    wt = create_seo_worktree(repo, impl_id, title_for_branch, base)
    if not wt["ok"]:
        conn.execute("UPDATE implementations SET status='bloquee', notes=? WHERE id=?",
                     (wt["error"], impl_id))
        conn.commit()
        return {"ok": False, "error": wt["error"], "implementation_id": impl_id}

    conn.execute("UPDATE implementations SET branch=?, worktree_path=?, status='en_cours' WHERE id=?",
                 (wt["branch"], wt["worktree_path"], impl_id))
    conn.commit()

    prompt = build_implementation_prompt(project_id, recs, wt["worktree_path"], wt["branch"], base)
    run = manager.start(project_id, "custom", mode, model, thought, prompt)
    conn.execute("UPDATE implementations SET run_id=? WHERE id=?", (run.run_id, impl_id))
    conn.commit()

    for r in recs:
        set_lifecycle(conn, r["id"], "en_cours", "implementation",
                      evidence=f"implementation #{impl_id} — branche {wt['branch']} (worktree isole, "
                               "copie personnelle preservee)", actor="devin")
    return {
        "ok": True, "implementation_id": impl_id, "run_id": run.run_id,
        "branch": wt["branch"], "worktree_path": wt["worktree_path"],
        "recommendations": rec_ids,
        "note": "mission lancee dans le worktree isole — la copie personnelle n'est pas touchee",
    }


def implementation_detail(conn: sqlite3.Connection, impl_id: int) -> dict | None:
    impl = conn.execute("SELECT * FROM implementations WHERE id=?", (impl_id,)).fetchone()
    if not impl:
        return None
    impl = dict(impl)
    recs = [dict(r) for r in conn.execute(
        """SELECT r.id, r.title, r.lifecycle FROM recommendations r
           JOIN implementation_recs ir ON ir.recommendation_id = r.id
           WHERE ir.implementation_id=?""", (impl_id,)).fetchall()]
    impl["recommendations"] = recs
    if impl.get("worktree_path"):
        st = worktree_status(impl["worktree_path"])
        impl["worktree"] = st
    # synchronisation paresseuse : mission terminee + modifications presentes
    # => modifications_pretes (ou bloquee si la mission a echoue)
    if impl["status"] == "en_cours" and impl.get("run_id"):
        run = conn.execute("SELECT status FROM devin_runs WHERE run_id=?", (impl["run_id"],)).fetchone()
        if run and run[0] in ("completed", "done"):
            wt_st = impl.get("worktree") or {}
            has_changes = bool(wt_st.get("uncommitted_count"))
            new_status = "modifications_pretes" if has_changes else "en_cours"
            if has_changes:
                conn.execute("UPDATE implementations SET status=? WHERE id=?", (new_status, impl_id))
                _recs_lifecycle(conn, impl_id, "modifications_pretes", "mission_terminee",
                                "mission Devin terminee — diff disponible pour verification")
                conn.commit()
                impl["status"] = new_status
        elif run and run[0] in ("failed", "cancelled", "error"):
            conn.execute("UPDATE implementations SET status='bloquee' WHERE id=?", (impl_id,))
            _recs_lifecycle(conn, impl_id, "bloquee", "mission_echouee",
                            f"mission Devin terminee en statut {run[0]}")
            conn.commit()
            impl["status"] = "bloquee"
    return impl


def implementation_diff(conn: sqlite3.Connection, impl_id: int) -> dict:
    impl = conn.execute("SELECT worktree_path FROM implementations WHERE id=?", (impl_id,)).fetchone()
    if not impl or not impl["worktree_path"]:
        return {"ok": False, "error": "implementation ou worktree introuvable"}
    return worktree_diff(impl["worktree_path"])


def git_operation(conn: sqlite3.Connection, impl_id: int, operation: str,
                  message: str | None = None) -> dict:
    """Operations Git DETERMINISTES — executees uniquement sur autorisation explicite
    de l'utilisateur via l'interface. Jamais dans la copie personnelle."""
    impl = conn.execute("SELECT * FROM implementations WHERE id=?", (impl_id,)).fetchone()
    if not impl:
        return {"ok": False, "error": "implementation inconnue"}
    impl = dict(impl)
    wt = impl.get("worktree_path")
    if not wt:
        return {"ok": False, "error": "pas de worktree"}
    now = datetime.now(timezone.utc).isoformat()

    if operation == "commit":
        st = worktree_status(wt)
        if st.get("uncommitted_count", 0) == 0:
            return {"ok": False, "error": "aucune modification a commiter dans le worktree"}
        git(wt, ["add", "-A"])
        msg = message or f"seo: implementation #{impl_id} — {impl.get('notes', '')}\n\nProduit via Marketing Studio avec validation humaine."
        res = git(wt, ["commit", "-m", msg])
        if not res["ok"]:
            return {"ok": False, "error": res["stderr"][:400]}
        h = git(wt, ["rev-parse", "HEAD"])
        conn.execute("UPDATE implementations SET commit_hash=?, status='commit_effectue' WHERE id=?",
                     (h["stdout"], impl_id))
        conn.commit()
        _recs_lifecycle(conn, impl_id, "commit_effectue", "git",
                        f"commit {h['stdout'][:8]} autorise par l'utilisateur — copie personnelle non concernee")
        return {"ok": True, "commit": h["stdout"], "note": "commit effectue UNIQUEMENT dans la branche seo du worktree"}

    if operation == "push":
        if not impl.get("commit_hash"):
            return {"ok": False, "error": "aucun commit — commitez d'abord"}
        res = git(wt, ["push", "-u", "origin", impl["branch"]], timeout=120)
        if not res["ok"]:
            return {"ok": False, "error": res["stderr"][:500]}
        conn.execute("UPDATE implementations SET status='push_effectue' WHERE id=?", (impl_id,))
        conn.commit()
        _recs_lifecycle(conn, impl_id, "push_effectue", "git",
                        f"branche {impl['branch']} poussee sur origin — AUCUN deploiement n'est "
                        "declenche par une branche seo/* sur la plupart des configurations, "
                        "mais la fusion dans la branche principale en declenchera un")
        return {"ok": True, "note": "branche seo poussee — la fusion en production reste une decision separee"}

    if operation == "create-pr":
        gh = git(wt, ["--version"])  # git present ; verifier gh separement
        import shutil
        if not shutil.which("gh"):
            cfg = proj_settings.load_config(impl["project_id"]) or {}
            repo_url = (cfg.get("source") or {}).get("github_repo", "").replace(".git", "")
            return {
                "ok": False, "gh_missing": True,
                "manual_procedure": (
                    "GitHub CLI (gh) non installe. Procedure manuelle : "
                    f"1) ouvrir {repo_url}/pull/new/{impl['branch']} "
                    "2) creer la pull request vers la branche principale "
                    "3) la fusion est VOTRE decision — elle peut declencher le deploiement automatique"),
            }
        import subprocess
        proc = subprocess.run(
            ["gh", "pr", "create", "--fill", "--head", impl["branch"]],
            capture_output=True, text=True, cwd=wt, timeout=60,
            encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            return {"ok": False, "error": (proc.stderr or "")[:400]}
        url = (proc.stdout or "").strip()
        conn.execute("UPDATE implementations SET pr_url=? WHERE id=?", (url, impl_id))
        conn.commit()
        return {"ok": True, "pr_url": url,
                "note": "PR creee — NE la fusionnez que si vous acceptez le deploiement qui suivra"}

    return {"ok": False, "error": f"operation inconnue: {operation}"}


def _recs_lifecycle(conn, impl_id, status, event_type, evidence):
    for r in conn.execute(
            "SELECT recommendation_id FROM implementation_recs WHERE implementation_id=?",
            (impl_id,)).fetchall():
        set_lifecycle(conn, r["recommendation_id"], status, event_type, evidence, actor="utilisateur")


def confirm_production(conn: sqlite3.Connection, impl_id: int, deployed_at: str | None = None) -> dict:
    """L'utilisateur CONFIRME que la mise en production est reellement faite.
    Jamais automatique — un push n'est pas une preuve de production."""
    impl = conn.execute("SELECT * FROM implementations WHERE id=?", (impl_id,)).fetchone()
    if not impl:
        return {"ok": False, "error": "implementation inconnue"}
    impl = dict(impl)
    # garde-fou : impossible de confirmer une production sans code commité —
    # et avertissement explicite si la branche n'a meme pas ete poussee
    if impl["status"] not in ("commit_effectue", "push_effectue"):
        return {"ok": False,
                "error": f"confirmation impossible au statut '{impl['status']}' — le code doit au minimum etre commité dans la branche seo"}
    warning = None
    if impl["status"] == "commit_effectue":
        warning = ("attention : la branche n'a jamais ete poussee vers GitHub — la confirmation est "
                   "enregistree mais verifiez que le code est reellement en ligne par un autre canal")
    stamp = deployed_at or datetime.now(timezone.utc).date().isoformat()
    conn.execute("UPDATE implementations SET status='production_confirmee' WHERE id=?", (impl_id,))
    conn.commit()
    for r in conn.execute(
            "SELECT recommendation_id FROM implementation_recs WHERE implementation_id=?",
            (impl_id,)).fetchall():
        rid = r["recommendation_id"]
        set_lifecycle(conn, rid, "production_confirmee", "publication",
                      f"mise en production confirmee par l'utilisateur le {stamp}", actor="utilisateur")
        # alimente le suivi de performance : validation_status 'published' + date reelle
        conn.execute(
            "UPDATE recommendations SET validation_status='published', validated_at=? WHERE id=?",
            (stamp + "T00:00:00+00:00", rid))
    conn.commit()
    note = "production confirmee — la mesure avant/apres est activee dans la vue d'ensemble"
    if warning:
        note = note + " — " + warning
    return {"ok": True, "note": note}
