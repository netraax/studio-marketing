"""Validation des contrats structurés Devin Influenceurs."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from engine.influencer_contracts import validate_structured_result
from dashboard.backend.influencer_devin import extract_json_object


def analysis_payload():
    return {
        "project_id": "brand", "influencer_id": 7,
        "analysis": {
            "summary": "Créateur francophone spécialisé revente.",
            "strengths": ["thème aligné"], "concerns": ["audience indisponible"],
            "recommended_angle": "gain de temps opérationnel", "recommended_features": ["republication"],
            "priority": "high", "language": "fr", "uncertainties": ["audience non mesurée"],
            "missing_information": ["email valide"],
        },
        "suggested_action": {"type": "first_contact", "reason": "fit élevé", "requires_human_validation": True},
    }


def test_analysis_contract_accepts_valid_payload():
    ok, errors = validate_structured_result("influencer_analysis", analysis_payload(), "brand", 7)
    assert ok, errors


def test_contract_rejects_wrong_project_and_bad_priority():
    payload = analysis_payload()
    payload["project_id"] = "other"
    payload["analysis"]["priority"] = "urgent"
    ok, errors = validate_structured_result("influencer_analysis", payload, "brand", 7)
    assert not ok
    assert any("project_id" in e for e in errors)
    assert any("priority" in e for e in errors)


def test_reply_price_requires_source_excerpt():
    payload = {
        "project_id": "brand", "influencer_id": 7,
        "reply_analysis": {
            "summary": "propose une vidéo payante", "intent": "commercial_proposal", "confidence": "medium",
            "questions": [], "conditions": [], "verification_needed": [], "source_excerpts": [],
            "next_action": "examiner la proposition", "proposed_price": {"amount": 500, "currency": "EUR"},
        },
    }
    ok, errors = validate_structured_result("influencer_reply_analysis", payload, "brand", 7)
    assert not ok
    assert any("source_excerpt" in e for e in errors)


def test_extract_json_from_plain_answer_and_rejects_prose():
    assert extract_json_object('{"answer":"oui","project_id":"brand"}')["answer"] == "oui"
    assert extract_json_object('Voici le résultat:\n{"answer":"oui"}')["answer"] == "oui"
    assert extract_json_object("réponse sans json") is None


def test_reply_price_is_persisted_as_unvalidated_offer(tmp_path, monkeypatch):
    import sqlite3
    from engine.db import connect as engine_connect, migrate
    import dashboard.backend.influencer_devin as devin_mod
    db=tmp_path/'offers.db'
    conn=sqlite3.connect(db);conn.row_factory=sqlite3.Row;migrate(conn)
    conn.execute("INSERT INTO projects (project_id,name,site_url,created_at) VALUES ('brand','Brand','https://b','now')")
    from engine.influencer_store import upsert_influencer, associate_influencer
    prof={'youtube_channel_id':'UCx','handle':'@x','channel_name':'Creator','channel_url':'https://x','videos':[],'emails':[]}
    iid=upsert_influencer(conn,prof);assert iid==7 or iid
    if iid!=7:
        conn.execute('UPDATE influencers SET id=7 WHERE id=?',(iid,))
        iid=7
    associate_influencer(conn,'brand',iid,prof)
    aid=conn.execute("INSERT INTO influencer_email_accounts (project_id,label,email_address,username,password_encrypted,smtp_host,smtp_port,smtp_security,imap_host,imap_port,imap_security,created_at,updated_at) VALUES ('brand','a','a@b','a@b','x','h',1,'none','h',1,'none','now','now')").lastrowid
    cid=conn.execute("INSERT INTO influencer_conversations (id,project_id,influencer_id,email_account_id,recipient_email,thread_key,subject,created_at) VALUES (3,'brand',7,?,'c@x','c@x','s','now')",(aid,)).lastrowid
    conn.execute("INSERT INTO influencer_devin_missions (mission_id,project_id,influencer_id,conversation_id,mission_type,objective,status,created_at) VALUES ('mtest','brand',7,3,'influencer_reply_analysis','obj','completed','now')")
    conn.commit();conn.close()
    monkeypatch.setattr(devin_mod,'connect',lambda:engine_connect(db))
    manager=devin_mod.InfluencerDevinManager()
    run=devin_mod.InfluencerDevinRun('mtest','brand','influencer_reply_analysis',7,3,'obj',{},'prompt',None,None)
    payload={
      'project_id':'brand','influencer_id':7,
      'reply_analysis':{'summary':'propose 500 EUR','intent':'commercial_proposal','confidence':'high','questions':[],'conditions':['vidéo dédiée'],'verification_needed':[],'source_excerpts':['500 EUR pour une vidéo'],'next_action':'examiner','proposed_price':{'amount':500,'currency':'EUR','source_excerpt':'500 EUR pour une vidéo'}},
      'suggested_action':{'type':'review_partnership','reason':'proposition tarifaire','requires_human_validation':True}
    }
    manager._store_result(run,payload)
    check=engine_connect(db)
    offer=check.execute('SELECT * FROM influencer_commercial_offers').fetchone()
    assert offer['amount']==500 and offer['status']=='mentioned' and offer['validated_at'] is None
    action=check.execute("SELECT * FROM influencer_actions WHERE action_type='review_partnership'").fetchone()
    assert action is not None and action['status']=='open'
    check.close()


def test_devin_concurrency_limit_per_project(monkeypatch):
    import dashboard.backend.influencer_devin as devin_mod
    manager=devin_mod.InfluencerDevinManager()
    for i in range(devin_mod.MAX_CONCURRENT_PER_PROJECT):
        fake=devin_mod.InfluencerDevinRun(f'active{i}','brand','influencer_analysis',1,None,'',{},'p',None,None)
        fake.status='running';manager.runs[fake.mission_id]=fake
    class DummyThread:
        def __init__(self,*a,**k):pass
        def start(self):pass
    monkeypatch.setattr(devin_mod.threading,'Thread',DummyThread)
    monkeypatch.setattr(manager,'_persist',lambda *a,**k:None)
    try:
        manager.start('brand','influencer_analysis',{},1,force=True)
        raise AssertionError('la limite de missions simultanées doit bloquer')
    except RuntimeError as exc:
        assert 'simultanées' in str(exc)


def test_completed_mission_is_reused_when_input_hash_matches(tmp_path, monkeypatch):
    import sqlite3,json
    from engine.db import connect as engine_connect,migrate
    import dashboard.backend.influencer_devin as devin_mod
    db=tmp_path/'cache.db';conn=sqlite3.connect(db);conn.row_factory=sqlite3.Row;migrate(conn)
    conn.execute("INSERT INTO projects (project_id,name,site_url,created_at) VALUES ('brand','Brand','https://b','now')")
    context={'x':1};h=devin_mod.input_hash(context,'influencer_analysis','obj')
    conn.execute("INSERT INTO influencer_devin_missions (mission_id,project_id,influencer_id,mission_type,objective,status,input_hash,input_json,result_json,result_valid,usage_json,created_at,ended_at) VALUES ('cached1','brand',7,'influencer_analysis','obj','completed',?,?,?,1,?,?,?)",(h,'{}',json.dumps({'project_id':'brand','influencer_id':7}),'{}','now','now'))
    conn.commit();conn.close()
    monkeypatch.setattr(devin_mod,'connect',lambda:engine_connect(db))
    manager=devin_mod.InfluencerDevinManager()
    run=manager.start('brand','influencer_analysis',context,7,objective='obj')
    assert run.mission_id=='cached1' and run.status=='completed' and run.events[-1]['kind']=='cache_hit'
