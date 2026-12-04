"""Messagerie Influenceurs — SMTP/IMAP local, identifiants chiffrés, synchronisation ciblée.

Adaptation Python des concepts MIT de FameClaw `gmail.py`, généralisée à tout serveur
SMTP/IMAP et à la persistance Marketing Studio. Aucun envoi automatique : le backend
n'envoie que sur action manuelle explicite de l'utilisateur.
"""
from __future__ import annotations

import email
import email.mime.multipart
import email.mime.text
import email.utils
import hashlib
import imaplib
import json
import smtplib
import ssl
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet

KEY_PATH = Path.home() / ".config" / "marketing-studio" / "influencer-mail.key"


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _fernet() -> Fernet:
    KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not KEY_PATH.exists():
        KEY_PATH.write_bytes(Fernet.generate_key())
        try:
            KEY_PATH.chmod(0o600)
        except OSError:
            pass
    return Fernet(KEY_PATH.read_bytes().strip())


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt((value or "").encode()).decode()


def decrypt_secret(value: str) -> str:
    if not value:
        return ""
    return _fernet().decrypt(value.encode()).decode()


def accountSecrets(row: dict) -> dict:
    acc = dict(row)
    acc["password"] = decrypt_secret(acc.get("password_encrypted") or "")
    acc.pop("password_encrypted", None)
    return acc


def smtp_connect(acc: dict):
    host, port, sec = acc["smtp_host"], int(acc["smtp_port"]), acc.get("smtp_security") or "starttls"
    if sec == "ssl":
        server = smtplib.SMTP_SSL(host, port, timeout=15, context=ssl.create_default_context())
    else:
        server = smtplib.SMTP(host, port, timeout=15)
    server.ehlo()
    if sec == "starttls":
        server.starttls(context=ssl.create_default_context())
        server.ehlo()
    if acc.get("username") or acc.get("password"):
        server.login(acc.get("username") or acc.get("email_address"), acc.get("password") or "")
    return server


def imap_connect(acc: dict):
    host, port = acc["imap_host"], int(acc["imap_port"])
    if (acc.get("imap_security") or "ssl") == "ssl":
        conn = imaplib.IMAP4_SSL(host, port, ssl_context=ssl.create_default_context())
    else:
        conn = imaplib.IMAP4(host, port)
    if acc.get("username") or acc.get("password"):
        conn.login(acc.get("username") or acc.get("email_address"), acc.get("password") or "")
    return conn


def test_account(acc: dict) -> dict:
    out = {"smtp": {"ok": False}, "imap": {"ok": False}}
    try:
        server = smtp_connect(acc)
        server.noop()
        server.quit()
        out["smtp"] = {"ok": True}
    except Exception as exc:
        out["smtp"] = {"ok": False, "error": str(exc)}
    try:
        conn = imap_connect(acc)
        conn.select("INBOX")
        conn.logout()
        out["imap"] = {"ok": True}
    except Exception as exc:
        out["imap"] = {"ok": False, "error": str(exc)}
    out["ok"] = out["smtp"]["ok"] and out["imap"]["ok"]
    return out


def build_message(acc: dict, to: str, subject: str, body: str, html_body: str | None = None,
                  in_reply_to: str | None = None) -> tuple[object, str]:
    if html_body:
        msg = email.mime.multipart.MIMEMultipart("alternative")
        msg.attach(email.mime.text.MIMEText(body or "", "plain", "utf-8"))
        msg.attach(email.mime.text.MIMEText(html_body, "html", "utf-8"))
    else:
        msg = email.mime.text.MIMEText(body or "", "plain", "utf-8")
    domain = (acc.get("email_address") or "localhost").split("@")[-1]
    msg["Message-ID"] = email.utils.make_msgid(domain=domain)
    msg["From"] = f"{acc.get('from_name')} <{acc['email_address']}>" if acc.get("from_name") else acc["email_address"]
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = email.utils.formatdate(localtime=True)
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to
    return msg, msg["Message-ID"]


def send_message(acc: dict, to: str, subject: str, body: str, html_body: str | None = None,
                 in_reply_to: str | None = None) -> str:
    msg, msg_id = build_message(acc, to, subject, body, html_body, in_reply_to)
    server = smtp_connect(acc)
    try:
        server.send_message(msg)
    finally:
        try:
            server.quit()
        except Exception:
            pass
    return msg_id


def _text_from_message(msg) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and "attachment" not in str(part.get("Content-Disposition") or ""):
                try:
                    return part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", errors="replace")
                except Exception:
                    pass
        return ""
    try:
        return msg.get_payload(decode=True).decode(msg.get_content_charset() or "utf-8", errors="replace")
    except Exception:
        return str(msg.get_payload() or "")


def parse_raw_message(raw: bytes) -> dict:
    msg = email.message_from_bytes(raw)
    return {
        "subject": str(email.header.make_header(email.header.decode_header(msg.get("Subject") or ""))),
        "from_email": email.utils.parseaddr(msg.get("From") or "")[1].lower(),
        "to_email": email.utils.parseaddr(msg.get("To") or "")[1].lower(),
        "date": msg.get("Date"),
        "message_id": (msg.get("Message-ID") or "").strip(),
        "in_reply_to": (msg.get("In-Reply-To") or "").strip(),
        "references": (msg.get("References") or "").strip(),
        "body_text": _text_from_message(msg).strip(),
    }


def dedupe_hash(account_id: int, uid: str | None, message_id: str | None, subject: str, sender: str) -> str:
    base = message_id or f"uid:{uid}" or f"{sender}:{subject}"
    return hashlib.sha256(f"{account_id}:{base}".encode()).hexdigest()


def sync_replies(conn, account_row: dict, project_id: str, max_per_sender: int = 10) -> dict:
    """Synchronise uniquement les expéditeurs déjà liés à des conversations influenceurs."""
    acc = accountSecrets(account_row)
    account_id = account_row["id"]
    convs = [dict(r) for r in conn.execute(
        "SELECT * FROM influencer_conversations WHERE project_id=? AND email_account_id=? AND status!='archived'",
        (project_id, account_id)).fetchall()]
    if not convs:
        return {"ok": True, "imported": 0, "duplicates": 0, "message": "aucune conversation à synchroniser"}
    run_id = conn.execute(
        "INSERT INTO influencer_mail_sync_runs (email_account_id,started_at,status) VALUES (?,?,?)",
        (account_id, utcnow(), "running")).lastrowid
    conn.commit()
    imported = duplicates = 0
    errors = []
    try:
        imap = imap_connect(acc)
        imap.select("INBOX")
        for conv in convs:
            sender = conv["recipient_email"].lower()
            try:
                typ, data = imap.search(None, "FROM", f'"{sender}"')
                if typ != "OK" or not data or not data[0]:
                    continue
                uids = data[0].split()[-max_per_sender:]
                known_refs = {r["message_id_header"] for r in conn.execute(
                    "SELECT message_id_header FROM influencer_messages WHERE conversation_id=? AND message_id_header IS NOT NULL",
                    (conv["id"],)).fetchall()}
                for uid in uids:
                    uid_s = uid.decode() if isinstance(uid, bytes) else str(uid)
                    typ, fetched = imap.fetch(uid, "(RFC822)")
                    if typ != "OK" or not fetched or not isinstance(fetched[0], tuple):
                        continue
                    parsed = parse_raw_message(fetched[0][1])
                    if parsed["from_email"] != sender:
                        continue
                    refs = " ".join([parsed.get("in_reply_to") or "", parsed.get("references") or ""])
                    # Association principale par Message-ID/In-Reply-To/References. Sans références
                    # techniques, repli prudent sur expéditeur + objet normalisé (jamais expéditeur seul).
                    direct = any(ref and ref in refs for ref in known_refs)
                    if not direct:
                        if refs:
                            continue
                        def norm_subject(v):
                            return re.sub(r"^(\s*(re|fw|fwd)\s*:\s*)+", "", (v or "").strip(), flags=re.I).strip().lower()
                        if not norm_subject(parsed.get("subject")) or norm_subject(parsed.get("subject")) != norm_subject(conv.get("subject")):
                            continue
                    dh = dedupe_hash(account_id, uid_s, parsed.get("message_id"), parsed["subject"], sender)
                    if conn.execute("SELECT id FROM influencer_messages WHERE dedupe_hash=?", (dh,)).fetchone():
                        duplicates += 1
                        continue
                    now = utcnow()
                    conn.execute(
                        """INSERT INTO influencer_messages
                        (conversation_id,direction,kind,subject,body_text,from_email,to_email,message_id_header,in_reply_to_header,references_header,imap_uid,dedupe_hash,status,created_at,received_at)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (conv["id"], "inbound", "received", parsed["subject"], parsed["body_text"], sender,
                         acc["email_address"], parsed.get("message_id"), parsed.get("in_reply_to"), parsed.get("references"),
                         uid_s, dh, "received", now, now),
                    )
                    conn.execute(
                        "UPDATE influencer_conversations SET status='replied',last_message_at=?,last_direction='inbound',unread_count=unread_count+1 WHERE id=?",
                        (now, conv["id"]))
                    if conv.get("influencer_id"):
                        conn.execute(
                            "UPDATE influencer_brand_associations SET prospect_status='replied',updated_at=? WHERE project_id=? AND influencer_id=?",
                            (now, project_id, conv["influencer_id"]))
                    imported += 1
            except Exception as exc:
                errors.append(f"{sender}: {exc}")
        try:
            imap.logout()
        except Exception:
            pass
        status = "completed" if not errors else "partial"
    except Exception as exc:
        status = "error"
        errors.append(str(exc))
    conn.execute(
        "UPDATE influencer_mail_sync_runs SET finished_at=?,status=?,imported_count=?,duplicate_count=?,error=? WHERE id=?",
        (utcnow(), status, imported, duplicates, "; ".join(errors)[:900] or None, run_id))
    conn.commit()
    return {"ok": status != "error", "status": status, "imported": imported, "duplicates": duplicates, "errors": errors}


def render_template(text: str, values: dict) -> str:
    out = text or ""
    for key, value in values.items():
        out = out.replace("{{" + key + "}}", "" if value is None else str(value))
    return re.sub(r"\{\{[a-zA-Z0-9_]+\}\}", "", out)


import re


def template_values(brand: dict, influencer: dict | None, account: dict | None = None) -> dict:
    videos = influencer.get("videos") if influencer else []
    recent = videos[0] if videos else {}
    return {
        "channel_name": influencer.get("channel_name") if influencer else "",
        "creator_name": influencer.get("channel_name") if influencer else "",
        "brand_name": brand.get("brand_name") or "",
        "brand_website": brand.get("brand_website") or "",
        "subscriber_count": influencer.get("subscribers_text") or influencer.get("subscribers") if influencer else "",
        "recent_video_title": recent.get("title") or "",
        "signature": (account or {}).get("signature") or brand.get("signature") or "",
    }


def local_assist_draft(brand: dict, influencer: dict, account: dict | None = None) -> tuple[str, str]:
    """Brouillon local honnêtement personnalisé — utilisé comme base, sans prétendre être un LLM."""
    vals = template_values(brand, influencer, account)
    first = (influencer.get("channel_name") or "").split()[0] or "bonjour"
    video = vals["recent_video_title"]
    subject = f"Collaboration {brand.get('brand_name')} x {influencer.get('channel_name')}"
    body = f"""Bonjour {first},

Je suis l’équipe de {brand.get('brand_name')} ({brand.get('brand_website')}). Votre chaîne {influencer.get('channel_name')} nous semble très proche de notre audience."""
    if video:
        body += f"\n\nJ’ai notamment regardé « {video} » : le format est clair et utile, exactement le type de contenu que nos utilisateurs apprécient."
    body += f"""

Nous aimerions vous proposer une collaboration simple autour de {brand.get('brand_name')}. L’objectif serait une présentation honnête du produit, avec votre ton et votre angle habituels — pas un script publicitaire imposé.

Seriez-vous ouvert·e à en discuter ? Si oui, je peux vous envoyer les détails et répondre à vos questions.

{(account or {}).get('signature') or brand.get('signature') or ''}""".strip()
    return subject, body
