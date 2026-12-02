"""Persistance des brouillons Google Ads avec validation humaine locale."""
from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone

from engine.db import upsert_project
from .campaign_store import CampaignStore, AdsConflict
from .runtime_gate import AdsAccessDenied


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class LocalOwnerAuthority:
    """Autorité locale explicite du tableau de bord mono-utilisateur.

    Elle autorise la préparation et la relecture locale, jamais l'écriture
    distante: celle-ci est contrôlée séparément par ads_write_policy.
    """

    def __init__(self, project_id: str):
        self.project_id = project_id

    def authorize(self, *, project_id, operation, campaign_id, version, digest, decision=None, reason=None):
        if project_id != self.project_id:
            raise AdsAccessDenied("projet publicitaire incorrect")
        if operation not in ("read_draft", "save_draft", "human_review"):
            raise AdsAccessDenied("opération locale publicitaire inconnue")
        return "local-owner"


def ads_settings(config: dict) -> dict:
    return config.get("google_ads") or {}


def ensure_policy(conn: sqlite3.Connection, config: dict) -> dict:
    """Provisionne la politique locale depuis la configuration projet explicite."""
    upsert_project(conn, config)
    settings = ads_settings(config)
    project_id = config["project_id"]
    enabled = 1 if settings.get("drafts_enabled") is True else 0
    ceiling = settings.get("max_daily_budget_minor")
    if ceiling is None:
        euros = settings.get("max_daily_budget_eur")
        ceiling = int(round(float(euros) * 100)) if euros is not None else 0
    if type(ceiling) is not int or ceiling < 0 or ceiling > 100_000_000:
        raise ValueError("plafond budget publicitaire quotidien invalide")
    if enabled and ceiling <= 0:
        return {"enabled": False, "ceiling_minor": 0, "reason": "plafond budgétaire backend absent"}
    if ceiling <= 0:
        ceiling = 1  # borne technique pour un projet publicitaire explicitement désactivé
    conn.execute(
        """INSERT INTO ads_project_policy (project_id, enabled, ceiling_minor) VALUES (?,?,?)
           ON CONFLICT(project_id) DO UPDATE SET enabled=excluded.enabled, ceiling_minor=excluded.ceiling_minor""",
        (project_id, enabled, ceiling),
    )
    conn.execute("INSERT OR IGNORE INTO ads_write_policy (project_id, write_enabled) VALUES (?,0)", (project_id,))
    conn.commit()
    row = conn.execute("SELECT enabled, ceiling_minor FROM ads_project_policy WHERE project_id=?", (project_id,)).fetchone()
    write = conn.execute("SELECT write_enabled, authorization_note, authorized_at, authorized_by FROM ads_write_policy WHERE project_id=?", (project_id,)).fetchone()
    return {"enabled": bool(row[0]), "ceiling_minor": row[1],
            "write_enabled": bool(write[0]) if write else False,
            "write_authorization": None if not write else {"note": write[1], "at": write[2], "by": write[3]}}


def store_for(conn: sqlite3.Connection, project_id: str) -> CampaignStore:
    return CampaignStore(conn, authority=LocalOwnerAuthority(project_id))


def new_campaign_id(name: str = "campagne") -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:24] or "campagne"
    return f"{slug}-{uuid.uuid4().hex[:8]}"


def save_draft(conn: sqlite3.Connection, config: dict, draft: dict,
               *, campaign_id: str | None = None, expected_version: int = 0) -> dict:
    policy = ensure_policy(conn, config)
    if not policy["enabled"]:
        raise AdsAccessDenied(policy.get("reason") or "préparation publicitaire non activée pour ce projet")
    project_id = config["project_id"]
    cid = campaign_id or new_campaign_id(draft.get("campaign_name", "campagne"))
    store = store_for(conn, project_id)
    head = store.save(project_id=project_id, campaign_id=cid,
                      expected_version=expected_version, draft=draft)
    return {"status": "saved", "campaign": head, "policy": policy}


def read_draft(conn: sqlite3.Connection, config: dict, campaign_id: str) -> dict | None:
    policy = ensure_policy(conn, config)
    if not policy["enabled"]:
        raise AdsAccessDenied(policy.get("reason") or "préparation publicitaire non activée pour ce projet")
    return store_for(conn, config["project_id"]).read(project_id=config["project_id"], campaign_id=campaign_id)


def list_drafts(conn: sqlite3.Connection, config: dict) -> list[dict]:
    policy = ensure_policy(conn, config)
    project_id = config["project_id"]
    rows = conn.execute(
        """SELECT c.campaign_id, c.created_at, v.version, v.digest, v.payload_json, e.decision, e.created_at AS reviewed_at
           FROM ads_campaigns c
           JOIN ads_campaign_versions v ON v.project_id=c.project_id AND v.campaign_id=c.campaign_id
           LEFT JOIN ads_review_events e ON e.project_id=v.project_id AND e.campaign_id=v.campaign_id
             AND e.version=v.version AND e.digest=v.digest
           WHERE c.project_id=?
           ORDER BY c.created_at DESC, v.version DESC""",
        (project_id,),
    ).fetchall()
    latest = {}
    for row in rows:
        cid = row[0]
        if cid in latest:
            continue
        payload = json.loads(row[4])
        latest[cid] = {
            "campaign_id": cid, "created_at": row[1], "version": row[2], "digest": row[3],
            "status": row[5] or "pending_local_review", "reviewed_at": row[6],
            "campaign_name": payload.get("campaign_name") or cid,
            "objective": payload.get("objective"), "daily_budget_minor": payload.get("daily_budget_minor") or payload.get("budget_minor"),
            "ad_group_count": len(payload.get("ad_groups", [])) if payload.get("schema_version") == 2 else 1,
            "keyword_count": sum(len(g.get("keywords", [])) for g in payload.get("ad_groups", [])) if payload.get("schema_version") == 2 else len(payload.get("keywords", [])),
            "draft": payload,
        }
    for row in conn.execute(
        """SELECT local_campaign_id, status, resource_name FROM ads_external_campaigns
           WHERE project_id=?""", (project_id,)
    ).fetchall():
        if row[0] in latest:
            latest[row[0]]["remote_status"] = row[1]
            latest[row[0]]["remote_resource_name"] = row[2]
    return {"drafts": list(latest.values()), "policy": policy, "data_nature": "real"}


def review_draft(conn: sqlite3.Connection, config: dict, campaign_id: str, *, version: int,
                 digest: str, decision: str, reason: str) -> dict:
    ensure_policy(conn, config)
    head = store_for(conn, config["project_id"]).review(
        project_id=config["project_id"], campaign_id=campaign_id, version=version,
        digest=digest, decision=decision, reason=reason)
    return {"status": "reviewed", "campaign": head}


def write_policy_status(conn: sqlite3.Connection, project_id: str) -> dict:
    row = conn.execute("SELECT write_enabled, authorization_note, authorized_at, authorized_by FROM ads_write_policy WHERE project_id=?", (project_id,)).fetchone()
    if not row:
        return {"write_enabled": False, "reason": "aucune autorisation d'écriture provisionnée"}
    return {"write_enabled": bool(row[0]), "authorization_note": row[1], "authorized_at": row[2], "authorized_by": row[3],
            "reason": None if row[0] else "compte conservé en lecture seule — écriture non validée par le propriétaire"}


def log_operation(conn: sqlite3.Connection, project_id: str, *, local_campaign_id=None, operation: str,
                  status: str, validate_only=True, payload_digest=None, request=None, response=None,
                  error=None, actor="local-owner") -> int:
    cur = conn.execute(
        """INSERT INTO ads_operations
           (project_id, local_campaign_id, operation, status, validate_only, payload_digest,
            request_json, response_json, error, actor, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (project_id, local_campaign_id, operation, status, 1 if validate_only else 0, payload_digest,
         json.dumps(request, ensure_ascii=False) if request is not None else None,
         json.dumps(response, ensure_ascii=False) if response is not None else None,
         error, actor, now_iso()),
    )
    conn.commit()
    return cur.lastrowid
