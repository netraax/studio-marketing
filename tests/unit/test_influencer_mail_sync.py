"""Tests réseau locaux SMTP/IMAP du module Influenceurs.

Les serveurs sont des doubles de protocole sur sockets réelles loopback : aucun
influenceur ni service externe n'est contacté. Ils valident le format SMTP, la
synchronisation IMAP, l'association par Message-ID et la déduplication.
"""
import socket
import sqlite3
import sys
import threading
import time
from email.utils import formatdate
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from engine.db import migrate
from engine.influencer_mail import accountSecrets, encrypt_secret, send_message, sync_replies


class CaptureSMTPServer:
    def __init__(self):
        self.messages = []
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(4)
        self.port = self.sock.getsockname()[1]
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        # Plusieurs connexions loopback sont acceptées pour tester envoi initial + réponse.
        for _ in range(4):
            conn, _ = self.sock.accept()
            threading.Thread(target=self._session, args=(conn,), daemon=True).start()

    def _session(self, conn):
        f = conn.makefile("rb")
        conn.sendall(b"220 localhost test SMTP\r\n")
        data_mode = False
        buf = []
        while True:
            line = f.readline()
            if not line:
                break
            if data_mode:
                if line.strip() == b".":
                    self.messages.append(b"".join(buf))
                    buf = []
                    data_mode = False
                    conn.sendall(b"250 queued\r\n")
                else:
                    buf.append(line)
                continue
            cmd = line.decode(errors="ignore").strip().upper()
            if cmd.startswith(("EHLO", "HELO")):
                conn.sendall(b"250-localhost\r\n250-AUTH LOGIN PLAIN\r\n250 OK\r\n")
            elif cmd.startswith("AUTH"):
                if "LOGIN" in cmd and len(line.split()) == 2:
                    conn.sendall(b"334 VXNlcm5hbWU6\r\n")
                    f.readline()
                    conn.sendall(b"334 UGFzc3dvcmQ6\r\n")
                    f.readline()
                elif "LOGIN" in cmd:
                    conn.sendall(b"334 UGFzc3dvcmQ6\r\n")
                    f.readline()
                conn.sendall(b"235 authenticated\r\n")
            elif cmd.startswith("DATA"):
                data_mode = True
                conn.sendall(b"354 end with dot\r\n")
            elif cmd.startswith("QUIT"):
                conn.sendall(b"221 bye\r\n")
                break
            else:
                conn.sendall(b"250 ok\r\n")
        conn.close()


class MemoryIMAPServer:
    def __init__(self, messages):
        self.messages = messages
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(2)
        self.port = self.sock.getsockname()[1]
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _send(self, conn, data):
        conn.sendall(data if isinstance(data, bytes) else data.encode())

    def _run(self):
        for _ in range(2):
            conn, _ = self.sock.accept()
            threading.Thread(target=self._session, args=(conn,), daemon=True).start()

    def _session(self, conn):
        f = conn.makefile("rb")
        self._send(conn, "* OK local IMAP ready\r\n")
        while True:
            line = f.readline()
            if not line:
                break
            text = line.decode(errors="ignore").rstrip("\r\n")
            parts = text.split(" ", 2)
            tag = parts[0] if parts else "A"
            cmd = (parts[1] if len(parts) > 1 else "").upper()
            rest = parts[2] if len(parts) > 2 else ""
            if cmd == "CAPABILITY":
                self._send(conn, "* CAPABILITY IMAP4rev1\r\n" + tag + " OK capability\r\n")
            elif cmd == "LOGIN":
                self._send(conn, tag + " OK login\r\n")
            elif cmd == "SELECT":
                self._send(conn, f"* {len(self.messages)} EXISTS\r\n* OK [UIDVALIDITY 1] valid\r\n" + tag + " OK select\r\n")
            elif cmd == "SEARCH":
                ids = " ".join(str(i) for i in range(1, len(self.messages) + 1))
                self._send(conn, f"* SEARCH {ids}\r\n" + tag + " OK search\r\n")
            elif cmd == "FETCH":
                try:
                    idx = int(rest.split()[0]) - 1
                    raw = self.messages[idx]
                except Exception:
                    raw = b""
                self._send(conn, f"* {idx+1} FETCH (RFC822 {{{len(raw)}}}\r\n")
                self._send(conn, raw + b")\r\n")
                self._send(conn, tag + " OK fetch\r\n")
            elif cmd == "LOGOUT":
                self._send(conn, "* BYE bye\r\n" + tag + " OK logout\r\n")
                break
            else:
                self._send(conn, tag + " OK\r\n")
        conn.close()


def memdb():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    migrate(conn)
    conn.execute("INSERT INTO projects (project_id,name,site_url,created_at) VALUES ('mailtest','Mail Test','https://test.local','now')")
    return conn


def account_row(conn, smtp_port, imap_port):
    now = "2026-01-01T00:00:00+00:00"
    cur = conn.execute(
        """INSERT INTO influencer_email_accounts
        (project_id,label,email_address,username,password_encrypted,smtp_host,smtp_port,smtp_security,imap_host,imap_port,imap_security,from_name,signature,created_at,updated_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        ("mailtest", "compte test", "brand@test.local", "brand@test.local", encrypt_secret("secret"), "127.0.0.1", smtp_port, "none", "127.0.0.1", imap_port, "none", "Brand Test", "Signature", now, now))
    conn.commit()
    return dict(conn.execute("SELECT * FROM influencer_email_accounts WHERE id=?", (cur.lastrowid,)).fetchone())


def inbound_raw(msg_id, in_reply_to, subject, body):
    return (f"From: Creator Test <creator@test.local>\r\nTo: brand@test.local\r\nSubject: {subject}\r\n"
            f"Message-ID: <{msg_id}>\r\nIn-Reply-To: {in_reply_to}\r\nReferences: {in_reply_to}\r\nDate: {formatdate()}\r\n"
            "Content-Type: text/plain; charset=utf-8\r\n\r\n" + body + "\r\n").encode()


def test_full_smtp_imap_cycle_and_dedupe():
    smtp = CaptureSMTPServer()
    conn = memdb()
    # Premier message : le serveur IMAP est alimenté après connaissance du Message-ID sortant.
    placeholder_imap = MemoryIMAPServer([])
    accrow = account_row(conn, smtp.port, placeholder_imap.port)
    acc = accountSecrets(accrow)
    cid = conn.execute(
        "INSERT INTO influencer_conversations (project_id,influencer_id,email_account_id,recipient_email,thread_key,subject,created_at) VALUES (?,?,?,?,?,?,?)",
        ("mailtest", None, accrow["id"], "creator@test.local", "creator@test.local", "Collaboration test", "2026-01-01T00:00:00+00:00")).lastrowid
    msgid = send_message(acc, "creator@test.local", "Collaboration test", "Bonjour, proposition de test.")
    assert smtp.messages and b"Collaboration test" in smtp.messages[0]
    conn.execute(
        """INSERT INTO influencer_messages
        (conversation_id,direction,kind,subject,body_text,from_email,to_email,message_id_header,dedupe_hash,status,created_at,sent_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (cid, "outbound", "sent", "Collaboration test", "Bonjour, proposition de test.", "brand@test.local", "creator@test.local", msgid, "outbound-test-1", "sent", "2026-01-01T00:00:01+00:00", "2026-01-01T00:00:01+00:00"))
    conn.commit()

    # Le double IMAP contient une réponse correctement liée + un message même expéditeur mais autre sujet.
    good = inbound_raw("reply-1@test.local", msgid, "Re: Collaboration test", "Bonjour, oui je suis intéressé.")
    unrelated = (f"From: Creator Test <creator@test.local>\r\nTo: brand@test.local\r\nSubject: Autre sujet\r\nMessage-ID: <other@test.local>\r\nDate: {formatdate()}\r\n\r\nSans lien.\r\n").encode()
    placeholder_imap.messages.extend([good, unrelated])
    result = sync_replies(conn, accrow, "mailtest")
    assert result["imported"] == 1, result
    rows = conn.execute("SELECT * FROM influencer_messages WHERE direction='inbound'").fetchall()
    assert len(rows) == 1
    assert rows[0]["in_reply_to_header"] == msgid
    assert conn.execute("SELECT status FROM influencer_conversations WHERE id=?", (cid,)).fetchone()["status"] == "replied"

    # Réponse envoyée depuis le studio : threading SMTP technique vers le dernier message entrant.
    msgid2 = send_message(acc, "creator@test.local", "Re: Collaboration test", "Merci, je vous envoie les détails.", in_reply_to=rows[0]["message_id_header"])
    assert len(smtp.messages) == 2
    assert b"In-Reply-To: <reply-1@test.local>" in smtp.messages[1]
    assert msgid2 and msgid2 != msgid

    # Nouvelle synchronisation : aucun doublon.
    result2 = sync_replies(conn, accrow, "mailtest")
    assert result2["imported"] == 0
    assert result2["duplicates"] >= 1
    assert conn.execute("SELECT COUNT(*) c FROM influencer_messages WHERE direction='inbound'").fetchone()["c"] == 1
    conn.close()
    time.sleep(0.05)


def test_scheduler_lock_and_interrupted_recovery(tmp_path, monkeypatch):
    from engine.db import connect as engine_connect
    import dashboard.backend.influencer_sync as sync_mod
    db=tmp_path/'scheduler.db'
    conn=sqlite3.connect(db);conn.row_factory=sqlite3.Row;migrate(conn)
    conn.execute("INSERT INTO projects (project_id,name,site_url,created_at) VALUES ('mailtest','Mail Test','https://test.local','now')")
    conn.execute("INSERT INTO influencer_email_accounts (project_id,label,email_address,username,password_encrypted,smtp_host,smtp_port,smtp_security,imap_host,imap_port,imap_security,created_at,updated_at) VALUES ('mailtest','a','a@test','a@test','x','h',1,'none','h',1,'none','now','now')")
    aid=conn.execute("SELECT id FROM influencer_email_accounts").fetchone()['id']
    conn.execute("INSERT INTO influencer_mail_sync_runs (email_account_id,started_at,status) VALUES (?,?,'running')",(aid,'now'))
    conn.commit();conn.close()
    monkeypatch.setattr(sync_mod,'connect',lambda:engine_connect(db))
    sched=sync_mod.InfluencerSyncScheduler()
    assert sched._acquire(aid,'token1') is True
    assert sched._acquire(aid,'token2') is False
    conn=engine_connect(db)
    conn.execute("UPDATE influencer_email_accounts SET sync_lock_until='2000-01-01T00:00:00+00:00' WHERE id=?",(aid,))
    conn.commit();conn.close()
    sched._release_stale_locks()
    check=engine_connect(db)
    acc=check.execute('SELECT sync_lock_token FROM influencer_email_accounts WHERE id=?',(aid,)).fetchone()
    run=check.execute('SELECT status,error FROM influencer_mail_sync_runs').fetchone()
    assert acc['sync_lock_token'] is None and run['status']=='interrupted'
    check.close()


def test_delivery_bounce_import_stops_followup_without_marking_reply():
    conn = memdb()
    bounce_body = "Delivery failed permanently for creator@test.local: mailbox unavailable"
    nl = chr(13) + chr(10)
    bounce = (
        "From: Mail Delivery System <mailer-daemon@mx.test>" + nl +
        "To: brand@test.local" + nl +
        "Subject: Delivery Status Notification" + nl +
        "Message-ID: <bounce-1@test.local>" + nl +
        "Date: " + formatdate() + nl + nl + bounce_body + nl
    ).encode()
    imap = MemoryIMAPServer([bounce])
    accrow = account_row(conn, 2525, imap.port)
    cid = conn.execute(
        "INSERT INTO influencer_conversations (project_id,influencer_id,email_account_id,recipient_email,thread_key,subject,created_at,next_action_at,next_action_type) VALUES (?,?,?,?,?,?,?,?,?)",
        ("mailtest", None, accrow["id"], "creator@test.local", "creator@test.local", "Collaboration test", "2026-01-01T00:00:00+00:00", "2026-01-01T00:00:00+00:00", "review_followup")).lastrowid
    mid = conn.execute(
        "INSERT INTO influencer_messages (conversation_id,direction,kind,subject,body_text,from_email,to_email,status,delivery_status,created_at,sent_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (cid, "outbound", "sent", "Collaboration test", "Bonjour", "brand@test.local", "creator@test.local", "sent", "smtp_accepted", "2026-01-01T00:00:01+00:00", "2026-01-01T00:00:01+00:00")).lastrowid
    conn.commit()
    result = sync_replies(conn, accrow, "mailtest")
    assert result["imported"] == 1, result
    bounce_row = conn.execute("SELECT * FROM influencer_messages WHERE direction='inbound'").fetchone()
    assert bounce_row["kind"] == "bounce" and bounce_row["status"] == "error"
    outbound = conn.execute("SELECT * FROM influencer_messages WHERE id=?", (mid,)).fetchone()
    assert outbound["delivery_status"] == "bounced"
    conv = conn.execute("SELECT * FROM influencer_conversations WHERE id=?", (cid,)).fetchone()
    assert conv["next_action_at"] is None and conv["followup_stopped_reason"] == "delivery_bounce"
    assert conn.execute("SELECT COUNT(*) c FROM influencer_actions WHERE action_type='verify_delivery'").fetchone()["c"] == 1
    result2 = sync_replies(conn, accrow, "mailtest")
    assert result2["imported"] == 0 and result2["duplicates"] >= 1
    conn.close()
