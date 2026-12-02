"""Connecteur Google Search Console du Marketing Studio.

Enveloppe les scripts portes claude-seo (adapters/claude_seo/scripts/) avec :
- detection du tier de credentials AVANT tout appel (jamais de pretendue connexion)
- mode fixture explicite pour developpement sans credentials (donnees MARQUEES fixture)
- retry/backoff sur erreurs transitoires (429/5xx) — manque identifie dans mcp-gsc
- pagination geree par gsc_query.py (borne MAX_TOTAL_ROWS upstream)
- totaux site via requete sans dimension (contourne l'anonymisation des requetes rares)

REGLES (mission section 9) :
- lecture seule uniquement (webmasters.readonly — portee par les scripts upstream)
- aucun test reel pretendu tant que la connexion reelle n'a pas ete executee
- les fixtures ne sont jamais melangees aux donnees reelles (data_nature partout)
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENV_PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
SCRIPTS = ROOT / "adapters" / "claude_seo" / "scripts"
FIXTURES = ROOT / "tests" / "fixtures"

MAX_RETRIES = 3
BACKOFF_BASE_SECONDS = 2.0


def _python() -> str:
    if VENV_PYTHON.exists():
        return str(VENV_PYTHON)
    return sys.executable


def run_adapter_script(script: str, args: list[str], timeout: int = 120) -> dict:
    """Execute un script de l'adaptateur. Retourne {ok, stdout, stderr, json?, error?}.

    Ne leve jamais d'exception : les erreurs sont retournees pour propagation
    structuree dans les enveloppes de mission.
    """
    cmd = [_python(), str(SCRIPTS / script)] + args
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            kw = {}
            if hasattr(subprocess, "CREATE_NO_WINDOW"):
                kw["creationflags"] = subprocess.CREATE_NO_WINDOW
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout,
                encoding="utf-8", errors="replace", cwd=str(ROOT), **kw,
            )
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": f"timeout apres {timeout}s", "stdout": "", "stderr": ""}
        except OSError as exc:
            return {"ok": False, "error": f"echec execution: {exc}", "stdout": "", "stderr": ""}

        stderr = proc.stderr or ""
        transient = any(marker in stderr.lower() for marker in
                        ("429", "rate limit", "500", "502", "503", "quota"))
        if proc.returncode != 0 and transient and attempt < MAX_RETRIES:
            time.sleep(BACKOFF_BASE_SECONDS ** attempt)
            continue

        out = {"ok": proc.returncode == 0, "stdout": proc.stdout, "stderr": stderr,
               "returncode": proc.returncode}
        try:
            out["json"] = json.loads(proc.stdout)
        except (json.JSONDecodeError, ValueError):
            out["json"] = None
        if not out["ok"]:
            out["error"] = (stderr.strip() or proc.stdout.strip() or f"code {proc.returncode}")[:500]
        return out
    return {"ok": False, "error": "epuise les tentatives", "stdout": "", "stderr": ""}


def check_credentials() -> dict:
    """Verifie le tier de credentials Google. NE CONNECTE RIEN — simple detection.

    Retourne {tier, available: {gsc: bool, psi: bool}, detail}.
    """
    result = run_adapter_script("google_auth.py", ["--check", "--json"], timeout=30)
    if not result["ok"] or not result["json"]:
        return {"tier": -1, "available": {"gsc": False, "psi": False},
                "detail": "impossible de verifier les credentials", "raw_error": result.get("error")}
    data = result["json"]
    tier_info = data.get("tier", {})
    tier = tier_info.get("tier", -1) if isinstance(tier_info, dict) else -1
    services = data.get("services", {})
    gsc_ok = tier >= 1
    psi_ok = tier >= 0
    for name in ("gsc", "psi"):
        svc = services.get(name, {})
        if isinstance(svc, dict) and svc.get("status") not in (None, "missing"):
            pass  # detection fine laissee au tier — plus fiable
    return {"tier": tier, "available": {"gsc": gsc_ok, "psi": psi_ok},
            "detail": tier_info.get("description", "") if isinstance(tier_info, dict) else str(tier_info)}


def load_fixture(name: str) -> dict | None:
    path = FIXTURES / name
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def collect_search_analytics(property_url: str, days: int = 28,
                             dimensions: str = "query,page",
                             allow_fixture: bool = True) -> dict:
    """Collecte les statistiques Search Analytics.

    Retourne un dict structure :
    {
      "data_nature": "real" | "fixture" | "error" | "missing",
      "rows": [...], "totals": {...} | None,
      "period": {"start": ..., "end": ..., "days": n},
      "errors": [...], "warnings": [...],
      "credential_tier": int
    }

    Comportement :
    - si credentials reelles disponibles : appel API reel (data_nature=real)
    - sinon si allow_fixture et fixture disponible : data_nature=fixture (MARQUE)
    - sinon : data_nature=error avec explication — JAMAIS de fausse donnee
    """
    creds = check_credentials()
    out = {"data_nature": "missing", "rows": [], "totals": None,
           "period": {"days": days}, "errors": [], "warnings": [],
           "credential_tier": creds["tier"]}

    if creds["available"]["gsc"]:
        args = ["--property", property_url, "--days", str(days), "--json"]
        if dimensions:
            args += ["--dimensions", dimensions]
        result = run_adapter_script("gsc_query.py", args, timeout=180)
        if result["ok"] and result["json"]:
            payload = result["json"]
            if not isinstance(payload, dict) or payload.get("error") or payload.get("errors"):
                out["data_nature"] = "error"
                out["errors"].append(str(payload.get("error") or payload.get("errors") or "Réponse GSC invalide")[:500] if isinstance(payload, dict) else "Réponse GSC invalide")
                return out
            if not isinstance(payload.get("rows", payload.get("data")), list):
                out["data_nature"] = "error"
                out["errors"].append("Réponse GSC sans liste de lignes")
                return out
            out["data_nature"] = "real"
            out["rows"] = payload.get("rows", payload.get("data", []))
            out["totals"] = payload.get("totals")
            out["period"].update(payload.get("period") or payload.get("date_range") or {})
            if payload.get("warnings"):
                out["warnings"] += payload["warnings"]
        else:
            out["data_nature"] = "error"
            out["errors"].append(f"gsc_query a echoue: {result.get('error', 'inconnu')}")
        return out

    # Pas de credentials — fixture explicite ou erreur honnete
    out["warnings"].append(
        f"credentials Google absents (tier {creds['tier']}) — pas de donnee reelle GSC")
    if allow_fixture:
        fixture = load_fixture(f"gsc_{days}d_fixture.json") or load_fixture("gsc_28d_fixture.json")
        if fixture:
            out["data_nature"] = "fixture"
            out["rows"] = fixture.get("rows", [])
            out["totals"] = fixture.get("totals")
            out["period"].update(fixture.get("period", {}))
            out["warnings"].append("FIXTURE — donnees de test, NE PAS utiliser pour des decisions reelles")
            return out
    out["data_nature"] = "error"
    out["errors"].append("aucune donnee disponible: pas de credentials et pas de fixture")
    return out


def detect_cannibalization(rows: list[dict]) -> list[dict]:
    """Detecte la cannibalisation : plusieurs pages se partagent une meme requete.

    Recette adaptee de mcp-gsc/skills/cannibalization-check (MIT) :
    dimensions query,page + regroupement par requete.
    Retourne les requetes avec leurs pages concurrentes.
    """
    by_query: dict[str, list[dict]] = {}
    for row in rows:
        keys = row.get("keys") or []
        if len(keys) >= 2:
            by_query.setdefault(keys[0], []).append(
                {"page": keys[1], "clicks": row.get("clicks", 0),
                 "impressions": row.get("impressions", 0),
                 "position": row.get("position")})
    findings = []
    for query, pages in by_query.items():
        if len(pages) > 1:
            pages.sort(key=lambda p: -(p["impressions"] or 0))
            findings.append({"query": query, "pages": pages, "page_count": len(pages),
                             "total_impressions": sum(p["impressions"] or 0 for p in pages)})
    findings.sort(key=lambda f: -f["total_impressions"])
    return findings


if __name__ == "__main__":
    creds = check_credentials()
    print(f"credential tier: {creds['tier']} — gsc: {creds['available']['gsc']}, psi: {creds['available']['psi']}")
    print(f"detail: {creds['detail']}")
