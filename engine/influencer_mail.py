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

from engine.influencer_crm import handle_inbound_message, upsert_action
from engine.influencer_store import record_event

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


def _sync_delivery_bounces(imap, conn, account_email: str, account_id: int, project_id: str, convs: list[dict], max_messages: int = 10) -> tuple[int, int, list[str]]:
    """Importe les retours de distribution liés aux destinataires commerciaux connus.

    Les messages mailer-daemon/postmaster ne sont jamais traités comme des réponses
    d'influenceurs : ils deviennent des événements techniques `bounce`, suspendent le
    suivi automatique et créent une vérification humaine. L'adresse n'est pas exclue
    automatiquement car un bounce peut être temporaire ou mal associé.
    """
    imported = duplicates = 0
    errors: list[str] = []
    recipients = {c["recipient_email"].lower(): c for c in convs if c.get("recipient_email")}
    if not recipients:
        return 0, 0, errors
    for daemon in ("mailer-daemon", "postmaster"):
        try:
            typ, data = imap.search(None, "FROM", f'"{daemon}"')
            if typ != "OK" or not data or not data[0]:
                continue
            for uid in data[0].split()[-max_messages:]:
                uid_s = uid.decode() if isinstance(uid, bytes) else str(uid)
                typ, fetched = imap.fetch(uid, "(RFC822)")
                if typ != "OK" or not fetched or not isinstance(fetched[0], tuple):
                    continue
                parsed = parse_raw_message(fetched[0][1])
                if daemon not in parsed["from_email"]:
                    continue
                haystack = (parsed.get("subject", "") + chr(10) + parsed.get("body_text", "")).lower()
                matched = [recipients[addr] for addr in recipients if addr in haystack]
                if not matched:
                    continue
                conv = matched[0]
                dh = dedupe_hash(account_id, uid_s, parsed.get("message_id"), parsed["subject"], parsed["from_email"])
                if conn.execute("SELECT id FROM influencer_messages WHERE dedupe_hash=?", (dh,)).fetchone():
                    duplicates += 1
                    continue
                now = utcnow()
                conn.execute(
                    """INSERT INTO influencer_messages
                    (conversation_id,direction,kind,subject,body_text,from_email,to_email,message_id_header,imap_uid,dedupe_hash,status,error,created_at,received_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (conv["id"], "inbound", "bounce", parsed["subject"], parsed["body_text"], parsed["from_email"],
                     account_email, parsed.get("message_id"), uid_s, dh, "error", "retour de distribution importé", now, now),
                )
                latest = conn.execute(
                    """SELECT id FROM influencer_messages WHERE conversation_id=? AND direction='outbound' AND kind='sent'
                    ORDER BY COALESCE(sent_at,created_at) DESC,id DESC LIMIT 1""",
                    (conv["id"],),
                ).fetchone()
                if latest:
                    conn.execute(
                        "UPDATE influencer_messages SET delivery_status='bounced',status='error',error=?,updated_at=? WHERE id=? AND delivery_status!='bounced'",
                        ("retour de distribution reçu — vérifier l'adresse avant toute nouvelle action", now, latest["id"]),
                    )
                conn.execute(
                    """UPDATE influencer_conversations SET next_action_at=NULL,next_action_type=NULL,
                    followup_stopped_reason='delivery_bounce',last_message_at=?,last_direction='inbound' WHERE id=?""",
                    (now, conv["id"]),
                )
                upsert_action(
                    conn, project_id, "verify_delivery", "Retour de distribution à vérifier",
                    influencer_id=conv.get("influencer_id"), conversation_id=conv["id"],
                    reason="un message mailer-daemon/postmaster mentionne le destinataire commercial",
                    payload={"recipient": conv["recipient_email"], "bounce_subject": parsed["subject"]}, due_at=now, source="system",
                )
                if conv.get("influencer_id"):
                    record_event(conn, project_id, conv["influencer_id"], "delivery_bounce", "retour de distribution importé", {"recipient": conv["recipient_email"]}, actor="system")
                imported += 1
        except Exception as exc:
            errors.append(f"{daemon}: {exc}")
    return imported, duplicates, errors


def sync_replies(conn, account_row: dict, project_id: str, max_per_sender: int = 10, lock_token: str | None = None) -> dict:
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
                    handle_inbound_message(conn, project_id, conv, parsed["body_text"], now)
                    imported += 1
            except Exception as exc:
                errors.append(f"{sender}: {exc}")
        try:
            b_imported, b_duplicates, b_errors = _sync_delivery_bounces(imap, conn, acc["email_address"], account_id, project_id, convs)
            imported += b_imported
            duplicates += b_duplicates
            errors.extend(b_errors)
        except Exception as exc:
            errors.append(f"retours de distribution: {exc}")
        try:
            imap.logout()
        except Exception:
            pass
        status = "completed" if not errors else "partial"
    except Exception as exc:
        status = "error"
        errors.append(str(exc))
    finished = utcnow()
    conn.execute(
        "UPDATE influencer_mail_sync_runs SET finished_at=?,status=?,imported_count=?,duplicate_count=?,error=? WHERE id=?",
        (finished, status, imported, duplicates, "; ".join(errors)[:900] or None, run_id))
    try:
        if lock_token:
            conn.execute(
                """UPDATE influencer_email_accounts SET last_sync_finished_at=?,last_sync_status=?,last_sync_error=?,sync_lock_token=NULL,sync_lock_until=NULL
                WHERE id=? AND sync_lock_token=?""",
                (finished, status, "; ".join(errors)[:900] or None, account_id, lock_token),
            )
        else:
            conn.execute(
                """UPDATE influencer_email_accounts SET last_sync_finished_at=?,last_sync_status=?,last_sync_error=?
                WHERE id=?""",
                (finished, status, "; ".join(errors)[:900] or None, account_id),
            )
    except Exception:
        pass  # colonnes absentes sur une base non migrée — la synchronisation reste utilisable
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
    video = vals["recent_video_title"]
    channel = influencer.get("channel_name") or ""
    language = (influencer.get("language") or "fr").lower()
    signature = (account or {}).get("signature") or brand.get("signature") or ""
    if language.startswith("en"):
        first = channel.split()[0] or "there"
        subject = f"Collaboration {brand.get('brand_name')} x {channel}"
        body = f"""Hi {first},

I’m part of the {brand.get('brand_name')} team ({brand.get('brand_website')}). Your channel {channel} looks closely aligned with the people our product is built for."""
        if video:
            body += f"\n\nI noticed your video “{video}”; its topic and format seem like a natural fit for an honest product collaboration."
        body += f"""

We would like to explore a simple collaboration around {brand.get('brand_name')}: an honest presentation of the product, in your usual tone and format — not an imposed advertising script.

Would you be open to discussing it? If so, I can send the details and answer any questions.

{signature}""".strip()
        return subject, body
    first = channel.split()[0] or "bonjour"
    subject = f"Collaboration {brand.get('brand_name')} x {channel}"
    body = f"""Bonjour {first},

Je suis l’équipe de {brand.get('brand_name')} ({brand.get('brand_website')}). Votre chaîne {channel} nous semble très proche de notre audience."""
    if video:
        body += f"\n\nJ’ai repéré votre vidéo « {video} » : son sujet et son format semblent naturellement compatibles avec une collaboration honnête."
    body += f"""

Nous aimerions vous proposer une collaboration simple autour de {brand.get('brand_name')}. L’objectif serait une présentation honnête du produit, avec votre ton et votre angle habituels — pas un script publicitaire imposé.

Seriez-vous ouvert·e à en discuter ? Si oui, je peux vous envoyer les détails et répondre à vos questions.

{signature}""".strip()
    return subject, body
