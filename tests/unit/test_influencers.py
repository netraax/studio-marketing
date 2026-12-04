import sqlite3, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from engine.db import migrate
from engine.influencer_youtube import parse_count_text, extract_emails_with_context, valid_email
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
