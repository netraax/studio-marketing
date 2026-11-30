"""Integration GitHub API — creation/suivi/fusion de PR depuis le studio.

Authentification : GITHUB_TOKEN env, sinon identifiants git stockes de
l'utilisateur (git credential fill) — en memoire uniquement, jamais logues
ni persistes. Aucune fusion sans autorisation explicite du backend.
"""
from __future__ import annotations

import json
import os
import subprocess
import urllib.request
import urllib.error

API = "https://api.github.com"


def get_token() -> str | None:
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        return tok.strip()
    try:
        p = subprocess.run(["git", "credential", "fill"],
                           input="protocol=https\nhost=github.com\n\n",
                           capture_output=True, text=True, timeout=10)
        for line in p.stdout.splitlines():
            if line.startswith("password="):
                return line[len("password="):].strip()
    except Exception:
        pass
    return None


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


def create_pr(repo: str, head: str, base: str, title: str, body: str) -> dict:
    """repo = 'owner/name'. Retourne {ok, number, url} ou {ok: False, error}."""
    status, d = _req("POST", f"/repos/{repo}/pulls",
                     {"title": title, "head": head, "base": base, "body": body})
    if status in (200, 201):
        return {"ok": True, "number": d["number"], "url": d["html_url"]}
    if status == 422:
        existing = find_open_pr(repo, head)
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
        "head_sha": d["head"]["sha"], "additions": d.get("additions"), "deletions": d.get("deletions"),
        "changed_files": d.get("changed_files"),
    }
    st2, checks = _req("GET", f"/repos/{repo}/commits/{d['head']['sha']}/check-runs")
    if st2 == 200 and isinstance(checks, dict):
        runs = checks.get("check_runs", [])
        out["checks"] = [{"name": c["name"], "status": c["status"], "conclusion": c.get("conclusion"),
                          "details_url": c.get("details_url")} for c in runs[:10]]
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
                                      "conclusion": cs.get("conclusion"), "details_url": None})
                known.add(sig)

    # synthese des controles : success | pending | failure | none
    # les integrations en file "queued" qui ne demarrent jamais (Netlify/Cursor dormants
    # observes sur ce repo) ne doivent pas bloquer — seuls les controles actifs ou termines comptent
    active = [c for c in out["checks"] if c.get("status") != "queued"]
    conclusions = [c.get("conclusion") for c in active]
    statuses = [c.get("status") for c in active]
    if not active:
        out["checks_state"] = "none" if not out["checks"] else "success"
    elif any(c in ("failure", "cancelled", "timed_out", "action_required") for c in conclusions):
        out["checks_state"] = "failure"
    elif any(s == "in_progress" for s in statuses):
        out["checks_state"] = "pending"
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


def merge_pr(repo: str, number: int) -> dict:
    """Fusion REELLE dans master — appelee uniquement sur autorisation explicite.
    Garde-fou : la fusion est refusee si un controle a echoue ou n'est pas termine
    (build Vercel notamment). Fusionner un build casse casserait la production."""
    st = pr_status(repo, number)
    if st.get("ok"):
        state = st.get("checks_state")
        if state == "failure":
            failed = [c["name"] for c in st.get("checks", []) if c.get("conclusion") in ("failure", "cancelled", "timed_out", "action_required")]
            return {"ok": False, "blocked": True,
                    "error": "fusion bloquee — controle(s) en echec : " + ", ".join(failed) +
                             ". Corrigez d'abord le probleme (demandez une correction a Devin si necessaire)."}
        if state == "pending":
            running = [c["name"] for c in st.get("checks", []) if c.get("status") != "completed"]
            return {"ok": False, "blocked": True,
                    "error": "fusion bloquee — controle(s) pas encore termines : " + ", ".join(running) +
                             ". Attendez la fin du build puis actualisez le statut."}
    status, d = _req("PUT", f"/repos/{repo}/pulls/{number}/merge", {"merge_method": "squash"})
    if status == 200:
        return {"ok": True, "merged": True, "sha": d.get("sha")}
    return {"ok": False, "error": (d.get("message") if isinstance(d, dict) else None) or f"http {status}"}


def find_open_pr(repo: str, head: str) -> dict | None:
    owner = repo.split("/")[0]
    st, prs = _req("GET", f"/repos/{repo}/pulls?head={owner}:{head}&state=all&per_page=5")
    if st == 200 and isinstance(prs, list) and prs:
        pr = prs[0]
        return {"number": pr["number"], "state": pr["state"], "merged": bool(pr.get("merged_at")), "url": pr["html_url"]}
    return None
