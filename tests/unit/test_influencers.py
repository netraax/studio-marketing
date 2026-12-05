import sqlite3, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from engine.db import migrate
from engine.influencer_youtube import YouTubePublicClient, parse_count_text, extract_emails_with_context, valid_email
from engine.influencer_store import upsert_influencer, associate_influencer
from engine.influencer_mail import encrypt_secret, decrypt_secret, render_template


def memconn():
    c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row;migrate(c)
    c.execute("insert into projects (project_id,name,site_url,created_at) values ('t','T','https://t','now')")
    return c


def test_counts_localized():
    assert parse_count_text('331 k abonnés')[0]==331000
    assert parse_count_text('2 050 vidéos')[0]==2050
    assert parse_count_text('126 532 818 vues')[0]==126532818
    assert parse_count_text('2.5K subscribers')[0]==2500


def test_email_syntax_and_source():
    found=extract_emails_with_context('contact pro: hello@creator.fr ; image@x.png','youtube_description','https://youtube.com/@x/about')
    assert [x['email'] for x in found]==['hello@creator.fr']
    assert found[0]['source_url'].endswith('/about')
    assert not valid_email('not-an-email')
    # Bruit fréquent des pages externes : contacts de plateformes, placeholders et artefacts.
    assert extract_emails_with_context('press@linktr.ee support@whop.com','external_site','https://linktr.ee/x')==[]
    assert extract_emails_with_context('john@doe.com toi@exemple.com','external_site','https://x.test')==[]
    assert extract_emails_with_context('texte\nretroreselling@outlook.com\nfin','youtube_page','x')[0]['email']=='retroreselling@outlook.com'


def test_persistence_dedupe():
    c=memconn()
    prof={'youtube_channel_id':'UC1','handle':'@Test','channel_name':'Test','channel_url':'https://youtube.com/@Test','subscribers':1000,'videos_sampled':1,'videos':[{'youtube_video_id':'v1','title':'Piano débutant','url':'u','view_count':100}], 'emails':[{'email':'a@b.fr','source_type':'youtube_description','source_url':'u'}]}
    a=upsert_influencer(c,prof);prof['subscribers']=2000;b=upsert_influencer(c,prof)
    assert a==b
    assert c.execute('select count(*) c from influencers').fetchone()['c']==1
    assert c.execute('select subscribers s from influencers').fetchone()['s']==2000
    assert c.execute('select count(*) c from influencer_videos').fetchone()['c']==1
    assert c.execute('select count(*) c from influencer_emails').fetchone()['c']==1


def test_secret_and_template():
    token=encrypt_secret('secret-test');assert token!='secret-test';assert decrypt_secret(token)=='secret-test'
    assert render_template('Bonjour {{channel_name}} — {{brand_name}}',{'channel_name':'X','brand_name':'Y'})=='Bonjour X — Y'


def test_channel_profile_detects_language_without_network(monkeypatch):
    client=YouTubePublicClient(request_delay=0)
    info={
        'channel_id':'UC1','id':'UC1','uploader_id':'@test','uploader_url':'https://www.youtube.com/@test',
        'channel':'Chaîne Test','uploader':'Chaîne Test','thumbnails':[],
        'description':'Comment vendre sur Vinted et gagner argent avec la seconde main. Tutoriel pour débutant.',
        'language':'fr',
    }
    entries=[{'id':'v1','title':'Comment vendre sur Vinted pour débutant','url':'https://www.youtube.com/watch?v=v1','view_count':100,'upload_date':'20261201'}]
    monkeypatch.setattr(client,'_tab_entries',lambda channel_url,tab,limit:(info,entries,None) if tab=='videos' else (None,[],None))
    monkeypatch.setattr(client,'fetch_about_html',lambda channel_url:('',None))
    monkeypatch.setattr(client,'_video_details',lambda video_id:{'description':'Dans cette vidéo, vous apprendrez comment vendre et acheter avec une méthode simple.'})
    prof=client.get_channel_profile('UC1',video_limit=1,detail_limit=1,scan_emails=False,scan_vanity=False,include_shorts=False)
    assert prof['language']=='fr'
    assert prof['language_confidence']>=42
    assert 'channel_description' in prof['language_sources']['sources']


def test_list_influencers_can_filter_by_search(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from engine.db import connect as engine_connect, migrate
    import dashboard.backend.influencer as influencer_api

    db_path=tmp_path/'influencers.db'
    conn=sqlite3.connect(db_path);conn.row_factory=sqlite3.Row;migrate(conn)
    conn.execute("insert into projects (project_id,name,site_url,created_at) values ('t','T','https://t','now')")
    conn.execute("insert into projects (project_id,name,site_url,created_at) values ('other','O','https://o','now')")
    ids=[]
    for num in (1,2):
        prof={'youtube_channel_id':f'UC{num}','handle':f'@Test{num}','channel_name':f'Test {num}','channel_url':f'https://youtube.com/@Test{num}','subscribers':1000,'videos_sampled':1,'videos':[], 'emails':[]}
        iid=upsert_influencer(conn,prof);associate_influencer(conn,'t',iid,prof);ids.append(iid)
    for sid in ('s1','s2'):
        conn.execute("insert into influencer_searches (search_id,project_id,status,config_json,created_at) values (?,?,?,?,?)",(sid,'t','completed','{}','now'))
    conn.execute("insert into influencer_searches (search_id,project_id,status,config_json,created_at) values (?,?,?,?,?)",('sx','other','completed','{}','now'))
    conn.execute("insert into influencer_search_results (search_id,influencer_id,discovery_type,created_at) values (?,?,?,?)",('s1',ids[0],'keyword_search','now'))
    conn.execute("insert into influencer_search_results (search_id,influencer_id,discovery_type,created_at) values (?,?,?,?)",('s2',ids[1],'keyword_search','now'))
    conn.execute("insert into influencer_search_results (search_id,influencer_id,discovery_type,created_at) values (?,?,?,?)",('sx',ids[0],'keyword_search','now'))
    conn.commit();conn.close()

    monkeypatch.setattr(influencer_api,'connect',lambda: engine_connect(db_path))
    app=FastAPI();influencer_api.register_influencer_routes(app)
    client=TestClient(app)
    all_rows=client.get('/api/influencers',params={'project_id':'t'}).json()
    filtered=client.get('/api/influencers',params={'project_id':'t','search_id':'s1'}).json()
    wrong_project=client.get('/api/influencers',params={'project_id':'t','search_id':'sx'}).json()
    assert all_rows['total']==2
    assert filtered['total']==1
    assert [x['channel_name'] for x in filtered['items']]==['Test 1']
    assert wrong_project['total']==0


def test_local_assist_draft_english_and_no_false_video_claim():
    from engine.influencer_mail import local_assist_draft
    brand={"brand_name":"Pianity","brand_website":"https://pianity.test","signature":"Dylan"}
    inf={"channel_name":"Piano Creator","language":"en","subscribers_text":"10K","videos":[{"title":"Easy piano tutorial"}]}
    subject,body=local_assist_draft(brand,inf,{})
    assert "Hi Piano" in body and "Collaboration Pianity" in subject
    assert "I noticed your video" in body
    assert "watched" not in body.lower()


def test_template_save_creates_versions(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from engine.db import connect as engine_connect
    import dashboard.backend.influencer as influencer_api
    db=tmp_path/'tpl.db'
    conn=sqlite3.connect(db);conn.row_factory=sqlite3.Row;migrate(conn)
    conn.execute("INSERT INTO projects (project_id,name,site_url,created_at) VALUES ('brand','Brand','https://b','now')")
    conn.commit();conn.close()
    monkeypatch.setattr(influencer_api,'connect',lambda:engine_connect(db))
    app=FastAPI();influencer_api.register_influencer_routes(app);client=TestClient(app)
    payload={'name':'first','language':'fr','subject':'S1','body':'B1'}
    assert client.post('/api/influencers/mail/templates',params={'project_id':'brand'},json=payload).status_code==200
    payload['body']='B2'
    assert client.post('/api/influencers/mail/templates',params={'project_id':'brand'},json=payload).status_code==200
    check=engine_connect(db)
    versions=check.execute('SELECT version,body FROM influencer_email_template_versions ORDER BY version').fetchall()
    assert [(r['version'],r['body']) for r in versions]==[(1,'B1'),(2,'B2')]
    check.close()
