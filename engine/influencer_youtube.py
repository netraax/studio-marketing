"""Collecte publique YouTube du module Influenceurs.

Réécriture Python/Windows des méthodes FameClaw après tests réels : les scripts
bash upstream trouvent des graines de chaînes, mais n'extraient plus correctement
les statistiques/vidéos avec le HTML YouTube actuel. Ce module utilise yt-dlp
(Unlicense) pour les métadonnées publiques et complète avec les pages /about et
les recommandations publiques. Aucun contournement de captcha/sign-in YouTube.
"""
from __future__ import annotations

import html as html_lib
import importlib.util
import json
import re
import statistics
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import requests
import subprocess
from yt_dlp import YoutubeDL

from engine.language_detect import detect_language_profile

ROOT = Path(__file__).resolve().parent.parent
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
URL_RE = re.compile(r"https?://[^\s\"'<>\\)]+")
JUNK_EMAIL_PARTS = (
    "example.", "email.com", "sentry.", "domain.", "wixpress", "placeholder", "noreply", "no-reply",
    "@google.", "@youtube.", "@gstatic.", "@ytimg.", "test@", "yourname@", "email@",
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp",
)
JUNK_DOMAINS = (
    "youtube.com", "youtu.be", "google.com", "googlevideo.com", "ggpht.com", "ytimg.com",
    "googleapis.com", "gstatic.com", "googleusercontent.com", "doubleclick.net",
    "googlesyndication.com", "googleadservices.com", "accounts.google.com", "policies.google.com",
    "w3.org", "schema.org", "mozilla.org", "opensource.org",
)

# Domaines de plateformes dont les adresses visibles appartiennent presque toujours
# à la plateforme (support/presse/confidentialité), pas au créateur. Elles ne sont
# donc pas considérées comme coordonnées professionnelles de l'influenceur.
PLATFORM_EMAIL_DOMAINS = (
    "patreon.com", "whop.com", "linktr.ee", "flowkey.com", "toneden.io", "fanlink.tv",
    "cal.com", "clip.farm", "amazon.com", "amzn.to", "bit.ly", "tinyurl.com",
    "tumblr.com", "instagram.com", "tiktok.com", "facebook.com", "twitter.com", "x.com",
    "youtube.com", "youtu.be", "discord.com", "discord.gg", "reddit.com",
)
PLACEHOLDER_DOMAINS = (
    "example.com", "exemple.com", "doe.com", "company.com", "smith.com", "email.com", "domain.com",
)
NEGATIVE_CONTEXT_PARTS = (
    "tumblr theme", "theme created by", "privacy questions", "api-services-support",
    "please respond directly to that email", "guest_email_list_placeholder", "emailplaceholder",
    "trustpilot_invitation", "recipientemail", "order_123",
)
SOCIAL_DOMAINS = (
    "instagram.com", "tiktok.com", "twitter.com", "x.com", "facebook.com", "fb.com",
    "linkedin.com", "threads.net", "snapchat.com", "pinterest.", "reddit.com", "discord.",
)
COUNT_WORDS = {
    "k": 1_000, "m": 1_000_000, "b": 1_000_000_000,
    "mille": 1_000, "millier": 1_000, "milliers": 1_000, "mil": 1_000,
    "million": 1_000_000, "millions": 1_000_000, "milliard": 1_000_000_000, "milliards": 1_000_000_000,
    "milhão": 1_000_000, "milhões": 1_000_000, "tausend": 1_000, "migliaia": 1_000,
}


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_email(value: str) -> str:
    return (value or "").strip().strip(".,;:)(").lower()


def email_domain(value: str) -> str:
    return normalize_email(value).split("@", 1)[-1]


def _domain_matches(domain: str, candidates) -> bool:
    return any(domain == d or domain.endswith("." + d) for d in candidates)


def valid_email(value: str) -> bool:
    value = normalize_email(value)
    if not value or len(value) > 254 or value.count("@") != 1:
        return False
    local, domain = value.split("@", 1)
    if not local or not domain or "." not in domain or len(domain.rsplit(".", 1)[-1]) < 2:
        return False
    if any(part in value for part in JUNK_EMAIL_PARTS):
        return False
    if _domain_matches(domain, PLACEHOLDER_DOMAINS):
        return False
    # Artefact fréquent : réseau social concaténé au TLD (`gmail.cominstagram`).
    if re.search(r"\.(com|net|org)(instagram|facebook|tiktok|twitter|youtube)$", domain):
        return False
    return bool(re.fullmatch(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}", value))


def _decode_unicode_escapes(text: str) -> str:
    # Les pages Linktree/Patreon/Flowkey embarquent souvent du JSON avec `<`.
    return re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), text or "")


def classify_email_context(addr: str, compact: str) -> tuple[str, bool]:
    """Retourne (statut, conservé) selon la confiance d'association au créateur."""
    domain = email_domain(addr)
    low = compact.lower()
    if _domain_matches(domain, PLATFORM_EMAIL_DOMAINS):
        return "invalid", False
    if any(part in low for part in NEGATIVE_CONTEXT_PARTS):
        return "invalid", False
    return "found", True


def extract_emails_with_context(text: str, source_type: str, source_url: str | None, limit: int = 12) -> list[dict]:
    found: dict[str, dict] = {}
    if not text:
        return []
    decoded = _decode_unicode_escapes(text).replace("\\n", " ").replace("\\r", " ")
    compact = re.sub(r"\s+", " ", decoded)
    for m in EMAIL_RE.finditer(compact):
        addr = normalize_email(m.group(0))
        if not valid_email(addr) or addr in found:
            continue
        context = compact[max(0, m.start()-90):min(len(compact), m.end()+90)].strip()[:220]
        status, keep = classify_email_context(addr, context)
        if not keep:
            continue
        found[addr] = {
            "email": addr,
            "email_normalized": addr,
            "source_type": source_type,
            "source_url": source_url,
            "context_snippet": context,
            "syntax_valid": True,
            "status": status,
        }
        if len(found) >= limit:
            break
    return list(found.values())


def _decode_json_string(raw: str) -> str:
    try:
        return json.loads(f'"{raw}"')
    except Exception:
        return raw.replace("\\u0026", "&").replace("\\u003d", "=").replace("\\u003f", "?")


def json_key_text(html: str, key: str) -> str | None:
    m = re.search(rf'"{re.escape(key)}":"((?:\\.|[^"\\])*)"', html)
    return _decode_json_string(m.group(1)) if m else None


def extract_yt_initial_data(html: str) -> dict | None:
    idx = html.find("ytInitialData")
    if idx < 0:
        return None
    start = html.find("{", idx)
    if start < 0:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(html[start:])
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def extract_json_ld_profile(html: str) -> dict:
    out: dict[str, Any] = {}
    for m in re.finditer(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html, re.I | re.S):
        try:
            data = json.loads(html_lib.unescape(m.group(1)).strip())
        except Exception:
            continue
        for item in data if isinstance(data, list) else [data]:
            if not isinstance(item, dict):
                continue
            entity = item.get("mainEntity") if isinstance(item.get("mainEntity"), dict) else item
            if not isinstance(entity, dict):
                continue
            for key in ("name", "description", "image", "alternateName"):
                if entity.get(key) and not out.get(key):
                    out[key] = entity[key]
            same = entity.get("sameAs") or item.get("sameAs") or []
            out["sameAs"] = [same] if isinstance(same, str) else list(same or [])
            stats = entity.get("interactionStatistic") or []
            if isinstance(stats, dict):
                stats = [stats]
            for stat in stats:
                if isinstance(stat, dict) and stat.get("userInteractionCount"):
                    try:
                        out["followers"] = int(str(stat["userInteractionCount"]).replace(",", ""))
                    except ValueError:
                        pass
    return out


def parse_count_text(text: str | None) -> tuple[int | None, str | None]:
    """Parse les compteurs localisés YouTube. Les suffixes sont des valeurs publiques arrondies."""
    if not text:
        return None, None
    original = re.sub(r"\s+", " ", text).strip()
    low = original.lower().replace("\u202f", " ").replace("\xa0", " ")
    m = re.search(r"([0-9][0-9\s.,’'\u202f\xa0]*)\s*(milliards?|millions?|mille|milliers?|milhões|milhão|tausend|migliaia|mil|[kmb])\b", low, re.I)
    if not m:
        digits = re.sub(r"\D", "", low)
        return (int(digits), original) if digits else (None, original)
    raw = re.sub(r"[\s’'\u202f\xa0]", "", m.group(1))
    suffix = m.group(2).lower()
    mult = COUNT_WORDS.get(suffix, 1)
    try:
        if mult > 1:
            normalized = raw.replace(",", ".") if raw.count(",") == 1 and "." not in raw else raw.replace(",", "")
            value = int(float(normalized) * mult)
        else:
            value = int(re.sub(r"\D", "", raw))
    except (ValueError, TypeError):
        return None, original
    return value, original


def parse_about_page(html: str) -> dict:
    data: dict[str, Any] = {}
    for key, target in (
        ("subscriberCountText", "subscribers_text"), ("videoCountText", "video_count_text"),
        ("viewCountText", "total_views_text"), ("country", "country"),
        ("canonicalChannelUrl", "canonical_url"), ("channelId", "channel_id"),
    ):
        value = json_key_text(html, key)
        if value:
            data[target] = value
    joined = re.search(r'"joinedDateText"\s*:\s*\{\s*"content":"((?:\\.|[^"\\])*)"', html)
    if joined:
        data["joined_at_text"] = _decode_json_string(joined.group(1))
    data["business_email_hidden"] = "signInForBusinessEmail" in html
    for src, dst in (("subscribers_text", "subscribers"), ("video_count_text", "video_count"), ("total_views_text", "total_views")):
        value, _ = parse_count_text(data.get(src))
        if value is not None:
            data[dst] = value
    return data


def canonicalize_url(url: str) -> str:
    return html_lib.unescape(url).strip().strip(".,;)]}").replace("\\u0026", "&").replace("\\u003d", "=").replace("\\u003f", "?")


def domain_of(url: str) -> str:
    try:
        return urllib.parse.urlsplit(url).netloc.lower().split("@")[-1].split(":")[0]
    except Exception:
        return ""


def is_junk_domain(domain: str) -> bool:
    return any(j in domain for j in JUNK_DOMAINS)


def extract_external_links(*texts: str) -> list[str]:
    urls: set[str] = set()
    for text in texts:
        if not text:
            continue
        decoded = text.replace("\\u0026", "&").replace("\\u003d", "=").replace("\\u003f", "?")
        for match in URL_RE.finditer(decoded):
            url = canonicalize_url(match.group(0))
            dom = domain_of(url)
            if dom and not is_junk_domain(dom):
                urls.add(url)
        for redir in re.finditer(r"youtube\.com/redirect\?[^\"'<>\\]+", decoded):
            qs = urllib.parse.parse_qs(urllib.parse.urlsplit("https://" + redir.group(0)).query)
            for q in qs.get("q", []):
                url = canonicalize_url(urllib.parse.unquote(q))
                dom = domain_of(url)
                if dom and not is_junk_domain(dom):
                    urls.add(url)
    return sorted(urls)


def extract_socials(*texts: str) -> dict[str, str]:
    combined = "\n".join(t for t in texts if t)
    patterns = {
        "x": r"(?:twitter\.com|x\.com)/(@?[A-Za-z0-9_]{2,30})",
        "tiktok": r"tiktok\.com/@?([A-Za-z0-9_.]{2,40})",
        "instagram": r"instagram\.com/(@?[A-Za-z0-9_.]{2,40})",
        "facebook": r"facebook\.com/([A-Za-z0-9_.-]{2,60})",
        "linkedin": r"linkedin\.com/(?:in|company)/([A-Za-z0-9_.-]{2,60})",
    }
    junk = {"share", "intent", "home", "search", "explore", "p", "reel", "privacy", "terms", "login", "signup", "help"}
    out: dict[str, str] = {}
    for platform, pattern in patterns.items():
        matches = []
        for m in re.finditer(pattern, combined, re.I):
            val = m.group(1).lstrip("@").strip("/?.,;")
            if val.lower() not in junk and len(val) > 1:
                matches.append(val)
        if matches:
            out[platform] = sorted(set(matches))[0]
    return out


def normalize_channel_input(value: str) -> str:
    value = (value or "").strip()
    if not value:
        raise ValueError("URL ou identifiant de chaîne manquant")
    if value.startswith("@"):
        return f"https://www.youtube.com/{value}"
    if re.fullmatch(r"[A-Za-z0-9_-]{2,60}", value):
        return f"https://www.youtube.com/@{value}"
    if not re.match(r"https?://", value, re.I):
        value = "https://" + value
    return value.split("?")[0].split("#")[0].rstrip("/")


def _load_fetch_page():
    path = ROOT / "adapters" / "claude_seo" / "scripts" / "fetch_page.py"
    spec = importlib.util.spec_from_file_location("marketing_studio_seo_fetch_page", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("fetch_page introuvable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.fetch_page


def scan_website_emails(start_url: str, max_pages: int = 2, delay_seconds: float = 0.2) -> tuple[list[dict], list[str]]:
    """Scan borné de pages publiques avec la protection SSRF déjà portée dans claude-seo."""
    emails: dict[str, dict] = {}
    errors: list[str] = []
    try:
        fetch_page = _load_fetch_page()
    except Exception as exc:
        return [], [f"protection SSRF indisponible: {exc}"]
    parsed = urllib.parse.urlsplit(start_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return [], [f"URL externe invalide: {start_url}"]
    base = f"{parsed.scheme}://{parsed.netloc}"
    candidates = []
    if parsed.path not in ("", "/"):
        candidates.append(start_url)
    candidates.extend([base + "/", base + "/contact", base + "/about", base + "/contact-us"])
    for url in list(dict.fromkeys(candidates))[:max_pages]:
        try:
            result = fetch_page(url, timeout=4, max_time=6, max_bytes=300_000, public_only=True)
        except Exception as exc:
            errors.append(f"{url}: {exc}")
            continue
        if result.get("error"):
            errors.append(f"{url}: {result['error']}")
            continue
        if result.get("status_code") and int(result["status_code"]) >= 400:
            continue
        for item in extract_emails_with_context(result.get("content") or "", "external_site", url):
            emails.setdefault(item["email_normalized"], item)
        time.sleep(delay_seconds)
        if emails:
            break
    return list(emails.values()), errors[:4]


def vanity_domains(handle: str | None) -> list[str]:
    if not handle:
        return []
    clean = handle.lstrip("@").lower()
    base = re.sub(r"(live|official|hq|tv|channel|yt|tube)$", "", clean) or clean
    return sorted({f"https://{base}.com", f"https://{clean}.com"})


def choose_thumbnail(thumbnails: list[dict] | None) -> tuple[str | None, str | None]:
    if not thumbnails:
        return None, None
    avatar = banner = None
    square, wide = [], []
    for t in thumbnails:
        url = t.get("url")
        if not url:
            continue
        if t.get("id") == "avatar_uncropped":
            avatar = url
        elif t.get("id") == "banner_uncropped":
            banner = url
        w, h = t.get("width") or 0, t.get("height") or 0
        if w and h and abs(w-h) <= max(2, int(w*0.08)):
            square.append(t)
        elif w >= 900:
            wide.append(t)
    if not avatar and square:
        avatar = max(square, key=lambda x: (x.get("width") or 0)*(x.get("height") or 0)).get("url")
    if not avatar:
        avatar = thumbnails[-1].get("url")
    if not banner and wide:
        banner = max(wide, key=lambda x: (x.get("width") or 0)*(x.get("height") or 0)).get("url")
    return avatar, banner


def upload_date_to_iso(value: str | None) -> str | None:
    return f"{value[:4]}-{value[4:6]}-{value[6:8]}" if value and re.fullmatch(r"\d{8}", value) else None


FR_STOPWORDS = {"le", "la", "les", "des", "une", "pour", "avec", "comment", "apprendre", "débutant", "tutoriel", "cours", "vendre", "acheter"}
EN_STOPWORDS = {"the", "and", "for", "with", "how", "learn", "tutorial", "beginner", "piano", "make", "money", "sell"}


def estimate_language(text: str) -> tuple[str | None, str]:
    """Estimation locale fr/en à partir des métadonnées publiques — jamais une certitude."""
    toks = set(re.findall(r"[a-zàâäçéèêëîïôöùûüÿñæœ']+", (text or "").lower()))
    fr = len(toks & FR_STOPWORDS)
    en = len(toks & EN_STOPWORDS)
    if fr >= 2 and fr >= en * 1.5:
        return "fr", "estimation lexicale titre/description"
    if en >= 2 and en >= fr * 1.5:
        return "en", "estimation lexicale titre/description"
    return None, "indéterminée"


class YouTubePublicClient:
    """Lecture publique YouTube, sans clé API ni contournement de protection."""

    def __init__(self, request_delay: float = 0.15):
        self.request_delay = request_delay

    def _extract(self, url: str, *, flat: bool = True, playlistend: int | None = None) -> dict:
        opts: dict[str, Any] = {
            "quiet": True, "no_warnings": True, "skip_download": True, "ignoreerrors": True,
            "extract_flat": flat, "socket_timeout": 20,
        }
        if playlistend:
            opts["playlistend"] = playlistend
        with YoutubeDL(opts) as ydl:
            data = ydl.extract_info(url, download=False)
        if not isinstance(data, dict):
            raise RuntimeError("réponse yt-dlp vide ou invalide")
        return data

    def search_channels(self, query: str, limit: int = 10) -> list[dict]:
        query = (query or "").strip()
        if not query:
            return []
        limit = max(1, min(int(limit or 10), 50))
        raw_count = min(100, max(limit * 3, 15))
        data = self._extract(f"ytsearch{raw_count}:{query}", flat=True, playlistend=raw_count)
        channels: dict[str, dict] = {}
        for entry in data.get("entries") or []:
            if not isinstance(entry, dict):
                continue
            channel_id = entry.get("channel_id")
            handle = entry.get("uploader_id") or ""
            channel_url = entry.get("channel_url") or entry.get("uploader_url")
            if handle and not channel_url:
                channel_url = f"https://www.youtube.com/{handle}"
            if not channel_id and not handle and not channel_url:
                continue
            key = channel_id or handle.lower() or channel_url
            if key in channels:
                continue
            pos = len(channels) + 1
            channels[key] = {
                "channel_id": channel_id, "handle": handle,
                "channel_name": entry.get("channel") or entry.get("uploader") or handle or channel_id,
                "channel_url": channel_url, "seed_video_id": entry.get("id"),
                "seed_video_title": entry.get("title"), "seed_video_views": entry.get("view_count"),
                "rank_position": pos, "source_query": query, "discovery_type": "keyword_search",
            }
            if len(channels) >= limit:
                break
        return list(channels.values())

    def _video_details(self, video_id: str) -> dict:
        try:
            data = self._extract(f"https://www.youtube.com/watch?v={video_id}", flat=False)
        except Exception as exc:
            return {"youtube_video_id": video_id, "detail_error": str(exc)[:240]}
        return {
            "youtube_video_id": video_id,
            "title": data.get("title"),
            "url": data.get("webpage_url") or f"https://www.youtube.com/watch?v={video_id}",
            "thumbnail_url": data.get("thumbnail"),
            "published_at": upload_date_to_iso(data.get("upload_date")),
            "duration_seconds": data.get("duration"),
            "view_count": data.get("view_count"),
            "like_count": data.get("like_count"),
            "comment_count": data.get("comment_count"),
            "description": data.get("description"),
            "tags": data.get("tags") or [],
        }

    def fetch_about_html(self, channel_url: str) -> tuple[str, str | None]:
        """Récupère /about avec curl en priorité : requests reçoit parfois la page
        de consentement YouTube hors navigateur, alors que curl obtient le HTML public."""
        url = channel_url.rstrip("/") + "/about"
        try:
            kw = {"capture_output": True, "timeout": 25}
            if hasattr(subprocess, "CREATE_NO_WINDOW"):
                kw["creationflags"] = subprocess.CREATE_NO_WINDOW
            proc = subprocess.run(
                ["curl", "-sL", url, "-H", f"User-Agent: {UA}", "--max-time", "20"], **kw,
            )
            if proc.returncode == 0 and proc.stdout:
                return proc.stdout.decode("utf-8", errors="replace"), None
        except Exception:
            pass
        try:
            res = requests.get(url, headers={"User-Agent": UA}, timeout=20)
            return (res.text if res.ok else "", None if res.ok else f"HTTP {res.status_code} sur /about")
        except requests.RequestException as exc:
            return "", str(exc)

    def _tab_entries(self, channel_url: str, tab: str, limit: int) -> tuple[dict | None, list[dict], str | None]:
        if limit <= 0:
            return None, [], None
        try:
            info = self._extract(channel_url.rstrip("/") + "/" + tab, flat=True, playlistend=limit)
            entries = [e for e in (info.get("entries") or []) if isinstance(e, dict)]
            return info, entries, None
        except Exception as exc:
            return None, [], str(exc)[:240]

    def get_channel_profile(self, channel_input: str, *, video_limit: int = 10,
                            detail_limit: int = 5, scan_emails: bool = True,
                            scan_vanity: bool = True, include_shorts: bool = True) -> dict:
        channel_url = normalize_channel_input(channel_input)
        video_limit = max(1, min(int(video_limit or 10), 24))
        regular_limit = max(1, int(round(video_limit * 0.7))) if include_shorts else video_limit
        short_limit = max(0, video_limit - regular_limit) if include_shorts else 0
        info, regular_entries, videos_error = self._tab_entries(channel_url, "videos", regular_limit)
        if info is None:
            raise RuntimeError(f"onglet vidéos illisible: {videos_error}")
        _shorts_info, short_entries, shorts_error = self._tab_entries(channel_url, "shorts", short_limit) if include_shorts else (None, [], None)
        about_html, about_error = self.fetch_about_html(channel_url)
        about = parse_about_page(about_html) if about_html else {}
        ld = extract_json_ld_profile(about_html) if about_html else {}

        channel_id = info.get("channel_id") or info.get("id") or about.get("channel_id")
        handle = info.get("uploader_id") or ld.get("alternateName") or ""
        if handle and not handle.startswith("@"):
            handle = "@" + handle.lstrip("@")
        canonical = about.get("canonical_url") or info.get("uploader_url") or channel_url
        if canonical.startswith("http://"):
            canonical = "https://" + canonical[len("http://"):]
        name = info.get("channel") or info.get("uploader") or ld.get("name") or handle or channel_id or "chaîne inconnue"
        description = info.get("description") or ld.get("description") or ""
        avatar, banner = choose_thumbnail(info.get("thumbnails") or [])
        if not avatar and ld.get("image"):
            avatar = ld["image"]

        mixed: list[tuple[dict, bool]] = []
        ri = si = 0
        while len(mixed) < video_limit and (ri < len(regular_entries) or si < len(short_entries)):
            if ri < len(regular_entries):
                mixed.append((regular_entries[ri], False)); ri += 1
            if si < len(short_entries) and len(mixed) < video_limit:
                mixed.append((short_entries[si], True)); si += 1

        videos: list[dict] = []
        for idx, (entry, from_shorts_tab) in enumerate(mixed):
            vid = entry.get("id")
            if not vid:
                continue
            url = entry.get("url") or entry.get("webpage_url") or f"https://www.youtube.com/watch?v={vid}"
            is_short = bool(from_shorts_tab or "/shorts/" in url)
            duration = entry.get("duration")
            fmt = "short" if is_short else ("short_possible" if isinstance(duration, (int, float)) and duration <= 60 else "regular")
            base = {
                "youtube_video_id": vid,
                "title": entry.get("title") or "vidéo sans titre",
                "url": url,
                "thumbnail_url": None,
                "published_at": upload_date_to_iso(entry.get("upload_date")),
                "published_text": entry.get("published_time_text"),
                "duration_seconds": duration,
                "view_count": entry.get("view_count"),
                "like_count": entry.get("like_count"),
                "comment_count": entry.get("comment_count"),
                "description": None,
                "tags": [],
                "is_short": is_short,
                "video_format": fmt,
            }
            thumbs = entry.get("thumbnails") or []
            if thumbs:
                base["thumbnail_url"] = thumbs[-1].get("url")
            if idx < detail_limit:
                detail = self._video_details(vid)
                for key, value in detail.items():
                    if key not in ("is_short", "video_format") and value is not None:
                        base[key] = value
                if base.get("video_format") == "regular" and isinstance(base.get("duration_seconds"), (int, float)) and base["duration_seconds"] <= 60:
                    base["video_format"] = "short_possible"
                time.sleep(self.request_delay)
            if not base.get("thumbnail_url"):
                base["thumbnail_url"] = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
            videos.append(base)

        def stat_subset(items):
            vals = [v["view_count"] for v in items if isinstance(v.get("view_count"), int)]
            return (round(sum(vals)/len(vals), 1) if vals else None, len(vals))
        views = [v["view_count"] for v in videos if isinstance(v.get("view_count"), int)]
        avg_regular, regular_count = stat_subset([v for v in videos if not v.get("is_short")])
        avg_short, short_count = stat_subset([v for v in videos if v.get("is_short")])
        published = sorted((v["published_at"] for v in videos if v.get("published_at")), reverse=True)
        external_links = extract_external_links(description, about_html)
        for link in ld.get("sameAs") or []:
            if isinstance(link, str) and link.startswith("http"):
                external_links.append(link)
        external_links = sorted(set(external_links))
        socials = extract_socials(description, about_html)
        langinfo=detect_language_profile({"channel_description":description,"video_titles":chr(10).join(v.get("title") or "" for v in videos),"video_descriptions":chr(10).join(v.get("description") or "" for v in videos)},info.get("language") or info.get("audio_language"))
        language,language_method=langinfo.get("language"),langinfo.get("method")

        emails: list[dict] = []
        email_errors: list[str] = []
        if scan_emails:
            by_addr: dict[str, dict] = {}
            for item in extract_emails_with_context(description, "youtube_description", canonical):
                by_addr.setdefault(item["email_normalized"], item)
            for item in extract_emails_with_context(about_html, "youtube_page", canonical.rstrip("/") + "/about"):
                by_addr.setdefault(item["email_normalized"], item)
            scanned_domains = set()
            website_links = []
            for link in external_links:
                dom = domain_of(link)
                if not dom or dom in scanned_domains or any(sd in dom for sd in SOCIAL_DOMAINS):
                    continue
                scanned_domains.add(dom)
                website_links.append(link)
                if len(website_links) >= 2:
                    break
            for link in website_links:
                found, errors = scan_website_emails(link)
                email_errors.extend(errors)
                for item in found:
                    by_addr.setdefault(item["email_normalized"], item)
            if scan_vanity and handle:
                existing_domains = {domain_of(x) for x in external_links}
                for candidate in vanity_domains(handle):
                    if domain_of(candidate) in existing_domains or domain_of(candidate) in scanned_domains:
                        continue
                    found, errors = scan_website_emails(candidate, max_pages=2)
                    email_errors.extend(errors)
                    for item in found:
                        item["source_type"] = "vanity_domain_guess"
                        item["status"] = "to_verify"
                        by_addr.setdefault(item["email_normalized"], item)
                    break
            emails = list(by_addr.values())

        errors = []
        if about_error:
            errors.append(f"/about indisponible: {about_error}")
        if shorts_error and include_shorts and short_limit:
            errors.append(f"onglet shorts illisible ou absent: {shorts_error}")
        errors.extend(email_errors)
        return {
            "youtube_channel_id": channel_id, "handle": handle, "channel_name": name,
            "channel_url": canonical or channel_url, "description": description,
            "avatar_url": avatar, "banner_url": banner,
            "subscribers": about.get("subscribers") or ld.get("followers"),
            "subscribers_text": about.get("subscribers_text") or (str(ld.get("followers")) if ld.get("followers") else None),
            "video_count": about.get("video_count"), "video_count_text": about.get("video_count_text"),
            "total_views": about.get("total_views"), "total_views_text": about.get("total_views_text"),
            "country": about.get("country"), "language": language, "language_method": language_method,
            "language_secondary":langinfo.get("secondary") or [],"language_confidence":langinfo.get("confidence"),"language_sources":{"sources":langinfo.get("sources") or [],"scores":langinfo.get("scores"),"evidence":langinfo.get("evidence")},"language_analyzed_at":utcnow(),
            "joined_at_text": about.get("joined_at_text"),
            "verified": bool(info.get("channel_is_verified")), "topics": info.get("tags") or [],
            "external_links": external_links, "socials": socials,
            "last_video_published_at": published[0] if published else None,
            "avg_views": round(sum(views)/len(views), 1) if views else None,
            "median_views": float(statistics.median(views)) if views else None,
            "min_views": min(views) if views else None, "max_views": max(views) if views else None,
            "videos_sampled": len(views), "regular_videos_count": regular_count, "short_videos_count": short_count,
            "avg_regular_views": avg_regular, "avg_short_views": avg_short,
            "videos": videos, "emails": emails,
            "business_email_hidden": bool(about.get("business_email_hidden")),
            "collection_errors": errors, "data_nature": "real", "collected_at": utcnow(),
        }

    def find_related_channels(self, channel_input: str, *, max_results: int = 10, video_limit: int = 8) -> tuple[list[dict], list[str]]:
        """Chaînes proches via les recommandations publiques des vidéos les plus vues.

        Méthode réelle mais heuristique : fréquence d'apparition dans les recommandations
        YouTube hors connexion, pas une certitude de similarité éditoriale.
        """
        errors: list[str] = []
        channel_url = normalize_channel_input(channel_input)
        try:
            info = self._extract(channel_url.rstrip("/") + "/videos", flat=True, playlistend=video_limit)
        except Exception as exc:
            return [], [f"chaîne source illisible: {exc}"]
        entries = [e for e in (info.get("entries") or []) if isinstance(e, dict) and e.get("id")]
        entries.sort(key=lambda e: e.get("view_count") or 0, reverse=True)
        source_handle = (info.get("uploader_id") or "").lower().lstrip("@")
        source_id = info.get("channel_id") or info.get("id")
        counts: dict[str, dict] = {}
        for entry in entries[:3]:
            vid = entry["id"]
            try:
                res = requests.get(f"https://www.youtube.com/watch?v={vid}", headers={"User-Agent": UA}, timeout=20)
                if not res.ok:
                    errors.append(f"vidéo {vid}: HTTP {res.status_code}")
                    continue
                initial = extract_yt_initial_data(res.text)
                if not initial:
                    errors.append(f"vidéo {vid}: ytInitialData illisible")
                    continue
                for rec in iter_byline_channels(initial):
                    handle = (rec.get("handle") or "").lower().lstrip("@")
                    cid = rec.get("channel_id")
                    if not handle or handle == source_handle or (source_id and cid == source_id):
                        continue
                    key = cid or handle
                    item = counts.setdefault(key, {
                        "channel_id": cid, "handle": "@" + handle,
                        "channel_name": rec.get("channel_name") or "@" + handle,
                        "channel_url": f"https://www.youtube.com/@{handle}",
                        "frequency": 0, "seed_video_id": vid, "seed_video_title": entry.get("title"),
                        "discovery_type": "similar_channel",
                    })
                    item["frequency"] += 1
            except requests.RequestException as exc:
                errors.append(f"vidéo {vid}: {exc}")
            time.sleep(self.request_delay)
        ranked = sorted(counts.values(), key=lambda x: x["frequency"], reverse=True)[:max_results]
        for i, item in enumerate(ranked, 1):
            item["rank_position"] = i
        return ranked, errors


def iter_byline_channels(obj: Any) -> Iterable[dict]:
    if isinstance(obj, dict):
        byline = obj.get("shortBylineText") or obj.get("longBylineText")
        if isinstance(byline, dict):
            runs = byline.get("runs") or []
            if runs and isinstance(runs[0], dict):
                nav = runs[0].get("navigationEndpoint") or {}
                browse = nav.get("browseEndpoint") or {}
                base = browse.get("canonicalBaseUrl") or ""
                handle = base[2:] if base.startswith("/@") else ""
                if handle:
                    yield {"channel_name": runs[0].get("text"), "channel_id": browse.get("browseId"), "handle": handle}
        for value in obj.values():
            yield from iter_byline_channels(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from iter_byline_channels(value)
