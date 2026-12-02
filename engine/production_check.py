"""Verification REELLE de corrections en production — adaptee au type de correction.

Chaque type de recommandation a sa propre preuve verifiable sur le site en ligne.
Jamais de speculation : si la verification automatique n'est pas possible pour
un type, le resultat est honnetement None (controle visuel requis).
"""
from __future__ import annotations

import json
import re
import urllib.request
import urllib.error

from urllib.parse import urlsplit, urljoin


def project_site(project_id: str) -> str:
    from dashboard.backend.settings import load_config
    cfg = load_config(project_id)
    if not cfg or cfg.get("project_id") != project_id:
        raise ValueError("configuration projet inconnue")
    url = (cfg.get("site_url") or "").rstrip("/")
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.port not in (None, 443) or parts.path or parts.query or parts.fragment:
        raise ValueError("origine HTTPS projet non configuree")
    return url


class SameOriginRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urlsplit(req.full_url), urlsplit(urljoin(req.full_url, newurl))
        if new.scheme != "https" or old.hostname != new.hostname or new.port not in (None, 443) or new.username or new.password:
            raise ValueError("redirection hors origine projet")
        return super().redirect_request(req, fp, code, msg, headers, newurl)

UA = {"User-Agent": "marketing-studio-check"}


def _fetch(url: str, timeout: int = 15) -> tuple[int, str]:
    try:
        opener = urllib.request.build_opener(SameOriginRedirect())
        with opener.open(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
            return (r.status, r.read(2_000_000).decode("utf-8", "ignore"))
    except urllib.error.HTTPError as e:
        return (e.code, "")
    except Exception:
        return (0, "")


def _target_path(rec: dict, base_url: str) -> str | None:
    """Only explicit same-origin target; no guessed homepage."""
    raw = rec.get("page_url")
    if not isinstance(raw, str) or not raw.strip():
        # replie deterministe : le detail des recommandations porte souvent un
        # marqueur explicite "Page : <url>" — ce n'est pas une deduction, c'est
        # la cible declaree par la recommandation elle-meme
        m = re.search(r"page\s*:\s*(https?://\S+|/\S*)", (rec.get("detail") or ""), re.I)
        if m:
            raw = m.group(1).rstrip(".,;")
    if not isinstance(raw, str) or raw.startswith("//"):
        return None
    if not raw.startswith("/") and not raw.startswith("https://"):
        return None
    parsed = urlsplit(urljoin(base_url + "/", raw))
    base = urlsplit(base_url)
    if (parsed.scheme != "https" or parsed.hostname != base.hostname
            or parsed.port not in (None, 443) or parsed.username or parsed.password):
        return None
    return (parsed.path or "/") + ("?" + parsed.query if parsed.query else "")


def check_sitemap(base_url: str) -> dict:
    status, body = _fetch(f"{base_url}/sitemap.xml")
    ok = status == 200 and ("<urlset" in body or "<sitemapindex" in body)
    return {"verified": ok if status else None,
            "explanation": f"sitemap.xml : http {status}" + (" — XML valide detecte" if ok else " — attendu : 200 + XML valide")}


def check_robots(base_url: str) -> dict:
    status, body = _fetch(f"{base_url}/robots.txt")
    ok = status == 200 and len(body) > 10
    return {"verified": ok if status or status == 404 else None,
            "explanation": f"robots.txt : http {status}" + (" — present" if ok else "")}


def check_canonical(base_url: str, path: str) -> dict:
    status, html = _fetch(base_url + path)
    if status != 200:
        return {"verified": False, "explanation": f"{path} : http {status} — page injoignable"}
    tags = re.findall(r'<link[^>]*rel=["\']canonical["\'][^>]*>', html, re.I)
    ok = len(tags) == 1
    return {"verified": ok,
            "explanation": f"{path} : {len(tags)} balise(s) canonical — attendu : exactement 1"}


def check_h1(base_url: str, path: str) -> dict:
    status, html = _fetch(base_url + path)
    if status != 200:
        return {"verified": False, "explanation": f"{path} : http {status} — page injoignable"}
    n = len(re.findall(r"<h1[\s>]", html, re.I))
    return {"verified": n == 1, "explanation": f"{path} : {n} balise(s) <h1> — attendu : 1"}


def check_meta_description(base_url: str, path: str) -> dict:
    status, html = _fetch(base_url + path)
    if status != 200:
        return {"verified": False, "explanation": f"{path} : http {status} — page injoignable"}
    m = re.search(r'<meta[^>]*name=["\']description["\'][^>]*content=["\']([^"\']*)["\']', html, re.I)
    if not m:
        return {"verified": False, "explanation": f"{path} : aucune meta description"}
    n = len(m.group(1))
    ok = 50 <= n <= 170
    return {"verified": ok, "explanation": f"{path} : meta description de {n} caracteres — attendu : 50-170"}


def check_schema(base_url: str, path: str) -> dict:
    status, html = _fetch(base_url + path)
    if status != 200:
        return {"verified": False, "explanation": f"{path} : http {status} — page injoignable"}
    blocks = re.findall(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html, re.I | re.S)
    valid = 0
    for b in blocks:
        try:
            json.loads(b)
            valid += 1
        except Exception:
            pass
    ok = valid > 0
    return {"verified": ok, "explanation": f"{path} : {valid} bloc(s) schema.org valide(s) sur {len(blocks)} detecte(s)"}


def check_page_exists(base_url: str, path: str) -> dict:
    status, _ = _fetch(base_url + path)
    ok = status == 200
    return {"verified": ok if status else None,
            "explanation": f"{path} : http {status}" + (" — page en ligne" if ok else " — attendu : 200")}


def check_images(base_url: str, path: str) -> dict:
    status, html = _fetch(base_url + path)
    if status != 200:
        return {"verified": False, "explanation": f"{path} : http {status} — page injoignable"}
    imgs = re.findall(r"<img[^>]*>", html, re.I)
    if not imgs:
        return {"verified": None, "explanation": f"{path} : aucune image detectee — verification non applicable"}
    with_dims = len([i for i in imgs if "width" in i.lower() and "height" in i.lower()])
    ok = with_dims == len(imgs)
    return {"verified": ok, "explanation": f"{path} : {with_dims}/{len(imgs)} images avec dimensions explicites"}


def verify_recommendation(rec: dict, *, project_id: str) -> dict:
    """Preuve adaptee au type de correction. verified=None = controle visuel requis."""
    title = (rec.get("title") or "").lower()
    detail = (rec.get("detail") or "").lower()
    atype = rec.get("action_type") or ""
    text = title + " " + detail
    if rec.get("project_id") != project_id:
        return {"verified": None, "explanation": "recommandation hors projet"}
    base_url = project_site(project_id)
    path = _target_path(rec, base_url)

    if "sitemap" in text:
        r = check_sitemap(base_url)
    elif "robots" in text:
        r = check_robots(base_url)
    elif not path:
        r = {"verified": None, "explanation": "page cible explicite non attestee — controle manuel requis"}
    elif "canonical" in text:
        r = check_canonical(base_url, path)
    elif "h1" in text or "balise h" in text:
        r = check_h1(base_url, path)
    elif "schema" in text or "donnees structurees" in text or "structured" in text:
        r = check_schema(base_url, path)
    elif "meta description" in text or "metadescription" in text or ("meta" in text and "description" in text):
        r = check_meta_description(base_url, path)
    elif "image" in text and ("dimension" in text or "width" in text or "height" in text):
        r = check_images(base_url, path)
    elif atype == "new_article" or "article" in title:
        # un article publie = sa URL repond 200 — heuristique slug
        r = {"verified": None,
             "explanation": "article : verification automatique de l'URL non deterministe — controle visuel requis apres deploiement"}
    elif atype in ("edit_page", "metadata"):
        # pages existantes : verifier que la page repond + contenu present
        r = {"verified": None, "explanation": "contenu exact a verifier manuellement — une reponse HTTP 200 ne prouve pas la correction"}
    else:
        r = {"verified": None, "explanation": "verification automatique non disponible pour ce type — controle visuel requis"}
    r["type_detected"] = True
    r["site_url"] = base_url
    return r
