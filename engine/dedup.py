"""Deduplication des recommandations — mecanisme documente.

Signature = type d'action + jetons significatifs normalises du titre.
Deux recommandations sont des doublons si meme action_type et similarite
de Jaccard >= SEUIL sur les jetons significatifs. En dessous de ce seuil,
on ne fusionne pas — un faux doublon coute plus cher qu'un doublon manque.

Cycle de vie respecte : la fusion conserve le statut le plus avance et
l'historique complet des evenements (jamais de perte d'information).
"""
from __future__ import annotations

import re
import sqlite3
import unicodedata
from datetime import datetime, timezone

from engine.db import set_lifecycle

SEUIL_RECOUVREMENT = 0.5

STOPWORDS = {
    "le", "la", "les", "de", "des", "du", "un", "une", "et", "ou", "a", "au", "aux",
    "en", "sur", "pour", "par", "avec", "dans", "plus", "tout", "toutes", "tous",
    "creer", "ajouter", "implementer", "corriger", "optimiser", "etoffer", "evaluer",
    "page", "pages", "guide", "article", "brief", "xml", "org", "l", "d", "s",
}


def normalize(text: str) -> set[str]:
    """Jetons significatifs normalises : minuscules, sans accents, sans stopwords."""
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    tokens = re.findall(r"[a-z0-9]+", text)
    return {t for t in tokens if t not in STOPWORDS and len(t) > 2}


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def recouvrement(a: set, b: set) -> float:
    """Coefficient de recouvrement : intersection / taille du plus petit ensemble.
    Adapte aux titres de longueurs inegales — une version enrichie d'un meme
    probleme reste un doublon meme si elle ajoute des details."""
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


# ordre d'avancement du cycle de vie — le plus avance survit a la fusion
LIFECYCLE_RANK = {
    "en_attente": 0, "approuvee": 1, "en_cours": 2, "correction_demandee": 2,
    "modifications_pretes": 3, "tests_valides": 4, "commit_effectue": 5,
    "push_effectue": 6, "production_confirmee": 7, "mesure_en_cours": 8,
    "terminee": 9, "bloquee": 1, "rejetee": 0, "fusionnee": -1,
}

PRIORITY_RANK = {"haute": 3, "moyenne": 2, "basse": 1, None: 0}


def find_clusters(rows: list[dict]) -> list[list[dict]]:
    """Groupe les recommandations en clusters de doublons (union-find simple)."""
    n = len(rows)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        parent[find(i)] = find(j)

    sigs = [normalize(r["title"]) for r in rows]
    for i in range(n):
        for j in range(i + 1, n):
            if rows[i]["action_type"] != rows[j]["action_type"]:
                continue
            if recouvrement(sigs[i], sigs[j]) >= SEUIL_RECOUVREMENT:
                union(i, j)
    clusters: dict = {}
    for i in range(n):
        clusters.setdefault(find(i), []).append(rows[i])
    return [c for c in clusters.values() if len(c) > 1]


def merge_cluster(conn: sqlite3.Connection, cluster: list[dict],
                  actor: str = "moteur") -> dict:
    """Fusionne un cluster : le survivant est le plus avance dans le cycle de vie
    (a egalite : le plus ancien). Les autres passent a 'fusionnee' avec evenement.
    Preuves et details conserves par concatenation horodatee."""
    keeper = max(cluster, key=lambda r: (
        LIFECYCLE_RANK.get(r.get("lifecycle") or "en_attente", 0), -r["id"]))
    merged = [r for r in cluster if r["id"] != keeper["id"]]
    now = datetime.now(timezone.utc).isoformat()

    # priorite conservee = la plus haute du cluster
    best_prio = max((r.get("priority") for r in cluster), key=lambda p: PRIORITY_RANK.get(p, 0))
    additions = []
    for r in merged:
        detail = (r.get("detail") or "").strip()
        if detail and detail not in (keeper.get("detail") or ""):
            additions.append(f"[fusion #{r['id']} — {r['created_at'][:10]}] {detail}")
    new_detail = keeper.get("detail") or ""
    if additions:
        new_detail = (new_detail + "\n\n" + "\n\n".join(additions)).strip()

    conn.execute(
        "UPDATE recommendations SET detail=?, priority=? WHERE id=?",
        (new_detail, best_prio, keeper["id"]))
    conn.execute(
        """INSERT INTO recommendation_events
           (recommendation_id, occurred_at, event_type, status_from, status_to, evidence, actor)
           VALUES (?, ?, 'dedup', ?, ?, ?, ?)""",
        (keeper["id"], now, keeper.get("lifecycle"), keeper.get("lifecycle"),
         f"fusion des doublons {sorted(r['id'] for r in merged)} — preuves conservees", actor))

    for r in merged:
        if (r.get("lifecycle") or "en_attente") != "fusionnee":
            set_lifecycle(conn, r["id"], "fusionnee", "dedup",
                          evidence=f"fusionnee dans #{keeper['id']} — doublon de « {keeper['title']} »",
                          actor=actor)
        # les evenements de l'absorbee restent en base — historique conserve integralement
    conn.commit()
    return {"keeper": keeper["id"], "merged": sorted(r["id"] for r in merged)}


def cleanup_duplicates(conn: sqlite3.Connection, project_id: str) -> dict:
    """Nettoie les doublons actifs d'un projet. Ne touche jamais aux rejetees/fusionnees."""
    rows = [dict(r) for r in conn.execute(
        """SELECT id, title, detail, action_type, priority, lifecycle, validation_status, created_at
           FROM recommendations WHERE project_id=?
           AND COALESCE(lifecycle, 'en_attente') NOT IN ('fusionnee', 'rejetee')
           ORDER BY id""", (project_id,)).fetchall()]
    clusters = find_clusters(rows)
    results = [merge_cluster(conn, c) for c in clusters]
    return {"clusters_found": len(clusters), "merges": results}


def upsert_recommendation(conn: sqlite3.Connection, project_id: str, title: str,
                          action_type: str, detail: str = "", priority: str = "moyenne",
                          opportunity_id: int | None = None, mission_id: str | None = None,
                          evidence: str | None = None) -> dict:
    """Creation dedup-aware : si une recommandation equivalente active existe,
    elle est ACTUALISEE (nouvelles preuves, priorite reevaluee) plutôt que dupliquee.
    Son statut actuel est respecte — jamais reinitialise."""
    # recherche tous types confondus : un meme probleme peut etre formule avec
    # des action_type differents selon les missions — la signature du titre est
    # la veritable cle, le type n'est qu'un indice
    rows = [dict(r) for r in conn.execute(
        """SELECT id, title, detail, priority, lifecycle, opportunity_id, mission_id, action_type FROM recommendations
           WHERE project_id=?
           AND COALESCE(lifecycle, 'en_attente') NOT IN ('fusionnee', 'rejetee')""",
        (project_id,)).fetchall()]
    sig = normalize(title)
    for r in rows:
        # Scoped Ads reviews are immutable snapshots, not fuzzy SEO duplicates.
        if str(r.get("action_type") or "").startswith("ads_campaign_"):
            continue
        if recouvrement(sig, normalize(r["title"])) >= SEUIL_RECOUVREMENT:
            now = datetime.now(timezone.utc).isoformat()
            new_detail = r["detail"] or ""
            if detail and detail not in new_detail:
                new_detail = (new_detail + "\n\n" + f"[actualisation {now[:10]}] {detail}").strip()
            new_prio = priority if PRIORITY_RANK.get(priority, 0) > PRIORITY_RANK.get(r["priority"], 0) else r["priority"]
            conn.execute("UPDATE recommendations SET detail=?, priority=? WHERE id=?",
                         (new_detail, new_prio, r["id"]))
            # backfill des liens manquants — la navigation inter-onglets en depend
            if opportunity_id and not r["opportunity_id"]:
                conn.execute("UPDATE recommendations SET opportunity_id=? WHERE id=?",
                             (opportunity_id, r["id"]))
            if mission_id and not r["mission_id"]:
                conn.execute("UPDATE recommendations SET mission_id=? WHERE id=?",
                             (mission_id, r["id"]))
            conn.execute(
                """INSERT INTO recommendation_events
                   (recommendation_id, occurred_at, event_type, status_from, status_to, evidence, actor)
                   VALUES (?, ?, 'dedup', ?, ?, ?, 'moteur')""",
                (r["id"], now, r["lifecycle"], r["lifecycle"],
                 evidence or "re-detection du meme probleme — preuves actualisees, statut conserve"))
            conn.commit()
            return {"id": r["id"], "created": False, "updated": True}
    now = datetime.now(timezone.utc).isoformat()
    cur = conn.execute(
        """INSERT INTO recommendations
           (project_id, opportunity_id, mission_id, created_at, action_type, title, detail,
            priority, validation_status, lifecycle, lifecycle_updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', 'en_attente', ?)""",
        (project_id, opportunity_id, mission_id, now, action_type, title, detail, priority, now))
    conn.commit()
    return {"id": cur.lastrowid, "created": True, "updated": False}
