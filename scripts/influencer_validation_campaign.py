"""Campagne réelle de validation Influenceurs V1 (~100 chaînes).

Collecte publique bornée, sans prospection. Le script utilise le moteur du module,
persiste les profils dans Marketing Studio et conserve un journal détaillé dans
`storage/influencer-validation-report.json`. Deux analyses maximum en parallèle.
"""
from __future__ import annotations

import json
import statistics
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.db import connect
from engine.influencer_store import associate_influencer, record_event, upsert_influencer
from engine.influencer_youtube import YouTubePublicClient

REPORT = ROOT / "storage" / "influencer-validation-report.json"

NICHE = {
    "vinted": {
        "project_id": "vintalyze", "target": 50, "per_query": 20,
        "queries": [
            "Vinted achat revente", "business Vinted", "Vinted professionnel", "revendeur seconde main",
            "gagner argent Vinted", "vendre sur Vinted", "astuces Vinted", "vinted reseller",
            "reselling vinted", "vinted reselling france", "acheter revendre vinted", "vivre de vinted",
            "revente vetements vinted", "vide dressing business", "friperie en ligne", "seconde main business",
            "depop vinted reseller", "ebay vinted reselling", "vinted side hustle",
        ],
        "core": {"vinted"},
        "topic": {"vinted", "revente", "revendre", "resell", "reselling", "seconde", "main", "friperie", "dressing", "depop", "ebay", "flip", "flipping"},
    },
    "piano_fr": {
        "project_id": "pianity", "target": 25, "per_query": 20,
        "queries": [
            "apprendre le piano", "piano débutant", "tutoriel piano français", "piano facile", "cours de piano",
            "piano pour débutant", "apprendre piano facilement", "leçon de piano français", "tuto piano français",
            "piano en ligne français", "synthesia piano français", "jouer du piano débutant",
        ],
        "core": {"piano"},
        "topic": {"piano", "pianiste", "synthesia", "tutoriel", "tuto", "cours", "apprendre", "musique", "clavier"},
    },
    "piano_en": {
        "project_id": "pianity", "target": 25, "per_query": 20,
        "queries": [
            "learn piano", "piano tutorial", "synthesia piano", "piano for beginners", "easy piano tutorial",
            "piano lessons", "beginner piano lessons", "how to play piano", "piano practice", "piano chords tutorial",
            "piano songs tutorial", "synthesia tutorial",
        ],
        "core": {"piano"},
        "topic": {"piano", "synthesia", "tutorial", "lesson", "learn", "keyboard", "music", "chords"},
    },
}


def now():
    return datetime.now(timezone.utc).isoformat()


def norm_text(x):
    return (x or "").lower()


def topical_metrics(profile: dict, cfg: dict) -> dict:
    titles = [norm_text(v.get("title")) for v in profile.get("videos") or []]
    channel_text = norm_text(" ".join([profile.get("channel_name") or "", profile.get("description") or ""]))
    hit_videos = 0
    matched = set()
    for title in titles:
        hits = {t for t in cfg["topic"] if t in title}
        if hits:
            hit_videos += 1
            matched |= hits
    channel_hits = {t for t in cfg["topic"] if t in channel_text}
    matched |= channel_hits
    core = any(t in channel_text or any(t in x for x in titles) for t in cfg["core"])
    ratio = hit_videos / len(titles) if titles else 0
    topical = core and (hit_videos >= 2 or ratio >= 0.25 or len(channel_hits) >= 2)
    return {"hit_videos": hit_videos, "sampled": len(titles), "ratio": round(ratio, 2), "matched": sorted(matched), "core": core, "topical": topical}


def seed_topical(seed: dict, cfg: dict) -> int:
    text = norm_text(" ".join(str(seed.get(k) or "") for k in ("seed_video_title", "channel_name", "handle", "source_query")))
    score = sum(1 for t in cfg["topic"] if t in text)
    if any(t in text for t in cfg["core"]):
        score += 4
    return score


def update_job(conn, sid, **fields):
    if fields:
        conn.execute(f"UPDATE influencer_searches SET {','.join(k+'=?' for k in fields)} WHERE search_id=?", (*fields.values(), sid))
        conn.commit()


def collect_candidates(client, niche, cfg, target):
    seeds, seen, duplicates = [], set(), 0
    query_stats = []
    for q in cfg["queries"]:
        try:
            found = client.search_channels(q, cfg["per_query"])
        except Exception as exc:
            query_stats.append({"query": q, "error": str(exc)[:240], "seeds": 0})
            continue
        new_count = 0
        for seed in found:
            key = seed.get("channel_id") or (seed.get("handle") or seed.get("channel_url") or "").lower()
            if not key:
                continue
            if key in seen:
                duplicates += 1
                continue
            seed["topical_seed_score"] = seed_topical(seed, cfg)
            # Les graines sans aucun signal thématique sont conservées seulement en dernier recours.
            seen.add(key)
            seeds.append(seed)
            new_count += 1
        query_stats.append({"query": q, "seeds": len(found), "new": new_count})
        if len([s for s in seeds if s["topical_seed_score"] >= 4]) >= target * 2:
            break
        time.sleep(0.35)
    seeds.sort(key=lambda s: (s.get("topical_seed_score") or 0, -(s.get("rank_position") or 99)), reverse=True)
    return seeds, duplicates, query_stats


def analyze_one(seed, cfg):
    client = YouTubePublicClient(request_delay=0.12)
    start = time.monotonic()
    try:
        profile = client.get_channel_profile(
            seed.get("channel_url") or seed.get("handle") or seed.get("channel_id"),
            video_limit=8, detail_limit=2, scan_emails=True, scan_vanity=False, include_shorts=True)
        error = None
    except Exception as exc:
        profile = None
        error = str(exc)[:500]
    return seed, profile, error, round((time.monotonic() - start) * 1000)


def run_niche(niche, cfg):
    client = YouTubePublicClient(request_delay=0.12)
    print(f"[{niche}] collecte des graines…", flush=True)
    seeds, duplicate_seeds, query_stats = collect_candidates(client, niche, cfg, cfg["target"])
    candidate_count = len(seeds)
    sid = "validation-" + niche + "-" + uuid.uuid4().hex[:8]
    conn = connect()
    started = now()
    conn.execute(
        "INSERT INTO influencer_searches (search_id,project_id,status,config_json,created_at,started_at,current_step,message,total_targets) VALUES (?,?,?,?,?,?,?,?,?)",
        (sid, cfg["project_id"], "running", json.dumps({"mode": "validation_campaign", "niche": niche, "queries": cfg["queries"], "target": cfg["target"], "per_query": cfg["per_query"], "core": sorted(cfg["core"]), "topic": sorted(cfg["topic"])}, ensure_ascii=False), started, started, "analyse des chaînes", "campagne de validation V1", min(cfg["target"], candidate_count)))
    conn.commit()
    print(f"[{niche}] {candidate_count} candidats distincts, objectif {cfg['target']} analyses", flush=True)

    selected = seeds[:cfg["target"]]
    results, errors = [], []
    analyzed = retained = emails_total = relevant_count = 0
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = {pool.submit(analyze_one, seed, cfg): seed for seed in selected}
        for fut in as_completed(futures):
            seed, profile, error, elapsed = fut.result()
            analyzed += 1
            item = {
                "seed": {k: seed.get(k) for k in ("channel_name", "handle", "channel_url", "channel_id", "source_query", "seed_video_title", "topical_seed_score")},
                "elapsed_ms": elapsed, "error": error,
            }
            if error:
                errors.append(f"{seed.get('channel_name') or seed.get('channel_url')}: {error}")
                item["outcome"] = "analysis_error"
            else:
                top = topical_metrics(profile, cfg)
                subs = profile.get("subscribers")
                in_range = subs is not None and 1000 <= subs <= 100000
                topical = top["topical"]
                status = "qualified" if topical and in_range else "new" if topical else "excluded"
                conn2 = connect()
                try:
                    iid = upsert_influencer(conn2, profile)
                    score, reasons = associate_influencer(conn2, cfg["project_id"], iid, profile, seed.get("source_query"), 1000, 100000)
                    fit_note = json.dumps({"niche": niche, "topical": top, "subscriber_range_ok": in_range, "validation_status": status}, ensure_ascii=False)
                    conn2.execute("UPDATE influencer_brand_associations SET prospect_status=?,fit_notes=? WHERE project_id=? AND influencer_id=?", (status, fit_note, cfg["project_id"], iid))
                    conn2.execute(
                        "INSERT INTO influencer_search_results (search_id,influencer_id,source_query,discovery_type,seed_video_id,seed_video_title,rank_position,created_at,analysis_ms) VALUES (?,?,?,?,?,?,?,?,?)",
                        (sid, iid, seed.get("source_query"), "validation_keyword_search", seed.get("seed_video_id"), seed.get("seed_video_title"), seed.get("rank_position"), now(), elapsed))
                    record_event(conn2, cfg["project_id"], iid, "validation_analysis", f"analyse validation {niche}: {status}", {"topical": top, "in_range": in_range, "score": score})
                    conn2.commit()
                finally:
                    conn2.close()
                emails = profile.get("emails") or []
                emails_total += len(emails)
                if topical:
                    retained += 1
                if topical and score >= 40:
                    relevant_count += 1
                item.update({
                    "outcome": status, "influencer_id": iid, "channel_name": profile.get("channel_name"), "handle": profile.get("handle"),
                    "subscribers": subs, "country": profile.get("country"), "language": profile.get("language"),
                    "relevance_score": score, "topical": top, "in_subscriber_range": in_range,
                    "email_count": len(emails), "emails": [{"email": e.get("email"), "source_type": e.get("source_type"), "source_url": e.get("source_url"), "status": e.get("status") or "found"} for e in emails],
                    "stats": {"videos_sampled": profile.get("videos_sampled"), "regular": profile.get("regular_videos_count"), "shorts": profile.get("short_videos_count"), "avg_views": profile.get("avg_views"), "avg_regular_views": profile.get("avg_regular_views"), "avg_short_views": profile.get("avg_short_views"), "video_count": profile.get("video_count"), "total_views": profile.get("total_views")},
                    "collection_errors": profile.get("collection_errors") or [], "business_email_hidden": profile.get("business_email_hidden"),
                })
            results.append(item)
            update_job(conn, sid, analyzed_count=analyzed, discovered_count=retained, emails_found_count=emails_total, relevant_count=relevant_count,
                       errors_count=len(errors), errors_json=json.dumps(errors[-30:], ensure_ascii=False), progress_percent=round(100*analyzed/max(1,len(selected)),1),
                       current_step=f"analyse {analyzed}/{len(selected)}")
            print(f"[{niche}] {analyzed}/{len(selected)} {item.get('channel_name') or seed.get('channel_name')} — {item['outcome']} — {elapsed/1000:.1f}s", flush=True)

    finished = now()
    update_job(conn, sid, status="completed", finished_at=finished, progress_percent=100, current_step="terminé",
               message=f"campagne validation: {retained} profils thématiques, {emails_total} adresses collectées", errors_count=len(errors), errors_json=json.dumps(errors[-30:], ensure_ascii=False))
    conn.close()
    times = [x["elapsed_ms"] for x in results]
    return {
        "niche": niche, "project_id": cfg["project_id"], "search_id": sid, "target": cfg["target"], "candidate_count": candidate_count,
        "duplicate_seed_count": duplicate_seeds, "query_stats": query_stats, "analyzed": len(results), "errors": errors,
        "topical_count": sum(1 for x in results if x.get("topical", {}).get("topical")),
        "qualified_count": sum(1 for x in results if x.get("outcome") == "qualified"),
        "new_count": sum(1 for x in results if x.get("outcome") == "new"),
        "excluded_count": sum(1 for x in results if x.get("outcome") == "excluded"),
        "emails_total": sum(x.get("email_count") or 0 for x in results),
        "profiles_with_email": sum(1 for x in results if (x.get("email_count") or 0) > 0),
        "avg_analysis_ms": round(statistics.mean(times), 1) if times else None,
        "median_analysis_ms": round(statistics.median(times), 1) if times else None,
        "results": results,
    }


def main():
    started = time.monotonic()
    report = {"started_at": now(), "scope": "validation réelle V1 — aucune prospection envoyée", "niches": []}
    for niche, cfg in NICHE.items():
        report["niches"].append(run_niche(niche, cfg))
    report["finished_at"] = now()
    report["elapsed_seconds"] = round(time.monotonic() - started, 1)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"rapport écrit: {REPORT}", flush=True)


if __name__ == "__main__":
    main()
