"""Détection linguistique locale du module Influenceurs.

Sans API externe. L'algorithme exploite les mots-outils dans plusieurs sources et
conserve l'indétermination lorsque le texte est insuffisant (ex. titres de morceaux).
"""
from __future__ import annotations

import re

LEXICON = {
    "fr": {"le","la","les","des","une","dans","pour","avec","sur","vous","nous","comment","apprendre","cours","tutoriel","débutant","jouer","vendre","acheter","argent","business","vidéo","chaîne","gratuit","meilleur","astuce","pourquoi","faire","votre","notre","être","avoir","plus","très"},
    "en": {"the","and","for","with","you","your","how","learn","tutorial","beginner","play","make","money","business","video","channel","today","free","best","tips","why","what","this","that","easy","guide","review","reselling"},
    "es": {"el","la","los","las","una","para","con","como","aprender","curso","tutorial","dinero","negocio","video","canal","hoy","gratis","mejor","muy"},
    "de": {"der","die","das","und","für","mit","wie","lernen","tutorial","anfänger","geld","video","kanal","heute","kostenlos","beste","mehr","sehr"},
}
WEIGHTS = {"channel_description": 3.0, "video_titles": 2.2, "video_descriptions": 2.4, "youtube_metadata": 4.0, "website": 2.0}


def tokens(text: str) -> list[str]:
    return [w for w in re.split(r"[^\wàâäçéèêëîïôöùûüÿñæœ]+", (text or "").lower()) if len(w) >= 2]


def detect_language_profile(sources: dict[str, str], metadata_language: str | None = None) -> dict:
    scores = {k: 0.0 for k in LEXICON}
    evidence = {k: 0 for k in LEXICON}
    used: list[str] = []
    for source, text in (sources or {}).items():
        if not text or len(text.strip()) < 12:
            continue
        toks = tokens(text)
        if not toks:
            continue
        local = {}
        for lang, lex in LEXICON.items():
            hits = sum(1 for t in toks if t in lex)
            if lang == "fr":
                hits += sum(1 for t in toks if any(ch in t for ch in "àâçéèêëîïôùû")) * .35
            if hits:
                local[lang] = hits
        if not local:
            continue
        used.append(source)
        weight = WEIGHTS.get(source, 1.0)
        density_norm = max(8, len(toks) * .18)
        for lang, hits in local.items():
            density = min(1.0, hits / density_norm)
            scores[lang] += weight * hits * density
            evidence[lang] += int(hits)
    if metadata_language:
        ml = metadata_language.lower()[:2]
        if ml in scores:
            scores[ml] += WEIGHTS["youtube_metadata"]
            evidence[ml] += 2
            if "youtube_metadata" not in used:
                used.append("youtube_metadata")
    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    best, bs = ranked[0]
    second, ss = ranked[1]
    if bs < 7 or sum(scores.values()) < 10:
        return {"language": None, "secondary": [], "confidence": 0, "sources": used, "method": "insufficient local lexical evidence", "scores": scores, "evidence": evidence}
    margin = (bs - ss) / bs if bs else 0
    confidence = round(min(96, max(25, 28 + bs * 2.2 + margin * 34)))
    if confidence < 42:
        return {"language": None, "secondary": [], "confidence": confidence, "sources": used, "method": "low-confidence local lexical detection", "scores": scores, "evidence": evidence}
    secondary = []
    if ss >= 7 and ss / bs >= .48:
        secondary.append(second)
        confidence = max(35, confidence - 8)
    return {"language": best, "secondary": secondary, "confidence": confidence, "sources": used, "method": "weighted local lexical detection", "scores": scores, "evidence": evidence}
