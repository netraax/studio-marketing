"""Local draft persistence. NOT an authorization service or an exposed API.

A future protected host must inject a trusted authority. Default is deny.
The caller must not be able to construct the authority or edit SQLite.
Only the host may provision ads_project_policy. There is no policy setter here.
"""
from __future__ import annotations

import hmac
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from .contracts import canonical_json, draft_digest, valid_project_id, validate_draft
from .runtime_gate import AdsAccessDenied, DisabledAuthority


class AdsConflict(ValueError):
    pass


def _now():
    return datetime.now(timezone.utc).isoformat()


def _campaign(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", value):
        raise ValueError("Invalid campaign ID")
    return value


def _revision(value, minimum=0):
    if type(value) is not int or not minimum <= value < 2**31:
        raise ValueError("Invalid revision")
    return value


class CampaignStore:
    def __init__(self, conn: sqlite3.Connection, *, authority=None):
        if conn.in_transaction:
            raise RuntimeError("Use an independent connection")
        self.conn = conn
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA recursive_triggers=ON")
        if conn.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
            raise RuntimeError("Foreign keys not enabled")
        self.authority = DisabledAuthority() if authority is None else authority

    def _authorize(self, project_id, campaign_id, operation, version=None, digest=None, decision=None, reason=None):
        valid_project_id(project_id)
        _campaign(campaign_id)
        principal = self.authority.authorize(
            project_id=project_id, campaign_id=campaign_id, operation=operation,
            version=version, digest=digest, decision=decision, reason=reason)
        if not isinstance(principal, str) or not re.fullmatch(r"[a-zA-Z0-9_.:@-]{1,128}", principal):
            raise AdsAccessDenied("No trusted principal")
        return principal

    @contextmanager
    def _transaction(self):
        if self.conn.in_transaction:
            raise RuntimeError("Unexpected open transaction")
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise

    def _policy(self, project_id):
        row = self.conn.execute("""SELECT p.site_url,a.ceiling_minor
            FROM projects p JOIN ads_project_policy a ON a.project_id=p.project_id
            WHERE p.project_id=? AND p.active=1 AND a.enabled=1""",
            (project_id,)).fetchone()
        if row is None:
            raise AdsAccessDenied("Ads disabled or project unavailable")
        return row[0], row[1]

    def _head(self, project_id, campaign_id):
        row = self.conn.execute("""SELECT v.version,v.digest,v.payload_json,e.decision
            FROM ads_campaign_versions v LEFT JOIN ads_review_events e
            ON e.project_id=v.project_id AND e.campaign_id=v.campaign_id
            AND e.version=v.version AND e.digest=v.digest
            WHERE v.project_id=? AND v.campaign_id=? ORDER BY v.version DESC LIMIT 1""",
            (project_id, campaign_id)).fetchone()
        if row is None:
            return None
        data = json.loads(row[2])
        if not hmac.compare_digest(draft_digest(data), row[1]):
            raise AdsConflict("Stored digest mismatch")
        return {"project_id": project_id, "campaign_id": campaign_id,
                "version": row[0], "digest": row[1], "draft": data,
                "status": row[3] or "pending_local_review"}

    def save(self, *, project_id, campaign_id, expected_version, draft):
        _revision(expected_version)
        self._authorize(project_id, campaign_id, "save_draft", expected_version)
        with self._transaction():
            site, ceiling = self._policy(project_id)
            clean = validate_draft(draft, project_id=project_id,
                                   site_url=site, ceiling_minor=ceiling)
            digest = draft_digest(clean)
            current = self._head(project_id, campaign_id)
            if expected_version != (current["version"] if current else 0):
                raise AdsConflict("Stale draft version")
            if current and current["digest"] == digest:
                return current
            version = expected_version + 1
            if not current:
                self.conn.execute("""INSERT INTO ads_campaigns VALUES (?,?,?)""",
                                  (project_id, campaign_id, _now()))
            self.conn.execute("""INSERT INTO ads_campaign_versions
                (project_id,campaign_id,version,digest,payload_json,created_at)
                VALUES (?,?,?,?,?,?)""",
                (project_id, campaign_id, version, digest, canonical_json(clean), _now()))
            return self._head(project_id, campaign_id)

    def read(self, *, project_id, campaign_id):
        self._authorize(project_id, campaign_id, "read_draft")
        self._policy(project_id)
        return self._head(project_id, campaign_id)

    def review(self, *, project_id, campaign_id, version, digest, decision, reason):
        _revision(version, 1)
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("Invalid digest")
        if decision not in ("reviewed_local", "rejected", "revision_requested"):
            raise ValueError("Invalid local review")
        if (not isinstance(reason, str) or not 5 <= len(reason.strip()) <= 1000
                or any(ord(c) < 32 for c in reason)):
            raise ValueError("Review reason required")
        # No actor or approval flag in the request. A protected host must verify
        # the exact project, operation, campaign, revision and digest.
        actor = self._authorize(project_id, campaign_id, "human_review", version, digest,
                                decision, reason.strip())
        with self._transaction():
            site, ceiling = self._policy(project_id)
            current = self._head(project_id, campaign_id)
            if (not current or current["version"] != version
                    or not hmac.compare_digest(current["digest"], digest)):
                raise AdsConflict("Review does not match current draft")
            if current["status"] != "pending_local_review":
                raise AdsConflict("Already reviewed; create a new revision")
            validate_draft(current["draft"], project_id=project_id,
                           site_url=site, ceiling_minor=ceiling)
            self.conn.execute("""INSERT INTO ads_review_events
                (project_id,campaign_id,version,digest,decision,reviewer,reason,created_at)
                VALUES (?,?,?,?,?,?,?,?)""",
                (project_id, campaign_id, version, digest, decision, actor, reason.strip(), _now()))
            return self._head(project_id, campaign_id)
