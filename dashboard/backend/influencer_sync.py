"""Planificateur local de synchronisation IMAP des messageries Influenceurs.

Le thread vit uniquement dans le processus uvicorn de Marketing Studio. Si le
studio ou le PC est arrêté, aucune surveillance n'a lieu et l'état exposé doit
le dire explicitement.
"""
from __future__ import annotations

import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

from engine.db import connect
from engine.influencer_mail import sync_replies
from engine.influencer_store import utcnow


def iso_after(minutes: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(minutes=max(1, minutes))).isoformat()


class InfluencerSyncScheduler:
    def __init__(self):
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._started_at: str | None = None
        self._lock = threading.Lock()

    def start(self):
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop.clear()
            self._started_at = utcnow()
            self._release_stale_locks()
            self._thread = threading.Thread(target=self._loop, daemon=True, name="influencer-imap-sync")
            self._thread.start()

    def stop(self):
        self._stop.set()

    def state(self) -> dict:
        alive = bool(self._thread and self._thread.is_alive())
        return {
            "active": alive,
            "mode": "local_process",
            "started_at": self._started_at,
            "honest_note": "surveillance active seulement tant que Marketing Studio et ce PC sont démarrés" if alive else "surveillance inactive — aucune synchronisation cloud ou hors ligne",
        }

    def _release_stale_locks(self):
        conn = connect()
        try:
            now = utcnow()
            conn.execute(
                "UPDATE influencer_email_accounts SET sync_lock_token=NULL,sync_lock_until=NULL WHERE sync_lock_until IS NULL OR sync_lock_until<?",
                (now,),
            )
            conn.execute(
                "UPDATE influencer_mail_sync_runs SET status='interrupted',finished_at=?,error=COALESCE(error,'serveur redémarré pendant la synchronisation') WHERE status='running'",
                (now,),
            )
            conn.commit()
        except Exception:
            pass
        finally:
            conn.close()

    def _due_accounts(self):
        conn = connect()
        try:
            now = utcnow()
            return [dict(r) for r in conn.execute(
                """SELECT * FROM influencer_email_accounts
                WHERE enabled=1 AND sync_enabled=1 AND (next_sync_at IS NULL OR next_sync_at<=?)
                ORDER BY COALESCE(next_sync_at,'') LIMIT 5""",
                (now,),
            ).fetchall()]
        finally:
            conn.close()

    def _acquire(self, account_id: int, token: str) -> bool:
        conn = connect()
        try:
            now = utcnow()
            lock_until = (datetime.now(timezone.utc) + timedelta(minutes=8)).isoformat()
            cur = conn.execute(
                """UPDATE influencer_email_accounts SET sync_lock_token=?,sync_lock_until=?,last_sync_started_at=?
                WHERE id=? AND (sync_lock_token IS NULL OR sync_lock_until<?)""",
                (token, lock_until, now, account_id, now),
            )
            conn.commit()
            return cur.rowcount == 1
        finally:
            conn.close()

    def _mark_done(self, account_id: int, frequency: int):
        conn = connect()
        try:
            conn.execute(
                "UPDATE influencer_email_accounts SET next_sync_at=? WHERE id=?",
                (iso_after(int(frequency or 15)), account_id),
            )
            conn.commit()
        finally:
            conn.close()

    def _sync_one(self, account: dict):
        token = uuid.uuid4().hex
        if not self._acquire(account["id"], token):
            return
        conn = connect()
        try:
            fresh = conn.execute("SELECT * FROM influencer_email_accounts WHERE id=?", (account["id"],)).fetchone()
            if fresh:
                sync_replies(conn, dict(fresh), fresh["project_id"], lock_token=token)
        except Exception as exc:
            try:
                conn.execute(
                    "UPDATE influencer_email_accounts SET last_sync_status='error',last_sync_error=?,sync_lock_token=NULL,sync_lock_until=NULL WHERE id=?",
                    (str(exc)[:900], account["id"]),
                )
                conn.commit()
            except Exception:
                pass
        finally:
            conn.close()
        self._mark_done(account["id"], account.get("sync_frequency_minutes") or 15)

    def _loop(self):
        last_automation = 0.0
        while not self._stop.is_set():
            try:
                for account in self._due_accounts():
                    if self._stop.is_set():
                        break
                    self._sync_one(account)
                if time.monotonic() - last_automation > 120:
                    try:
                        from dashboard.backend.influencer_automation import process_periodic_automations
                        process_periodic_automations()
                    except Exception:
                        pass
                    last_automation = time.monotonic()
            except Exception:
                pass
            self._stop.wait(20)

    def force_sync(self, account_id: int) -> bool:
        conn = connect()
        try:
            account = conn.execute("SELECT * FROM influencer_email_accounts WHERE id=?", (account_id,)).fetchone()
            if not account:
                return False
            acc = dict(account)
        finally:
            conn.close()
        threading.Thread(target=self._sync_one, args=(acc,), daemon=True).start()
        return True


scheduler = InfluencerSyncScheduler()
