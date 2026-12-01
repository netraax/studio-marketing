"""Explicit offline test store, NOT connected to the business database.
No approval or launch states; no credential storage. Caller owns connection.
"""
import sqlite3

from .contracts import canonical_json, draft_digest, validate_draft
from .policy import require_offline_operation


def initialize(conn: sqlite3.Connection):
    conn.execute("PRAGMA foreign_keys=ON")
    if conn.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
        raise RuntimeError("Foreign keys must be enabled")
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS ads_offline_drafts (
      project_id TEXT NOT NULL,
      campaign_id TEXT NOT NULL,
      digest TEXT NOT NULL,
      payload_json TEXT NOT NULL,
      PRIMARY KEY(project_id, campaign_id, digest)
    );
    CREATE TRIGGER IF NOT EXISTS ads_offline_no_update
      BEFORE UPDATE ON ads_offline_drafts BEGIN
        SELECT RAISE(ABORT, 'offline draft versions are immutable');
      END;
    CREATE TRIGGER IF NOT EXISTS ads_offline_no_delete
      BEFORE DELETE ON ads_offline_drafts BEGIN
        SELECT RAISE(ABORT, 'offline draft versions are immutable');
      END;
    """)


def save_draft(conn, *, project_id, campaign_id, data, site_url, ceiling_minor):
    require_offline_operation("save_offline_draft")
    if not isinstance(campaign_id, str) or not 1 <= len(campaign_id) <= 64:
        raise ValueError("Invalid campaign identifier")
    clean = validate_draft(data, project_id=project_id, site_url=site_url,
                           ceiling_minor=ceiling_minor)
    digest = draft_digest(clean)
    with conn:
        conn.execute("""INSERT INTO ads_offline_drafts
            (project_id,campaign_id,digest,payload_json) VALUES (?,?,?,?)
            ON CONFLICT(project_id,campaign_id,digest) DO NOTHING""",
            (project_id, campaign_id, digest, canonical_json(clean)))
    return digest


def read_draft(conn, *, project_id, campaign_id, digest):
    import json
    row = conn.execute("""SELECT payload_json FROM ads_offline_drafts
        WHERE project_id=? AND campaign_id=? AND digest=?""",
        (project_id, campaign_id, digest)).fetchone()
    if row is None:
        return None
    data = json.loads(row[0])
    if draft_digest(data) != digest:
        raise ValueError("Draft digest mismatch")
    return data
