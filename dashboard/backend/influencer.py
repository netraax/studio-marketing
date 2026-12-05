"""Routes Influenceurs — recherche réelle, fiches, multimarque et messagerie manuelle."""
import csv
import io
import json
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel

from engine.db import connect
from engine.influencer_mail import (accountSecrets, encrypt_secret, local_assist_draft, render_template,
                                    send_message, sync_replies, template_values, test_account)
from engine.influencer_crm import (audit_send, begin_send, finish_send_error, finish_send_success,
                                   valid_recipient, validate_draft)
from engine.influencer_store import (associate_influencer, decode_json_fields, influencer_profile_config,
                                     record_event, upsert_influencer, utcnow, get_language_settings)
from engine.influencer_youtube import YouTubePublicClient, normalize_channel_input, scan_website_emails, valid_email

SEARCH_THREADS: dict[str, threading.Thread] = {}
client = YouTubePublicClient()


def rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def row(conn, sql, params=()):
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None


def update_search(search_id, **fields):
    conn = connect()
    try:
        if fields:
            conn.execute(f"UPDATE influencer_searches SET {','.join(k+'=?' for k in fields)} WHERE search_id=?", (*fields.values(), search_id))
            conn.commit()
    finally:
        conn.close()


def event(project_id, influencer_id, typ, summary, detail=None):
    conn = connect()
    try:
        record_event(conn, project_id, influencer_id, typ, summary, detail)
        conn.commit()
    finally:
        conn.close()


def search_cancelled(search_id):
    conn = connect()
    try:
        r = conn.execute("SELECT cancel_requested FROM influencer_searches WHERE search_id=?", (search_id,)).fetchone()
        return bool(r and r["cancel_requested"])
    finally:
        conn.close()


def pass_filters(profile, cfg):
    subs = profile.get("subscribers")
    if cfg.get("min_subscribers") is not None and (subs is None or subs < int(cfg["min_subscribers"])):
        return False, "abonnés sous le minimum ou indisponibles"
    if cfg.get("max_subscribers") is not None and (subs is None or subs > int(cfg["max_subscribers"])):
        return False, "abonnés au-dessus du maximum ou indisponibles"
    if cfg.get("min_avg_views") is not None and (profile.get("avg_views") is None or profile["avg_views"] < float(cfg["min_avg_views"])):
        return False, "vues moyennes insuffisantes ou indisponibles"
    if cfg.get("country") and (profile.get("country") or "").lower() != str(cfg["country"]).lower():
        return False, "pays différent ou indisponible"
    lang_targets=[str(x).lower() for x in (cfg.get("target_languages") or ([] if not cfg.get("language") else [cfg.get("language")]))]
    lang=(profile.get("language") or "").lower() or None
    secondary=[str(x).lower() for x in (profile.get("language_secondary") or [])]
    if lang_targets and not (lang in lang_targets or any(x in lang_targets for x in secondary)):
        return False, "langue différente ou indéterminée"
    if cfg.get("recent_days"):
        last = profile.get("last_video_published_at")
        try:
            age = (datetime.now(timezone.utc).date() - datetime.fromisoformat(last).date()).days if last else 99999
        except ValueError:
            age = 99999
        if age > int(cfg["recent_days"]):
            return False, "activité insuffisamment récente ou date indisponible"
    return True, ""


def collect_seed_channels(cfg):
    seeds = []
    errors = []
    mode = cfg.get("mode") or "query"
    target = max(1, min(int(cfg.get("target_count") or 10), 50))
    if mode == "direct":
        value = cfg.get("channel_url")
        if not value:
            raise ValueError("URL de chaîne manquante")
        seeds.append({"channel_url": normalize_channel_input(value), "discovery_type": "direct_channel", "source_query": value, "rank_position": 1})
    elif mode == "similar":
        per = max(1, target // max(1, len(cfg.get("similar_channels") or [])))
        for source in cfg.get("similar_channels") or []:
            found, errs = client.find_related_channels(source, max_results=per)
            errors.extend(errs)
            seeds.extend(found)
    else:
        queries = list(cfg.get("queries") or [])
        if mode == "site" or cfg.get("use_brand_context"):
            brand = influencer_profile_config(cfg["project_id"])
            for q in brand.get("keywords") or []:
                if q not in queries:
                    queries.append(q)
        if not queries:
            raise ValueError("aucune requête de recherche")
        per = max(1, target // len(queries) + (1 if target % len(queries) else 0))
        for q in queries:
            try:
                seeds.extend(client.search_channels(q, per))
            except Exception as exc:
                errors.append(f"{q}: {exc}")
    # déduplique les graines avant analyse
    out, seen = [], set()
    for s in seeds:
        key = s.get("channel_id") or (s.get("handle") or s.get("channel_url") or "").lower()
        if key and key not in seen:
            seen.add(key)
            out.append(s)
    return out[:target], errors


def run_search(search_id, project_id, cfg):
    conn = connect()
    errors = []
    try:
        update_search(search_id, status="running", started_at=utcnow(), current_step="collecte des chaînes candidates", message="recherche YouTube en cours")
        seeds, errors = collect_seed_channels(cfg)
        total = len(seeds)
        update_search(search_id, total_targets=total, progress_percent=2 if total else 100,
                      errors_count=len(errors), errors_json=json.dumps(errors, ensure_ascii=False), current_step="analyse des chaînes")
        if not total:
            raise RuntimeError("aucune chaîne candidate réelle trouvée")
        discovered = analyzed = email_count = relevant = 0
        for idx, seed in enumerate(seeds, 1):
            if search_cancelled(search_id):
                update_search(search_id, status="cancelled", finished_at=utcnow(), message="recherche arrêtée par l'utilisateur")
                return
            update_search(search_id, current_step=f"analyse {idx}/{total}: {seed.get('channel_name') or seed.get('channel_url')}")
            try:
                profile = client.get_channel_profile(
                    seed.get("channel_url") or seed.get("handle") or seed.get("channel_id"),
                    video_limit=int(cfg.get("video_count") or 10), detail_limit=int(cfg.get("detail_count") or 4),
                    scan_emails=bool(cfg.get("scan_emails", True)), scan_vanity=bool(cfg.get("scan_vanity", True)))
            except Exception as exc:
                errors.append(f"{seed.get('channel_name') or seed.get('channel_url')}: {exc}")
                analyzed += 1
                update_search(search_id, analyzed_count=analyzed, errors_count=len(errors), errors_json=json.dumps(errors[-30:], ensure_ascii=False),
                              progress_percent=2+95*idx/max(1,total))
                continue
            ok, why = pass_filters(profile, cfg)
            score = 0
            conn = connect()
            try:
                iid = upsert_influencer(conn, profile)
                score, reasons = associate_influencer(conn, project_id, iid, profile, seed.get("source_query"), cfg.get("min_subscribers"), cfg.get("max_subscribers"))
                conn.execute(
                    "INSERT INTO influencer_search_results (search_id,influencer_id,source_query,discovery_type,seed_video_id,seed_video_title,rank_position,created_at) VALUES (?,?,?,?,?,?,?,?)",
                    (search_id, iid, seed.get("source_query"), seed.get("discovery_type") or cfg.get("mode") or "query", seed.get("seed_video_id"), seed.get("seed_video_title"), seed.get("rank_position"), utcnow()))
                if not ok:
                    record_event(conn, project_id, iid, "filtered_out", f"profil écarté par les filtres: {why}", {"reason": why})
                if cfg.get("min_score") is not None and score < int(cfg["min_score"]):
                    ok = False
                    why = "score de pertinence sous le seuil"
                if cfg.get("require_email") and not profile.get("emails"):
                    ok = False
                    why = "aucune adresse e-mail publique trouvée"
                conn.commit()
            finally:
                conn.close()
            if ok:
                discovered += 1
                if score >= int(cfg.get("relevant_threshold") or 40):
                    relevant += 1
            analyzed += 1
            email_count += len(profile.get("emails") or [])
            update_search(search_id, discovered_count=discovered, analyzed_count=analyzed, emails_found_count=email_count,
                          relevant_count=relevant, errors_count=len(errors), errors_json=json.dumps(errors[-30:], ensure_ascii=False),
                          progress_percent=min(98, 2+96*idx/max(1,total)))
        update_search(search_id, status="completed", finished_at=utcnow(), progress_percent=100, current_step="terminé",
                      message=f"{discovered} profils retenus, {email_count} adresses collectées", errors_count=len(errors), errors_json=json.dumps(errors[-30:], ensure_ascii=False))
    except Exception as exc:
        errors.append(str(exc))
        update_search(search_id, status="error", finished_at=utcnow(), error=str(exc), errors_count=len(errors), errors_json=json.dumps(errors[-30:], ensure_ascii=False))
    finally:
        SEARCH_THREADS.pop(search_id, None)


def register_influencer_routes(app):
    # ---------- recherche / dashboard ----------
    class SearchIn(BaseModel):
        mode: str = "query"
        queries: list[str] = []
        similar_channels: list[str] = []
        channel_url: str | None = None
        target_count: int = 10
        video_count: int = 10
        detail_count: int = 4
        scan_emails: bool = True
        scan_vanity: bool = True
        min_subscribers: int | None = None
        max_subscribers: int | None = None
        min_avg_views: float | None = None
        country: str | None = None
        language: str | None = None
        target_languages: list[str] = []
        require_email: bool = False
        min_score: int | None = None
        relevant_threshold: int = 40
        recent_days: int | None = None
        preset_name: str | None = None
        use_brand_context: bool = False

    @app.post("/api/influencers/searches")
    def create_search(inp: SearchIn, project_id: str):
        cfg = inp.model_dump()
        cfg["project_id"] = project_id
        sid = uuid.uuid4().hex[:12]
        conn = connect()
        try:
            conn.execute("INSERT INTO influencer_searches (search_id,project_id,status,config_json,created_at,current_step,message) VALUES (?,?,?,?,?,?,?)",
                         (sid, project_id, "pending", json.dumps(cfg, ensure_ascii=False), utcnow(), "en file d'attente", "recherche créée"))
            if inp.preset_name:
                now = utcnow()
                conn.execute("INSERT INTO influencer_search_presets (project_id,name,config_json,created_at,updated_at) VALUES (?,?,?,?,?) ON CONFLICT(project_id,name) DO UPDATE SET config_json=excluded.config_json,updated_at=excluded.updated_at",
                             (project_id, inp.preset_name, json.dumps(cfg, ensure_ascii=False), now, now))
            conn.commit()
        finally:
            conn.close()
        t = threading.Thread(target=run_search, args=(sid, project_id, cfg), daemon=True, name=f"influencer-search-{sid}")
        SEARCH_THREADS[sid] = t
        t.start()
        return {"search_id": sid, "status": "pending"}

    @app.get("/api/influencers/searches")
    def list_searches(project_id: str, limit: int = 20):
        conn = connect()
        try:
            return {"items": [decode_json_fields(r) for r in rows(conn, "SELECT * FROM influencer_searches WHERE project_id=? ORDER BY created_at DESC LIMIT ?", (project_id, min(limit,100)))]}
        finally: conn.close()

    @app.get("/api/influencers/searches/{sid}")
    def get_search(sid: str, project_id: str):
        conn = connect()
        try:
            d = row(conn, "SELECT * FROM influencer_searches WHERE search_id=? AND project_id=?", (sid, project_id))
            if not d: raise HTTPException(404, "recherche introuvable")
            return decode_json_fields(d)
        finally: conn.close()

    @app.post("/api/influencers/searches/{sid}/cancel")
    def cancel_search(sid: str, project_id: str):
        conn = connect()
        try:
            cur = conn.execute("UPDATE influencer_searches SET cancel_requested=1 WHERE search_id=? AND project_id=? AND status IN ('pending','running')", (sid, project_id))
            conn.commit()
            if not cur.rowcount: raise HTTPException(404, "recherche inactive ou introuvable")
            return {"ok": True, "note": "arrêt coopératif demandé"}
        finally: conn.close()

    @app.get("/api/influencers/presets")
    def presets(project_id: str):
        conn = connect()
        try: return {"items": [decode_json_fields(r) for r in rows(conn, "SELECT * FROM influencer_search_presets WHERE project_id=? ORDER BY name", (project_id,))]}
        finally: conn.close()

    @app.get("/api/influencers/overview")
    def overview(project_id: str):
        conn = connect()
        try:
            base = "FROM influencer_brand_associations a JOIN influencers i ON i.id=a.influencer_id WHERE a.project_id=?"
            total = conn.execute("SELECT COUNT(*) c "+base, (project_id,)).fetchone()["c"]
            emails = conn.execute("SELECT COUNT(DISTINCT a.influencer_id) c "+base+" AND EXISTS (SELECT 1 FROM influencer_emails e WHERE e.influencer_id=a.influencer_id AND e.syntax_valid=1 AND COALESCE(e.status,'found')!='invalid')", (project_id,)).fetchone()["c"]
            relevant = conn.execute("SELECT COUNT(*) c "+base+" AND COALESCE(a.relevance_score,0)>=40 AND a.archived=0", (project_id,)).fetchone()["c"]
            contacted = conn.execute("SELECT COUNT(*) c "+base+" AND a.prospect_status IN ('contacted','replied')", (project_id,)).fetchone()["c"]
            replies = conn.execute("SELECT COUNT(*) c "+base+" AND a.prospect_status='replied'", (project_id,)).fetchone()["c"]
            return {"total":total,"with_email":emails,"relevant":relevant,"contacted":contacted,"replies":replies,
                    "email_rate": round(100*emails/total,1) if total else 0,"response_rate": round(100*replies/contacted,1) if contacted else 0}
        finally: conn.close()

    @app.get("/api/influencers")
    def list_influencers(project_id: str, q: str = "", status: str = "", has_email: str = "", favorite: str = "", archived: str = "0",
                         min_score: int | None = None, languages: str = "", country: str = "", min_language_confidence: int | None = None, include_unknown_language: str = "1", search_id: str = "", sort: str = "updated", direction: str = "desc", page: int = 1, per_page: int = 25):
        allowed = {"name":"i.channel_name","subscribers":"i.subscribers","videos":"i.video_count","avg":"i.avg_views","score":"a.relevance_score","updated":"i.last_analyzed_at","last":"i.last_video_published_at","status":"a.prospect_status"}
        order = allowed.get(sort, "i.last_analyzed_at")
        direction = "ASC" if direction.lower() == "asc" else "DESC"
        where = ["a.project_id=?"]
        params: list[Any] = [project_id]
        if q:
            where.append("(i.channel_name LIKE ? OR i.handle LIKE ? OR i.description LIKE ?)"); params += [f"%{q}%"]*3
        if status:
            where.append("a.prospect_status=?"); params.append(status)
        else:
            where.append("a.prospect_status!='excluded'")
        if favorite in ("1","true"): where.append("a.favorite=1")
        if archived in ("1","true"): where.append("a.archived=1")
        else: where.append("a.archived=0")
        if min_score is not None: where.append("COALESCE(a.relevance_score,0)>=?"); params.append(min_score)
        if has_email in ("1","true"): where.append("EXISTS (SELECT 1 FROM influencer_emails e WHERE e.influencer_id=i.id AND e.syntax_valid=1 AND COALESCE(e.status,'found')!='invalid')")
        if search_id:
            where.append("EXISTS (SELECT 1 FROM influencer_search_results sr JOIN influencer_searches s ON s.search_id=sr.search_id WHERE sr.search_id=? AND s.project_id=a.project_id AND sr.influencer_id=i.id)")
            params.append(search_id)
        if country: where.append("LOWER(COALESCE(i.country,''))=?");params.append(country.lower())
        if min_language_confidence is not None: where.append("COALESCE(i.language_confidence,0)>=?");params.append(min_language_confidence)
        langsel=[x.strip().lower() for x in languages.split(',') if x.strip()]
        if langsel:
            conds=["LOWER(COALESCE(i.language,''))=?"]*len(langsel)
            seccond=" OR ".join("EXISTS (SELECT 1 FROM json_each(i.language_secondary_json) je WHERE LOWER(je.value)=?)" for _ in langsel)
            base="("+ " OR ".join(conds)+((" OR "+seccond) if seccond else "")+")"
            if include_unknown_language in ("1","true"): base="("+base+" OR i.language IS NULL OR i.language='')"
            where.append(base);params.extend(langsel);params.extend(langsel)
        elif include_unknown_language in ("0","false"):
            where.append("i.language IS NOT NULL AND i.language!='")

        sql = "FROM influencer_brand_associations a JOIN influencers i ON i.id=a.influencer_id WHERE "+" AND ".join(where)
        conn = connect()
        try:
            total = conn.execute("SELECT COUNT(*) c "+sql, params).fetchone()["c"]
            per = max(1,min(per_page,100)); off=(max(1,page)-1)*per
            data = rows(conn, """SELECT i.*,a.relevance_score,a.relevance_method,a.relevance_reasons_json,a.themes_json,a.prospect_status,a.favorite,a.archived,a.notes,a.last_contacted_at,
                (SELECT e.email FROM influencer_emails e WHERE e.influencer_id=i.id ORDER BY e.is_primary DESC,e.last_seen_at DESC LIMIT 1) primary_email,
                (SELECT COUNT(*) FROM influencer_emails e WHERE e.influencer_id=i.id AND e.syntax_valid=1 AND COALESCE(e.status,'found')!='invalid') email_count
                """+sql+f" ORDER BY {order} {direction} NULLS LAST LIMIT ? OFFSET ?", (*params,per,off))
            return {"items":[decode_json_fields(x) for x in data],"total":total,"page":page,"per_page":per}
        finally: conn.close()

    @app.get("/api/influencers/export.csv")
    def export_csv(project_id: str):
        from fastapi.responses import StreamingResponse
        conn=connect()
        try:
            data=rows(conn,"""SELECT i.channel_name,i.handle,i.channel_url,i.subscribers,i.video_count,i.total_views,i.avg_views,i.median_views,i.last_video_published_at,i.country,i.language,a.relevance_score,a.prospect_status,
                (SELECT e.email FROM influencer_emails e WHERE e.influencer_id=i.id ORDER BY e.is_primary DESC LIMIT 1) email
                FROM influencer_brand_associations a JOIN influencers i ON i.id=a.influencer_id WHERE a.project_id=? ORDER BY a.relevance_score DESC""",(project_id,))
        finally: conn.close()
        out=io.StringIO(); w=csv.DictWriter(out,fieldnames=list(data[0].keys()) if data else ["channel_name"]); w.writeheader(); w.writerows(data)
        return StreamingResponse(iter([out.getvalue()]),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=influenceurs.csv"})

    @app.get("/api/influencers/{iid}")
    def influencer_detail(iid: int, project_id: str):
        conn=connect()
        try:
            d=row(conn,"SELECT i.*,a.relevance_score,a.relevance_method,a.relevance_reasons_json,a.themes_json,a.fit_notes,a.prospect_status,a.favorite,a.archived,a.notes,a.first_associated_at,a.last_contacted_at FROM influencer_brand_associations a JOIN influencers i ON i.id=a.influencer_id WHERE i.id=? AND a.project_id=?",(iid,project_id))
            if not d: raise HTTPException(404,"influenceur introuvable pour cette marque")
            d=decode_json_fields(d)
            d["emails"]=rows(conn,"SELECT * FROM influencer_emails WHERE influencer_id=? ORDER BY is_primary DESC,last_seen_at DESC",(iid,))
            d["videos"]=rows(conn,"SELECT * FROM influencer_videos WHERE influencer_id=? ORDER BY COALESCE(published_at,'') DESC,view_count DESC LIMIT 30",(iid,))
            for v in d["videos"]: v["tags"]=json.loads(v.pop("tags_json") or "[]")
            d["snapshots"]=rows(conn,"SELECT * FROM influencer_stats_snapshots WHERE influencer_id=? ORDER BY captured_at DESC LIMIT 30",(iid,))
            d["events"]=rows(conn,"SELECT * FROM influencer_events WHERE influencer_id=? AND project_id=? ORDER BY occurred_at DESC LIMIT 80",(iid,project_id))
            d["conversations"]=rows(conn,"SELECT c.*,(SELECT COUNT(*) FROM influencer_messages m WHERE m.conversation_id=c.id) message_count FROM influencer_conversations c WHERE c.influencer_id=? AND c.project_id=? ORDER BY c.last_message_at DESC",(iid,project_id))
            return d
        finally: conn.close()

    class AnalyzeIn(BaseModel):
        channel_url: str
        video_count: int = 10
        scan_emails: bool = True

    @app.post("/api/influencers/analyze")
    def analyze(inp: AnalyzeIn, project_id: str):
        profile=client.get_channel_profile(inp.channel_url,video_limit=inp.video_count,detail_limit=min(5,inp.video_count),scan_emails=inp.scan_emails)
        conn=connect()
        try:
            iid=upsert_influencer(conn,profile); associate_influencer(conn,project_id,iid,profile,"analyse directe")
            record_event(conn,project_id,iid,"analysis","analyse directe réalisée",{"url":inp.channel_url},actor="user"); conn.commit()
            return {"id":iid,"profile":profile}
        finally: conn.close()

    @app.post("/api/influencers/{iid}/refresh")
    def refresh(iid:int,project_id:str,scan_emails:bool=True):
        conn=connect(); r=row(conn,"SELECT channel_url FROM influencers WHERE id=?", (iid,)); conn.close()
        if not r: raise HTTPException(404,"influenceur introuvable")
        profile=client.get_channel_profile(r["channel_url"],scan_emails=scan_emails)
        conn=connect()
        try:
            upsert_influencer(conn,profile); associate_influencer(conn,project_id,iid,profile)
            record_event(conn,project_id,iid,"refresh","informations actualisées",actor="user"); conn.commit(); return {"ok":True,"profile":profile}
        finally: conn.close()

    class PatchIn(BaseModel):
        prospect_status: str|None=None; favorite: bool|None=None; archived: bool|None=None; notes: str|None=None

    @app.patch("/api/influencers/{iid}")
    def patch_influencer(iid:int,inp:PatchIn,project_id:str):
        vals={k:v for k,v in inp.model_dump().items() if v is not None}
        if not vals: return {"ok":True}
        if "prospect_status" in vals and vals["prospect_status"] not in ("new","qualified","contact_pending","contacted","replied","excluded","archived"):
            raise HTTPException(400,"statut invalide")
        conn=connect()
        try:
            cur=conn.execute(f"UPDATE influencer_brand_associations SET {','.join(k+'=?' for k in vals)},updated_at=? WHERE influencer_id=? AND project_id=?",(*vals.values(),utcnow(),iid,project_id))
            if not cur.rowcount: raise HTTPException(404,"association introuvable")
            record_event(conn,project_id,iid,"updated","fiche mise à jour",vals,actor="user"); conn.commit(); return {"ok":True}
        finally: conn.close()

    class EmailStatusIn(BaseModel): status:str
    @app.patch("/api/influencers/emails/{email_id}")
    def patch_email(email_id:int,inp:EmailStatusIn,project_id:str):
        if inp.status not in ("found","not_found","to_verify","validated_manual","invalid"): raise HTTPException(400,"statut e-mail invalide")
        conn=connect()
        try:
            conn.execute("UPDATE influencer_emails SET status=? WHERE id=?",(inp.status,email_id)); conn.commit(); return {"ok":True}
        finally: conn.close()

    @app.delete("/api/influencers/{iid}")
    def delete_influencer(iid:int,project_id:str,hard:bool=False):
        conn=connect()
        try:
            if hard:
                conn.execute("DELETE FROM influencers WHERE id=?",(iid,))
                record_event(conn,project_id,None,"privacy_delete",f"données influenceur #{iid} supprimées définitivement",actor="user")
            else:
                conn.execute("UPDATE influencer_brand_associations SET archived=1,updated_at=? WHERE influencer_id=? AND project_id=?",(utcnow(),iid,project_id))
                record_event(conn,project_id,iid,"archived","influenceur archivé",actor="user")
            conn.commit(); return {"ok":True,"hard_delete":hard}
        finally: conn.close()

    class ExclusionIn(BaseModel): value:str; type:str="email"; reason:str|None=None
    @app.post("/api/influencers/exclusions")
    def add_exclusion(inp:ExclusionIn,project_id:str):
        conn=connect()
        try:
            conn.execute("INSERT OR IGNORE INTO influencer_exclusions (project_id,exclusion_type,exclusion_value,reason,created_at) VALUES (?,?,?,?,?)",(project_id,inp.type,inp.value.lower(),inp.reason,utcnow()))
            conn.commit(); return {"ok":True}
        finally: conn.close()

    class LanguageSettingsIn(BaseModel):
        target_languages:list[str];exclude_other_languages:bool=False;exclude_unknown_language:bool=False
    @app.get("/api/influencers/settings/language")
    def get_lang_settings(project_id:str):
        conn=connect()
        try:return get_language_settings(conn,project_id)
        finally:conn.close()
    @app.put("/api/influencers/settings/language")
    def put_lang_settings(inp:LanguageSettingsIn,project_id:str):
        conn=connect();now=utcnow()
        try:
            conn.execute("INSERT INTO influencer_language_settings (project_id,target_languages_json,exclude_other_languages,exclude_unknown_language,updated_at) VALUES (?,?,?,?,?) ON CONFLICT(project_id) DO UPDATE SET target_languages_json=excluded.target_languages_json,exclude_other_languages=excluded.exclude_other_languages,exclude_unknown_language=excluded.exclude_unknown_language,updated_at=excluded.updated_at",(project_id,json.dumps(inp.target_languages),int(inp.exclude_other_languages),int(inp.exclude_unknown_language),now));conn.commit();return {"ok":True}
        finally:conn.close()
    class ManualLanguageIn(BaseModel): language:str|None; confidence:int|None=None
    @app.patch("/api/influencers/{iid}/language")
    def patch_language(iid:int,inp:ManualLanguageIn,project_id:str):
        conn=connect()
        try:
            conn.execute("UPDATE influencers SET language=?,language_confidence=COALESCE(?,100),language_method='manual correction',language_manual=1,language_analyzed_at=?,updated_at=? WHERE id=?",(inp.language,inp.confidence,utcnow(),utcnow(),iid))
            record_event(conn,project_id,iid,"language_manual",f"langue corrigée manuellement: {inp.language or 'indéterminée'}",actor="user");conn.commit();return {"ok":True}
        finally:conn.close()

    # ---------- messagerie ----------
    class AccountIn(BaseModel):
        label:str; email_address:str; username:str|None=None; password:str
        smtp_host:str; smtp_port:int=587; smtp_security:str="starttls"
        imap_host:str; imap_port:int=993; imap_security:str="ssl"; from_name:str|None=None; signature:str|None=None

    @app.get("/api/influencers/mail/accounts")
    def mail_accounts(project_id:str):
        conn=connect()
        try: return {"items":rows(conn,"SELECT id,project_id,label,email_address,username,smtp_host,smtp_port,smtp_security,imap_host,imap_port,imap_security,from_name,signature,enabled,created_at,updated_at,last_tested_at,smtp_test_status,imap_test_status,test_error FROM influencer_email_accounts WHERE project_id=? ORDER BY label",(project_id,))}
        finally: conn.close()

    @app.post("/api/influencers/mail/accounts")
    def create_account(inp:AccountIn,project_id:str):
        now=utcnow(); conn=connect()
        try:
            cur=conn.execute("""INSERT INTO influencer_email_accounts (project_id,label,email_address,username,password_encrypted,smtp_host,smtp_port,smtp_security,imap_host,imap_port,imap_security,from_name,signature,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",(project_id,inp.label,inp.email_address.lower(),inp.username or inp.email_address,encrypt_secret(inp.password),inp.smtp_host,inp.smtp_port,inp.smtp_security,inp.imap_host,inp.imap_port,inp.imap_security,inp.from_name,inp.signature,now,now))
            conn.commit(); return {"id":cur.lastrowid,"ok":True}
        except Exception as exc:
            raise HTTPException(400,f"compte impossible à créer: {exc}")
        finally: conn.close()

    @app.post("/api/influencers/mail/accounts/{aid}/test")
    def test_mail_account(aid:int,project_id:str):
        conn=connect(); r=row(conn,"SELECT * FROM influencer_email_accounts WHERE id=? AND project_id=?",(aid,project_id))
        if not r: conn.close(); raise HTTPException(404,"compte introuvable")
        result=test_account(accountSecrets(r))
        conn.execute("UPDATE influencer_email_accounts SET last_tested_at=?,smtp_test_status=?,imap_test_status=?,test_error=? WHERE id=?",(utcnow(),"ok" if result["smtp"]["ok"] else "error","ok" if result["imap"]["ok"] else "error",(result["smtp"].get("error") or result["imap"].get("error") or "")[:800],aid))
        conn.commit(); conn.close(); return result

    class TemplateIn(BaseModel): name:str; language:str="fr"; subject:str; body:str; category:str="brand"; approach:str|None=None; source_mission_id:str|None=None
    @app.get("/api/influencers/mail/templates")
    def templates(project_id:str):
        conn=connect()
        try: return {"items":rows(conn,"SELECT * FROM influencer_email_templates WHERE project_id=? ORDER BY name,language",(project_id,))}
        finally: conn.close()
    @app.post("/api/influencers/mail/templates")
    def save_template(inp:TemplateIn,project_id:str):
        now=utcnow(); conn=connect()
        try:
            category=inp.category if inp.category in ("generic","brand","language","approach","personalized") else "brand"
            conn.execute("""INSERT INTO influencer_email_templates (project_id,name,language,subject,body,category,approach,version,is_active,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,1,1,?,?)
            ON CONFLICT(project_id,name,language) DO UPDATE SET subject=excluded.subject,body=excluded.body,
              category=excluded.category,approach=excluded.approach,version=COALESCE(influencer_email_templates.version,0)+1,updated_at=excluded.updated_at""",
            (project_id,inp.name,inp.language,inp.subject,inp.body,category,inp.approach,now,now))
            tpl=row(conn,"SELECT id,version FROM influencer_email_templates WHERE project_id=? AND name=? AND language=?",(project_id,inp.name,inp.language))
            version=int(tpl.get("version") or 1)
            conn.execute("INSERT INTO influencer_email_template_versions (template_id,project_id,name,language,subject,body,version,source_mission_id,created_at,category,approach) VALUES (?,?,?,?,?,?,?,?,?,?,?)",(tpl["id"],project_id,inp.name,inp.language,inp.subject,inp.body,version,inp.source_mission_id,now,category,inp.approach))
            conn.commit(); return {"ok":True,"template_id":tpl["id"],"version":version,"category":category}
        finally: conn.close()

    @app.get("/api/influencers/mail/conversations")
    def conversations(project_id:str,box:str="inbox"):
        conn=connect()
        try:
            where="c.project_id=?"; params=[project_id]
            if box=="replies": where+=" AND c.status='replied'"
            elif box=="pending": where+=" AND c.last_direction='outbound' AND c.status!='replied'"
            elif box=="archived": where+=" AND c.status='archived'"
            elif box=="drafts":
                items=rows(conn,"""SELECT m.*,c.subject conversation_subject,c.recipient_email,c.influencer_id,i.channel_name FROM influencer_messages m JOIN influencer_conversations c ON c.id=m.conversation_id LEFT JOIN influencers i ON i.id=c.influencer_id WHERE c.project_id=? AND m.kind='draft' ORDER BY m.updated_at DESC""",(project_id,))
                return {"items":items,"box":box}
            items=rows(conn,"""SELECT c.*,i.channel_name,i.avatar_url,i.handle,(SELECT COUNT(*) FROM influencer_messages m WHERE m.conversation_id=c.id) message_count,
                (SELECT m.body_text FROM influencer_messages m WHERE m.conversation_id=c.id ORDER BY m.created_at DESC LIMIT 1) preview
                FROM influencer_conversations c LEFT JOIN influencers i ON i.id=c.influencer_id WHERE """+where+" ORDER BY COALESCE(c.last_message_at,c.created_at) DESC",params)
            return {"items":items,"box":box}
        finally: conn.close()

    @app.get("/api/influencers/mail/conversations/{cid}")
    def conversation_detail(cid:int,project_id:str):
        conn=connect()
        try:
            c=row(conn,"SELECT c.*,i.channel_name,i.avatar_url,i.handle FROM influencer_conversations c LEFT JOIN influencers i ON i.id=c.influencer_id WHERE c.id=? AND c.project_id=?",(cid,project_id))
            if not c: raise HTTPException(404,"conversation introuvable")
            c["messages"]=rows(conn,"SELECT * FROM influencer_messages WHERE conversation_id=? ORDER BY created_at",(cid,))
            conn.execute("UPDATE influencer_conversations SET unread_count=0 WHERE id=?",(cid,)); conn.commit(); return c
        finally: conn.close()

    class DraftIn(BaseModel):
        influencer_id:int|None=None; account_id:int; to_email:str; subject:str; body:str; conversation_id:int|None=None

    def validate_draft_input(conn, project_id, inp):
        acc=row(conn,"SELECT * FROM influencer_email_accounts WHERE id=? AND project_id=? AND enabled=1",(inp.account_id,project_id))
        if not acc: raise HTTPException(404,"compte expéditeur introuvable ou désactivé pour cette marque")
        if inp.influencer_id and not row(conn,"SELECT 1 x FROM influencer_brand_associations WHERE project_id=? AND influencer_id=?",(project_id,inp.influencer_id)):
            raise HTTPException(404,"influenceur inconnu pour cette marque")
        ok,reason=valid_recipient(conn,project_id,inp.influencer_id,inp.to_email)
        if not ok: raise HTTPException(409,reason)
        return acc

    def ensure_conversation(conn,project_id,inp):
        if inp.conversation_id:
            conv=row(conn,"SELECT * FROM influencer_conversations WHERE id=? AND project_id=?",(inp.conversation_id,project_id))
            if not conv: raise HTTPException(404,"conversation introuvable pour cette marque")
            if int(conv["email_account_id"])!=int(inp.account_id):
                raise HTTPException(409,"le compte expéditeur ne correspond pas à la conversation")
            return conv["id"]
        key=(inp.to_email or "").lower()
        existing=row(conn,"SELECT id FROM influencer_conversations WHERE project_id=? AND email_account_id=? AND thread_key=?",(project_id,inp.account_id,key))
        if existing: return existing["id"]
        now=utcnow()
        return conn.execute("INSERT INTO influencer_conversations (project_id,influencer_id,email_account_id,recipient_email,thread_key,subject,created_at) VALUES (?,?,?,?,?,?,?)",(project_id,inp.influencer_id,inp.account_id,key.lower(),key.lower(),inp.subject,now)).lastrowid

    @app.post("/api/influencers/mail/drafts")
    def create_draft(inp:DraftIn,project_id:str):
        conn=connect()
        try:
            validate_draft_input(conn,project_id,inp)
            cid=ensure_conversation(conn,project_id,inp); now=utcnow()
            cur=conn.execute("INSERT INTO influencer_messages (conversation_id,direction,kind,subject,body_text,from_email,to_email,status,generation_method,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (cid,"outbound","draft",inp.subject,inp.body,None,inp.to_email.lower(),"draft","manual",now,now))
            conn.execute("UPDATE influencer_conversations SET subject=?,influencer_id=COALESCE(influencer_id,?),last_message_at=?,last_direction='outbound' WHERE id=?",(inp.subject,inp.influencer_id,now,cid))
            audit_send(conn,project_id,cur.lastrowid,cid,"draft_created",{"generation_method":"manual"},"user")
            conn.commit(); return {"id":cur.lastrowid,"conversation_id":cid,"ok":True,"validation_required":True}
        finally: conn.close()

    @app.put("/api/influencers/mail/messages/{mid}/draft")
    def update_draft(mid:int,inp:DraftIn,project_id:str):
        conn=connect()
        try:
            validate_draft_input(conn,project_id,inp)
            owned=row(conn,"SELECT m.id,c.email_account_id FROM influencer_messages m JOIN influencer_conversations c ON c.id=m.conversation_id WHERE m.id=? AND c.project_id=? AND m.kind='draft'",(mid,project_id))
            if not owned: raise HTTPException(404,"brouillon introuvable")
            if int(owned["email_account_id"])!=int(inp.account_id):
                raise HTTPException(409,"le compte expéditeur ne correspond pas à la conversation")
            cur=conn.execute("""UPDATE influencer_messages SET subject=?,body_text=?,to_email=?,updated_at=?,
                validation_hash=NULL,validated_at=NULL,validated_by=NULL,validation_invalidated_at=?,status='draft'
                WHERE id=? AND kind='draft' AND conversation_id IN (SELECT id FROM influencer_conversations WHERE project_id=?)""",
                (inp.subject,inp.body,inp.to_email.lower(),utcnow(),utcnow(),mid,project_id))
            if not cur.rowcount: raise HTTPException(404,"brouillon introuvable")
            audit_send(conn,project_id,mid,inp.conversation_id,"draft_updated_validation_invalidated",{},"user")
            conn.commit(); return {"ok":True,"validation_required":True}
        finally: conn.close()

    class SendDraftIn(BaseModel):
        validation_hash:str

    @app.post("/api/influencers/mail/messages/{mid}/send")
    def send_draft(mid:int,inp:SendDraftIn,project_id:str):
        conn=connect()
        try:
            try:
                m,acc=begin_send(conn,project_id,mid,inp.validation_hash,actor="user")
            except KeyError as exc:
                raise HTTPException(404,str(exc))
            except PermissionError as exc:
                raise HTTPException(403,str(exc))
            except ValueError as exc:
                raise HTTPException(409,str(exc))
            except RuntimeError as exc:
                raise HTTPException(409,str(exc))
        finally: conn.close()
        conn=connect()
        try:
            parent=row(conn,"SELECT message_id_header FROM influencer_messages WHERE conversation_id=? AND direction='inbound' AND message_id_header IS NOT NULL ORDER BY received_at DESC,id DESC LIMIT 1",(m["cid"],))
        finally:
            conn.close()
        try:
            msgid=send_message(accountSecrets(acc),m["to_email"],m["subject"],m["body_text"] or "",in_reply_to=(parent or {}).get("message_id_header"))
        except Exception as exc:
            conn=connect()
            try:
                finish_send_error(conn,project_id,m,str(exc),uncertain=True)
            finally: conn.close()
            raise HTTPException(502,"envoi SMTP incertain — le brouillon est conservé verrouillé pour éviter un double envoi: "+str(exc))
        conn=connect()
        try:
            finish_send_success(conn,project_id,m,acc,msgid)
            return {"ok":True,"message_id_header":msgid,"delivery_status":"smtp_accepted"}
        finally: conn.close()

    class GenerateIn(BaseModel): influencer_id:int; account_id:int|None=None; template_id:int|None=None
    @app.post("/api/influencers/mail/generate")
    def generate(inp:GenerateIn,project_id:str):
        conn=connect()
        try:
            inf=row(conn,"SELECT * FROM influencers WHERE id=?",(inp.influencer_id,))
            if not inf: raise HTTPException(404,"influenceur introuvable")
            inf["videos"]=rows(conn,"SELECT * FROM influencer_videos WHERE influencer_id=? ORDER BY COALESCE(published_at,'') DESC LIMIT 5",(inp.influencer_id,))
            acc=row(conn,"SELECT * FROM influencer_email_accounts WHERE id=? AND project_id=?",(inp.account_id,project_id)) if inp.account_id else None
            brand=influencer_profile_config(project_id)
            method="template"; subject=body=""
            if inp.template_id:
                t=row(conn,"SELECT * FROM influencer_email_templates WHERE id=? AND project_id=?",(inp.template_id,project_id))
                if not t: raise HTTPException(404,"template introuvable")
                vals=template_values(brand,inf,acc); subject=render_template(t["subject"],vals); body=render_template(t["body"],vals)
            else:
                subject,body=local_assist_draft(brand,inf,acc); method="local_assist"
            return {"subject":subject,"body":body,"generation_method":method,"note":"proposition à relire et valider manuellement avant envoi"}
        finally: conn.close()

    @app.post("/api/influencers/mail/accounts/{aid}/sync")
    def sync_mail(aid:int,project_id:str):
        conn=connect(); acc=row(conn,"SELECT * FROM influencer_email_accounts WHERE id=? AND project_id=?",(aid,project_id))
        if not acc: conn.close(); raise HTTPException(404,"compte introuvable")
        conn.close()
        from dashboard.backend.influencer_sync import scheduler
        scheduler.force_sync(aid)
        return {"ok":True,"async":True,"note":"synchronisation locale lancée avec verrou anti-recouvrement — consultez /sync/status"}
