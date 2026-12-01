"""No network, live accounts, real DB or actual authentication provider."""
import sqlite3

import pytest

from engine.db import migrate
from engine.ads.campaign_store import CampaignStore, AdsConflict
from engine.ads.runtime_gate import AdsAccessDenied, require_live_runtime, runtime_status


class TestAuthority:
    __test__ = False

    def __init__(self, project="alpha", human=False):
        self.project = project
        self.human = human

    def authorize(self, **request):
        if request["project_id"] != self.project:
            raise AdsAccessDenied("Wrong project")
        if request["operation"] == "human_review":
            if not self.human or not request["digest"] or not request["version"]:
                raise AdsAccessDenied("No human review")
            return "test-reviewer"
        if request["operation"] not in ("read_draft", "save_draft"):
            raise AdsAccessDenied("Unknown operation")
        return "test-worker"


@pytest.fixture
def conn():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    migrate(db)
    for project in ("alpha", "beta"):
        db.execute("""INSERT INTO projects(project_id,name,site_url,created_at)
            VALUES (?,?,?,?)""", (project, project, "https://example.com", "t"))
        db.execute("INSERT INTO ads_project_policy VALUES (?,?,?)", (project, 1, 3000))
    db.commit()
    yield db
    db.close()


def draft(project="alpha", budget=3000):
    return {"schema_version": 1, "project_id": project, "objective": "paid_subscription",
            "platform": "google_search", "currency": "EUR", "country": "FR",
            "language": "fr", "budget_minor": budget, "start_date": "2027-01-01",
            "end_date": "2027-01-07", "keywords": [{"text": "demo", "match_type": "exact"}],
            "landing_url": "https://example.com/product"}


def save(store, data=None, version=0, project="alpha"):
    return store.save(project_id=project, campaign_id="c1", expected_version=version,
                      draft=draft(project) if data is None else data)


def review(store, version, digest, decision="reviewed_local"):
    return store.review(project_id="alpha", campaign_id="c1", version=version,
                        digest=digest, decision=decision, reason="Test review")


def test_default_deny(conn):
    with pytest.raises(AdsAccessDenied):
        save(CampaignStore(conn))
    with pytest.raises(AdsAccessDenied):
        require_live_runtime()
    assert runtime_status()["live_write"] == "disabled"


def test_project_scope_and_kill_switch(conn):
    store = CampaignStore(conn, authority=TestAuthority())
    save(store)
    with pytest.raises(AdsAccessDenied):
        store.read(project_id="beta", campaign_id="c1")
    with pytest.raises(AdsAccessDenied):
        save(store, project="beta")
    other = CampaignStore(conn, authority=TestAuthority("beta"))
    assert other.read(project_id="beta", campaign_id="c1") is None
    conn.execute("UPDATE ads_project_policy SET enabled=0 WHERE project_id='alpha'")
    conn.commit()
    with pytest.raises(AdsAccessDenied):
        save(store, version=1)


def test_ceiling_from_database(conn):
    store = CampaignStore(conn, authority=TestAuthority())
    with pytest.raises(ValueError):
        save(store, draft(budget=3001))
    assert conn.execute("SELECT count(*) FROM ads_campaigns").fetchone()[0] == 0


def test_review_requires_human_and_exact_revision(conn):
    worker = CampaignStore(conn, authority=TestAuthority())
    human = CampaignStore(conn, authority=TestAuthority(human=True))
    first = save(worker)
    with pytest.raises(AdsAccessDenied):
        review(worker, 1, first["digest"])
    with pytest.raises(AdsConflict):
        review(human, 1, "0"*64)
    assert review(human, 1, first["digest"])["status"] == "reviewed_local"
    with pytest.raises(AdsConflict):
        review(human, 1, first["digest"])
    second = save(worker, draft(budget=2000), version=1)
    assert second["version"] == 2 and second["status"] == "pending_local_review"
    with pytest.raises(AdsConflict):
        review(human, 1, first["digest"])
    third = save(worker, draft(), version=2)
    assert third["version"] == 3 and third["digest"] == first["digest"]
    assert third["status"] == "pending_local_review"
    assert conn.execute("SELECT count(*) FROM ads_review_events").fetchone()[0] == 1


def test_same_draft_and_conflict(conn):
    store = CampaignStore(conn, authority=TestAuthority())
    first = save(store)
    assert save(store, version=1) == first
    with pytest.raises(AdsConflict):
        save(store, draft(budget=2000), version=0)
    assert conn.execute("SELECT count(*) FROM ads_campaign_versions").fetchone()[0] == 1


def test_immutable_history(conn):
    store = CampaignStore(conn, authority=TestAuthority(human=True))
    first = save(store)
    review(store, 1, first["digest"])
    for sql in ("DELETE FROM ads_campaign_versions", "UPDATE ads_campaign_versions SET digest='bad'",
                "DELETE FROM ads_review_events", "UPDATE ads_review_events SET reviewer='fake'"):
        with pytest.raises(sqlite3.IntegrityError):
            with conn:
                conn.execute(sql)


def test_migration_additive_and_idempotent(conn):
    assert migrate(conn) >= 8
    assert conn.execute("SELECT count(*) FROM projects").fetchone()[0] == 2
    assert conn.execute("SELECT count(*) FROM gsc_stats").fetchone()[0] == 0
