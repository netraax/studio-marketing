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

BASE_URL = "https://www.vintalyze.fr"
UA = {"User-Agent": "marketing-studio-check"}


def _fetch(url: str, timeout: int = 15) -> tuple[int, str]:
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout)
        return (r.status, r.read().decode("utf-8", "ignore"))
    except urllib.error.HTTPError as e:
        return (e.code, "")
    except Exception:
        return (0, "")


def _target_path(rec: dict) -> str:
    """Meilleur effort pour la page cible — extrait du titre/detail, defaut /."""
    text = ((rec.get("title") or "") + " " + (rec.get("detail") or "")).lower()
    for path in ("/comparison", "/features", "/about-us", "/about", "/faq", "/blog"):
        if path.strip("/") in text:
            return path
    return "/"


def check_sitemap() -> dict:
    status, body = _fetch(f"{BASE_URL}/sitemap.xml")
    ok = status == 200 and ("<urlset" in body or "<sitemapindex" in body)
    return {"verified": ok if status else None,
            "explanation": f"sitemap.xml : http {status}" + (" — XML valide detecte" if ok else " — attendu : 200 + XML valide")}


def check_robots() -> dict:
    status, body = _fetch(f"{BASE_URL}/robots.txt")
    ok = status == 200 and len(body) > 10
    return {"verified": ok if status or status == 404 else None,
            "explanation": f"robots.txt : http {status}" + (" — present" if ok else "")}


def check_canonical(path: str) -> dict:
    status, html = _fetch(BASE_URL + path)
    if status != 200:
        return {"verified": False, "explanation": f"{path} : http {status} — page injoignable"}
    tags = re.findall(r'<link[^>]*rel=["\']canonical["\'][^>]*>', html, re.I)
    ok = len(tags) == 1
    return {"verified": ok,
            "explanation": f"{path} : {len(tags)} balise(s) canonical — attendu : exactement 1"}


def check_h1(path: str) -> dict:
    status, html = _fetch(BASE_URL + path)
    if status != 200:
        return {"verified": False, "explanation": f"{path} : http {status} — page injoignable"}
    n = len(re.findall(r"<h1[\s>]", html, re.I))
    return {"verified": n == 1, "explanation": f"{path} : {n} balise(s) <h1> — attendu : 1"}


def check_meta_description(path: str) -> dict:
    status, html = _fetch(BASE_URL + path)
    if status != 200:
        return {"verified": False, "explanation": f"{path} : http {status} — page injoignable"}
    m = re.search(r'<meta[^>]*name=["\']description["\'][^>]*content=["\']([^"\']*)["\']', html, re.I)
    if not m:
        return {"verified": False, "explanation": f"{path} : aucune meta description"}
    n = len(m.group(1))
    ok = 50 <= n <= 170
    return {"verified": ok, "explanation": f"{path} : meta description de {n} caracteres — attendu : 50-170"}


def check_schema(path: str) -> dict:
    status, html = _fetch(BASE_URL + path)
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


def check_page_exists(path: str) -> dict:
    status, _ = _fetch(BASE_URL + path)
    ok = status == 200
    return {"verified": ok if status else None,
            "explanation": f"{path} : http {status}" + (" — page en ligne" if ok else " — attendu : 200")}


def check_images(path: str) -> dict:
    status, html = _fetch(BASE_URL + path)
    if status != 200:
        return {"verified": False, "explanation": f"{path} : http {status} — page injoignable"}
    imgs = re.findall(r"<img[^>]*>", html, re.I)
    if not imgs:
        return {"verified": None, "explanation": f"{path} : aucune image detectee — verification non applicable"}
    with_dims = len([i for i in imgs if "width" in i.lower() and "height" in i.lower()])
    ok = with_dims == len(imgs)
    return {"verified": ok, "explanation": f"{path} : {with_dims}/{len(imgs)} images avec dimensions explicites"}


def verify_recommendation(rec: dict) -> dict:
    """Preuve adaptee au type de correction. verified=None = controle visuel requis."""
    title = (rec.get("title") or "").lower()
    detail = (rec.get("detail") or "").lower()
    atype = rec.get("action_type") or ""
    text = title + " " + detail
    path = _target_path(rec)

    if "sitemap" in text:
        r = check_sitemap()
    elif "robots" in text:
        r = check_robots()
    elif "canonical" in text:
        r = check_canonical(path)
    elif "h1" in text or "balise h" in text:
        r = check_h1(path)
    elif "schema" in text or "donnees structurees" in text or "structured" in text:
        r = check_schema(path)
    elif "meta description" in text or "metadescription" in text or ("meta" in text and "description" in text):
        r = check_meta_description(path)
    elif "image" in text and ("dimension" in text or "width" in text or "height" in text):
        r = check_images(path)
    elif atype == "new_article" or "article" in title:
        # un article publie = sa URL repond 200 — heuristique slug
        r = {"verified": None,
             "explanation": "article : verification automatique de l'URL non deterministe — controle visuel requis apres deploiement"}
    elif atype in ("edit_page", "metadata"):
        # pages existantes : verifier que la page repond + contenu present
        r = check_page_exists(path)
        r["explanation"] += " (verification generique — le contenu exact merite un controle visuel)"
    else:
        r = {"verified": None, "explanation": "verification automatique non disponible pour ce type — controle visuel requis"}
    r["type_detected"] = True
    return r
