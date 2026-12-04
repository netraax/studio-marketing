"""Validation E2E API SMTP/IMAP en loopback local.

Crée un influenceur et un compte de test temporaires, passe par les vraies routes
backend, puis supprime uniquement ces artefacts de test. Aucun service externe ni
influenceur réel n'est contacté.
"""
import importlib.util, json, sys, time
from datetime import datetime, timezone
from email.utils import formatdate
from pathlib import Path

import requests

ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from engine.db import connect

spec=importlib.util.spec_from_file_location('maildoubles',ROOT/'tests/unit/test_influencer_mail_sync.py')
mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
BASE='http://127.0.0.1:8765'
PROJECT='pianity'
NOW=datetime.now(timezone.utc).isoformat()

def api(method,path,**kw):
    r=requests.request(method,BASE+path,timeout=20,**kw)
    if r.status_code>=400: raise RuntimeError(f'{method} {path}: {r.status_code} {r.text[:500]}')
    return r.json()

def cleanup(conn,iid,aid,cid):
    for sql,args in [
        ('DELETE FROM influencer_mail_sync_runs WHERE email_account_id=?',(aid,)),
        ('DELETE FROM influencer_messages WHERE conversation_id=?',(cid,)),
        ('DELETE FROM influencer_conversations WHERE id=?',(cid,)),
        ('DELETE FROM influencer_events WHERE influencer_id=?',(iid,)),
        ('DELETE FROM influencer_email_accounts WHERE id=?',(aid,)),
        ('DELETE FROM influencer_brand_associations WHERE influencer_id=?',(iid,)),
        ('DELETE FROM influencers WHERE id=?',(iid,)),
    ]:
        conn.execute(sql,args)
    conn.commit()

def main():
    smtp=mod.CaptureSMTPServer(); imap=mod.MemoryIMAPServer([]); conn=connect()
    iid=aid=cid=None
    try:
        cur=conn.execute("INSERT INTO influencers (youtube_channel_id,handle_normalized,handle,channel_name,channel_url,analysis_status,first_seen_at,last_analyzed_at,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            ('test-mail-e2e','test-mail-e2e','@test-maile2e','Test Mail E2E','https://youtube.com/@test-maile2e','ok',NOW,NOW,NOW,NOW))
        iid=cur.lastrowid
        conn.execute("INSERT INTO influencer_brand_associations (project_id,influencer_id,prospect_status,first_associated_at,updated_at) VALUES (?,?,?,?,?)",(PROJECT,iid,'new',NOW,NOW))
        conn.commit(); conn.close()
        acc=api('POST','/api/influencers/mail/accounts?project_id='+PROJECT,json={
            'label':'validation loopback','email_address':'brand@test.local','username':'brand@test.local','password':'secret',
            'smtp_host':'127.0.0.1','smtp_port':smtp.port,'smtp_security':'none','imap_host':'127.0.0.1','imap_port':imap.port,'imap_security':'none','from_name':'Brand Test','signature':'Signature test'})
        aid=acc['id']
        draft=api('POST','/api/influencers/mail/drafts?project_id='+PROJECT,json={'influencer_id':iid,'account_id':aid,'to_email':'creator@test.local','subject':'Collaboration test','body':'Bonjour, proposition de test.'})
        cid=draft['conversation_id']
        sent=api('POST',f"/api/influencers/mail/messages/{draft['id']}/send?project_id="+PROJECT)
        assert smtp.messages and b'Collaboration test' in smtp.messages[0]
        # Réponse entrante correctement référencée + bruit même expéditeur/autre sujet.
        good=(f"From: Creator Test <creator@test.local>\r\nTo: brand@test.local\r\nSubject: Re: Collaboration test\r\nMessage-ID: <reply-api-1@test.local>\r\nIn-Reply-To: {sent['message_id_header']}\r\nReferences: {sent['message_id_header']}\r\nDate: {formatdate()}\r\n\r\nOui, je suis intéressé.\r\n").encode()
        noise=(f"From: Creator Test <creator@test.local>\r\nTo: brand@test.local\r\nSubject: Autre sujet\r\nMessage-ID: <noise-api@test.local>\r\nDate: {formatdate()}\r\n\r\nSans lien.\r\n").encode()
        imap.messages.extend([good,noise])
        sync1=api('POST',f'/api/influencers/mail/accounts/{aid}/sync?project_id='+PROJECT)
        detail=api('GET',f'/api/influencers/mail/conversations/{cid}?project_id='+PROJECT)
        assert sync1['imported']==1 and detail['status']=='replied'
        assert any(m.get('in_reply_to_header')==sent['message_id_header'] for m in detail['messages'])
        # Répondre depuis Marketing Studio à la conversation existante.
        draft2=api('POST','/api/influencers/mail/drafts?project_id='+PROJECT,json={'influencer_id':iid,'account_id':aid,'conversation_id':cid,'to_email':'creator@test.local','subject':'Re: Collaboration test','body':'Merci, voici les détails.'})
        sent2=api('POST',f"/api/influencers/mail/messages/{draft2['id']}/send?project_id="+PROJECT)
        assert len(smtp.messages)>=2 and b'In-Reply-To: <reply-api-1@test.local>' in smtp.messages[1]
        sync2=api('POST',f'/api/influencers/mail/accounts/{aid}/sync?project_id='+PROJECT)
        final=api('GET',f'/api/influencers/mail/conversations/{cid}?project_id='+PROJECT)
        assert sync2['imported']==0 and sync2['duplicates']>=1
        assert sum(1 for m in final['messages'] if m['direction']=='inbound')==1
        conn=connect()
        status=conn.execute('SELECT prospect_status FROM influencer_brand_associations WHERE influencer_id=? AND project_id=?',(iid,PROJECT)).fetchone()[0]
        report={'ok':True,'draft_created':draft['id'],'conversation_id':cid,'first_message_id':sent['message_id_header'],'reply_threading_verified':True,'sync1':sync1,'second_send_message_id':sent2['message_id_header'],'sync2':sync2,'association_status':status,'smtp_messages':len(smtp.messages),'external_contact':False}
        (ROOT/'storage/influencer-mail-e2e-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(report,ensure_ascii=False))
    finally:
        try: conn.close()
        except Exception: pass
        conn=connect()
        try:
            if iid and aid and cid: cleanup(conn,iid,aid,cid)
        finally: conn.close()
        time.sleep(.05)

if __name__=='__main__': main()
