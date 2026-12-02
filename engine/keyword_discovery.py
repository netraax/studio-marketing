"""Découverte Keyword Planner: observations de marché, pas des positions GSC.

Réutilise la table opportunities; aucune migration, aucun enregistrement fixture.
Les candidats sont à qualifier avant de devenir des recommandations.
"""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from datetime import datetime, timezone
from urllib.parse import urlsplit

from adapters.claude_seo.scripts import keyword_planner
from engine.db import get_connection, upsert_project
from engine.missions import load_project_config

TYPE = "keyword_discovery"


def normalize(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def project_config(project_id: str) -> dict:
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", project_id):
        raise ValueError("identifiant projet invalide")
    config = load_project_config(project_id)
    if not config or config.get("project_id") != project_id:
        raise ValueError("projet inconnu")
    return config


def discovery_status(config: dict) -> dict:
    settings = config.get("keyword_discovery") or {}
    if not settings.get("enabled"):
        return {"available": False, "reason": "découverte non activée pour ce projet"}
    seeds = settings.get("seeds")
    if not isinstance(seeds, list) or not 1 <= len(seeds) <= 10 or any(
        not isinstance(s, str) or not s.strip() or len(s) > 80 for s in seeds
    ):
        return {"available": False, "reason": "configurer 1 à 10 expressions métier"}
    for key in ("language_id", "location_id"):
        if not re.fullmatch(r"[0-9]{1,10}", str(settings.get(key, ""))):
            return {"available": False, "reason": f"configurer {key} pour le marché ciblé"}
    from engine.ads.google_api import configured_customer_id, normalize_customer_id
    try:
        account = normalize_customer_id(settings.get("customer_id")) or configured_customer_id(config)
    except ValueError:
        return {"available": False, "reason": "compte Keyword Planner invalide"}
    if not account:
        return {"available": False, "reason": "compte Keyword Planner explicite requis"}
    return keyword_planner.configuration_status()


def store_ideas(conn, config: dict, ideas: list[dict]) -> dict:
    """Ne stocke que des candidats avec volume disponible, au plus dix par collecte.

    Une chaîne vide (pas NULL) pour page_url assure l'unicité SQLite des candidats
    sans page cible; la page qualifiée est conservée dans les preuves.
    """
    project_id = config["project_id"]
    settings = config["keyword_discovery"]
    known = set()
    for dimensions, keys in conn.execute(
        "SELECT DISTINCT dimensions, dimension_keys FROM gsc_stats "
        "WHERE project_id=? AND data_nature='real' AND dimensions IN ('query,page','query','date,query')",
        (project_id,),
    ):
        parts = keys.split("|")
        idx = 1 if dimensions == "date,query" else 0
        if len(parts) > idx:
            known.add(normalize(parts[idx]))
    ranked = {}
    for item in ideas:
        text = item.get("keyword")
        volume = item.get("avg_monthly_searches")
        if not isinstance(text, str) or type(volume) is not int or volume <= 0:
            continue
        query = normalize(text)
        if not query or len(query) > 200 or query in known:
            continue
        ranked[query] = max(volume, ranked.get(query, 0))
    candidates = sorted(ranked.items(), key=lambda pair: (-pair[1], pair[0]))[:10]
    now = datetime.now(timezone.utc).isoformat()
    created = updated = 0
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        for query, volume in candidates:
            old = conn.execute(
                "SELECT id, evidence_json FROM opportunities WHERE project_id=? AND type=? AND query=? AND page_url=''",
                (project_id, TYPE, query),
            ).fetchone()
            evidence = json.loads(old[1] or "{}") if old else {}
            language_id = str(settings["language_id"])
            location_id = str(settings["location_id"])
            if old and evidence.get("source") == "google_keyword_planner" and (
                evidence.get("language_id"), evidence.get("location_id")
            ) != (language_id, location_id) and evidence.get("collected_at"):
                history = evidence.get("market_observations")
                if not isinstance(history, list):
                    history = []
                snapshot = {
                    "avg_monthly_searches": evidence.get("avg_monthly_searches"),
                    "collected_at": evidence.get("collected_at"),
                    "language_id": evidence.get("language_id"),
                    "location_id": evidence.get("location_id"),
                    "seeds": list(evidence.get("seeds") or []),
                }
                if snapshot not in history:
                    history.append(snapshot)
                evidence["market_observations"] = history
            evidence.update({
                "source": "google_keyword_planner", "data_nature": "real",
                "avg_monthly_searches": volume, "collected_at": now,
                "language_id": language_id,
                "location_id": location_id,
                "seeds": settings["seeds"],
                "note": "Estimation de demande Google Ads, ni impressions du site, ni difficulté SEO.",
            })
            payload = json.dumps(evidence, ensure_ascii=False)
            if old:
                conn.execute("UPDATE opportunities SET evidence_json=?, detected_at=? WHERE id=?",
                             (payload, now, old[0]))
                updated += 1
            else:
                conn.execute(
                    "INSERT INTO opportunities (project_id, detected_at, query, page_url, type, "
                    "score, confidence, evidence_json, status) VALUES (?, ?, ?, '', ?, 0, 'à qualifier', ?, 'proposed')",
                    (project_id, now, query, TYPE, payload),
                )
                created += 1
    return {"created": created, "updated": updated, "candidates": len(candidates)}


def run_discovery(project_id: str) -> dict:
    config = project_config(project_id)
    status = discovery_status(config)
    if not status["available"]:
        return {"status": "blocked", "reason": status["reason"], "created": 0}
    s = config["keyword_discovery"]
    from engine.ads.google_api import configured_customer_id, normalize_customer_id
    account = normalize_customer_id(s.get("customer_id")) or configured_customer_id(config)
    if not account:
        return {"status": "blocked", "reason": "compte Keyword Planner explicite requis", "created": 0}
    result = keyword_planner.generate_keyword_ideas(
        s["seeds"], str(s["language_id"]), str(s["location_id"]), customer_id=account)
    if result["status"] != "completed":
        return {"status": result["status"], "reason": result["reason"], "created": 0}
    conn = get_connection()
    try:
        upsert_project(conn, config)
        return {"status": "completed", "source": "google_keyword_planner",
                "received": len(result["ideas"]), **store_ideas(conn, config, result["ideas"])}
    finally:
        conn.close()


def qualify(conn, config: dict, opp_id: int, action: str, intent: str,
            note: str, sources: list[str], page: str = "") -> None:
    """Qualification proposée par Devin; la recommandation reste à valider."""
    if action not in ("new_article", "edit_page") or intent not in (
        "commercial", "informational", "transactional", "navigational"
    ):
        raise ValueError("action ou intention invalide")
    if len(note.strip()) < 30 or not sources or any(
        urlsplit(s).scheme not in ("http", "https") or not urlsplit(s).hostname for s in sources
    ):
        raise ValueError("justification et sources SERP/contenu nécessaires")
    if action == "edit_page":
        host = (urlsplit(config["site_url"]).hostname or "").removeprefix("www.")
        target = urlsplit(page)
        if target.scheme not in ("http", "https") or (target.hostname or "").removeprefix("www.") != host:
            raise ValueError("page cible du projet requise pour une optimisation")
    elif page:
        raise ValueError("un nouvel article ne doit pas indiquer de page existante")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT evidence_json FROM opportunities WHERE id=? AND project_id=? AND type=? AND status='proposed'",
            (opp_id, config["project_id"], TYPE),
        ).fetchone()
        if not row:
            raise ValueError("candidat proposé introuvable dans ce projet")
        evidence = json.loads(row[0])
        evidence["qualification"] = {
            "action": action, "intent": intent, "note": note.strip(), "sources": sources,
            "page_url": page, "qualified_at": datetime.now(timezone.utc).isoformat(),
        }
        conn.execute("UPDATE opportunities SET intent=?, confidence='à valider', evidence_json=? WHERE id=?",
                     (intent, json.dumps(evidence, ensure_ascii=False), opp_id))


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["status", "discover", "qualify"])
    p.add_argument("project_id")
    p.add_argument("--id", type=int)
    p.add_argument("--action", choices=["new_article", "edit_page"])
    p.add_argument("--intent")
    p.add_argument("--note", default="")
    p.add_argument("--source", action="append", default=[])
    p.add_argument("--page", default="")
    args = p.parse_args()
    try:
        config = project_config(args.project_id)
        if args.command == "status":
            result = discovery_status(config)
        elif args.command == "discover":
            result = run_discovery(args.project_id)
        else:
            conn = get_connection()
            try:
                qualify(conn, config, args.id, args.action, args.intent,
                        args.note, args.source, args.page)
            finally:
                conn.close()
            result = {"status": "completed", "id": args.id}
        print(json.dumps(result, ensure_ascii=False))
        return 1 if result.get("status") in ("error", "blocked") else 0
    except ValueError as exc:
        print(json.dumps({"status": "error", "reason": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
