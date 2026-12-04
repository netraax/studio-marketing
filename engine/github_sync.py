"""Integration GitHub API — creation/suivi/fusion de PR depuis le studio.

Authentification : GITHUB_TOKEN env, sinon identifiants git stockes de
l'utilisateur (git credential fill) — en memoire uniquement, jamais logues
ni persistes. Aucune fusion sans autorisation explicite du backend.
"""
from __future__ import annotations

import json
import os
import urllib.request
import urllib.error

API = "https://api.github.com"


def get_token() -> str | None:
    """Delegation a git_auth : single-flight, cache memoire, insensible au
    blocage par petits-fils — l'ancienne version avec capture_output pouvait
    rester figee indefiniment si GCM ouvrait une popup."""
    from engine.git_auth import get_stored_token
    return get_stored_token()


def _req(method: str, path: str, data: dict | None = None, token: str | None = None) -> tuple[int, dict | list]:
    tok = token or get_token()
    if not tok:
        return (0, {"error": "aucun identifiant GitHub disponible — poussez une fois depuis git ou definissez GITHUB_TOKEN"})
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(API + path, data=body, method=method, headers={
        "Authorization": f"Bearer {tok}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "marketing-studio",
    })
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            raw = r.read() or b"{}"
            return (r.status, json.loads(raw))
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read() or b"{}")
        except Exception:
            payload = {}
        return (e.code, payload)
    except Exception as e:
        return (0, {"error": str(e)[:200]})


def create_pr(repo: str, head: str, base: str, title: str, body: str, *, expected_sha: str | None = None) -> dict:
    """repo = 'owner/name'. Retourne {ok, number, url} ou {ok: False, error}."""
    from urllib.parse import quote
    if not expected_sha:
        return {"ok": False, "error": "commit autorise manquant"}
    status, remote = _req("GET", f"/repos/{repo}/git/ref/heads/{quote(head, safe='/')}")
    if status != 200 or not isinstance(remote, dict) or (remote.get("object") or {}).get("sha") != expected_sha:
        return {"ok": False, "error": "branche distante differente du commit autorise"}
    status, d = _req("POST", f"/repos/{repo}/pulls",
                     {"title": title, "head": head, "base": base, "body": body})
    if status in (200, 201):
        check = {"ok": True, "head_ref": d["head"].get("ref"), "base_ref": d["base"].get("ref"),
                 "head_sha": d["head"].get("sha"), "head_repo": (d["head"].get("repo") or {}).get("full_name"),
                 "base_repo": (d["base"].get("repo") or {}).get("full_name")}
        if not pr_matches(check, repo, head, base, expected_sha):
            return {"ok": False, "error": "PR creee mais cible non conforme — controle manuel requis", "url": d.get("html_url")}
        return {"ok": True, "number": d["number"], "url": d["html_url"]}
    if status == 422:
        existing = find_open_pr(repo, head, base=base, expected_sha=expected_sha)
        if existing:
            return {"ok": True, "number": existing["number"], "url": existing["url"], "already": True}
        errs = d.get("errors") or [{}]
        return {"ok": False, "error": errs[0].get("message", "PR refusee (422)")}
    return {"ok": False, "error": d.get("message") or d.get("error") or f"http {status}"}


def pr_status(repo: str, number: int) -> dict:
    status, d = _req("GET", f"/repos/{repo}/pulls/{number}")
    if status != 200 or not isinstance(d, dict):
        return {"ok": False, "error": (d.get("message") if isinstance(d, dict) else None) or f"http {status}"}
    out = {
        "ok": True, "number": number, "state": d["state"], "merged": bool(d.get("merged")),
        "mergeable": d.get("mergeable"), "title": d["title"], "url": d["html_url"],
        "head_sha": d["head"]["sha"], "head_ref": d["head"].get("ref"),
        "base_ref": d["base"].get("ref"),
        "head_repo": (d["head"].get("repo") or {}).get("full_name"),
        "base_repo": (d["base"].get("repo") or {}).get("full_name"),
        "additions": d.get("additions"), "deletions": d.get("deletions"),
        "changed_files": d.get("changed_files"),
    }
    st2, checks = _req("GET", f"/repos/{repo}/commits/{d['head']['sha']}/check-runs")
    if st2 == 200 and isinstance(checks, dict):
        runs = checks.get("check_runs", [])
        out["checks"] = [{"name": c["name"], "status": c["status"], "conclusion": c.get("conclusion"),
                          "details_url": c.get("details_url"), "updated_at": c.get("updated_at")} for c in runs[:10]]
    else:
        out["checks"] = []

    # les check-suites portent le vrai statut de build des integrations (Vercel notamment) —
    # les check-runs ne montrent parfois que des utilitaires (ex: "Vercel Preview Comments")
    st2b, suites = _req("GET", f"/repos/{repo}/commits/{d['head']['sha']}/check-suites")
    if st2b == 200 and isinstance(suites, dict):
        known = {(c["name"], c["status"]) for c in out["checks"]}
        for cs in suites.get("check_suites", [])[:8]:
            app_name = (cs.get("app") or {}).get("name") or "inconnu"
            sig = (app_name, cs.get("status"))
            if sig not in known:
                out["checks"].append({"name": app_name, "status": cs.get("status"),
                                      "conclusion": cs.get("conclusion"), "details_url": None,
                                      "updated_at": cs.get("updated_at"),
                                      "runs_count": cs.get("latest_check_runs_count")})
                known.add(sig)

    # synthese des controles : success | pending | failure | none
    # les integrations en file "queued" qui ne demarrent jamais (Netlify/Cursor dormants
    # observes sur certains repos) ne doivent pas bloquer : un check sans activite depuis
    # plus de 15 minutes est considere dormant et exclu de la synthese — il reste visible
    # dans la liste pour transparence
    from datetime import datetime as _dt, timezone as _tz
    now = _dt.now(_tz.utc)

    def _dormant(c):
        if c.get("status") not in ("queued", "waiting"):
            return False
        ts = c.get("updated_at")
        if not ts:
            return True
        try:
            age = (now - _dt.fromisoformat(ts.replace("Z", "+00:00"))).total_seconds()
        except ValueError:
            return True
        if age > 900:
            return True
        # preuve deterministe de dormance : une integration active cree son check-run
        # en quelques secondes. Zero run apres 3 minutes en file = l'app ne traitera
        # jamais ce check (integrations installees mais inactives sur le repo)
        return c.get("runs_count") == 0 and age > 180

    for c in out["checks"]:
        if _dormant(c):
            c["dormant"] = True
    active = [c for c in out["checks"] if not c.get("dormant")]
    conclusions = [c.get("conclusion") for c in active]
    statuses = [c.get("status") for c in active]
    if st2 != 200 or st2b != 200:
        out["checks_state"] = "none"
    elif not active:
        out["checks_state"] = "none"
    elif any(c in ("failure", "cancelled", "timed_out", "action_required") for c in conclusions):
        out["checks_state"] = "failure"
    elif any(s != "completed" for s in statuses):
        out["checks_state"] = "pending"
    elif any(c not in ("success", "neutral", "skipped") for c in conclusions):
        out["checks_state"] = "failure"
    else:
        out["checks_state"] = "success"

    # lien de preview : les deployments GitHub (Vercel publie environment_url)
    st3, deps = _req("GET", f"/repos/{repo}/deployments?sha={d['head']['sha']}&per_page=5")
    preview_url = None
    if st3 == 200 and isinstance(deps, list):
        for dep in deps:
            st4, stats = _req("GET", f"/repos/{repo}/deployments/{dep['id']}/statuses?per_page=5")
            if st4 == 200 and isinstance(stats, list):
                for ds in stats:
                    if ds.get("state") == "success" and ds.get("environment_url"):
                        preview_url = ds["environment_url"]
                        break
            if preview_url:
                break
    # repli : details_url d'un check Vercel pointant vers le deploiement
    if not preview_url:
        for c in out["checks"]:
            du = c.get("details_url") or ""
            if "vercel.app" in du:
                preview_url = du
                break
    out["preview_url"] = preview_url
    return out


def merge_pr(repo: str, number: int, *, head: str, base: str, expected_sha: str) -> dict:
    """Fusion REELLE dans master — appelee uniquement sur autorisation explicite.
    Garde-fou : la fusion est refusee si un controle a echoue ou n'est pas termine
    (build Vercel notamment). Fusionner un build casse casserait la production."""
    st = pr_status(repo, number)
    if not pr_matches(st, repo, head, base, expected_sha):
        return {"ok": False, "blocked": True, "error": "identite PR ou commit non confirme"}
    if st.get("ok"):
        state = st.get("checks_state")
        if st.get("state") != "open":
            return {"ok": False, "blocked": True, "error": "la PR n'est plus ouverte (etat : " + str(st.get("state")) + ")"}
        if st.get("mergeable") is None:
            return {"ok": False, "blocked": True, "error": "GitHub n'a pas encore calcule la fusionnabilite — actualisez le statut dans quelques secondes"}
        if st.get("mergeable") is not True:
            return {"ok": False, "blocked": True, "error": "conflits avec " + base + " — la branche seo doit etre mise a jour : reprenez la mission pour fusionner " + base + " dedans et resoudre les conflits, puis repoussez"}
        if state == "failure":
            failed = [c["name"] for c in st.get("checks", []) if c.get("conclusion") in ("failure", "cancelled", "timed_out", "action_required")]
            return {"ok": False, "blocked": True,
                    "error": "fusion bloquee — controle(s) en echec : " + ", ".join(failed) +
                             ". Corrigez d'abord le probleme (demandez une correction a Devin si necessaire)."}
        if state == "pending":
            running = [c["name"] for c in st.get("checks", []) if c.get("status") != "completed" and not c.get("dormant")]
            if not running:
                running = [c["name"] for c in st.get("checks", []) if c.get("status") != "completed"]
            return {"ok": False, "blocked": True,
                    "error": "fusion bloquee — controle(s) pas encore termines : " + ", ".join(running) +
                             ". Attendez la fin du build puis actualisez le statut."}
        if state != "success":
            return {"ok": False, "blocked": True, "error": "controles non confirmes (etat : " + str(state) + ")"}
    status, d = _req("PUT", f"/repos/{repo}/pulls/{number}/merge", {"merge_method": "squash", "sha": expected_sha})
    if status == 200:
        return {"ok": True, "merged": True, "sha": d.get("sha")}
    return {"ok": False, "error": (d.get("message") if isinstance(d, dict) else None) or f"http {status}"}


def pr_matches(st: dict, repo: str, head: str, base: str, expected_sha: str | None) -> bool:
    return bool(st.get("ok") and expected_sha and st.get("head_sha") == expected_sha
                and st.get("head_ref") == head and st.get("base_ref") == base
                and (st.get("head_repo") or "").lower() == repo.lower()
                and (st.get("base_repo") or "").lower() == repo.lower())


def find_open_pr(repo: str, head: str, *, base: str, expected_sha: str | None) -> dict | None:
    from urllib.parse import urlencode
    owner = repo.split("/")[0]
    query = urlencode({"head": f"{owner}:{head}", "base": base, "state": "all", "per_page": 50})
    st, prs = _req("GET", f"/repos/{repo}/pulls?{query}")
    if st == 200 and isinstance(prs, list):
        for pr in prs:
            candidate = {"ok": True, "head_ref": pr["head"].get("ref"), "base_ref": pr["base"].get("ref"),
                         "head_sha": pr["head"].get("sha"),
                         "head_repo": (pr["head"].get("repo") or {}).get("full_name"),
                         "base_repo": (pr["base"].get("repo") or {}).get("full_name")}
            if pr_matches(candidate, repo, head, base, expected_sha):
                return {"number": pr["number"], "state": pr["state"], "merged": bool(pr.get("merged_at")), "url": pr["html_url"]}
    return None
