import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from engine.db import connect
from engine.language_detect import detect_language_profile
from engine.influencer_store import associate_influencer,utcnow,record_event

def profile_from_row(r,videos):
 return dict(r)|{'videos':videos,'topics':json.loads(r['topics_json'] or '[]'),'external_links':json.loads(r['external_links_json'] or '[]'),'language_secondary':json.loads(r['language_secondary_json'] or '[]')}

def main():
 conn=connect();report={'analyzed':0,'manual_preserved':0,'counts':{},'examples':[]}
 rows=conn.execute('select * from influencers').fetchall()
 projects=[r[0] for r in conn.execute('select distinct project_id from influencer_brand_associations')]
 for r in rows:
  vids=[dict(x) for x in conn.execute('select * from influencer_videos where influencer_id=?',(r['id'],)).fetchall()]
  if r['language_manual']:
   info={'language':r['language'],'secondary':json.loads(r['language_secondary_json'] or '[]'),'confidence':r['language_confidence'],'sources':{},'method':'manual correction'};report['manual_preserved']+=1
  else:
   info=detect_language_profile({'channel_description':r['description'] or '', 'video_titles':'\n'.join(x.get('title') or '' for x in vids), 'video_descriptions':'\n'.join(x.get('description') or '' for x in vids if x.get('description'))},None)
   conn.execute('update influencers set language=?,language_method=?,language_secondary_json=?,language_confidence=?,language_sources_json=?,language_analyzed_at=?,updated_at=? where id=?',(info['language'],info['method'],json.dumps(info['secondary'],ensure_ascii=False),info['confidence'],json.dumps({'sources':info['sources'],'scores':info['scores'],'evidence':info['evidence']},ensure_ascii=False),utcnow(),utcnow(),r['id']))
  report['analyzed']+=1
  key=info['language'] or 'indetermined'
  if info.get('secondary'):key='multilingual_'+(info['language'] or 'unknown')
  report['counts'][key]=report['counts'].get(key,0)+1
  if len(report['examples'])<12:report['examples'].append({'id':r['id'],'channel':r['channel_name'],'language':info['language'],'secondary':info['secondary'],'confidence':info['confidence'],'country':r['country'],'sources':info.get('sources')})
  prof=profile_from_row(dict(r)|{'language':info['language'],'language_confidence':info['confidence'],'language_secondary_json':json.dumps(info['secondary'])},vids)
  for project in projects:
   has=conn.execute('select 1 from influencer_brand_associations where project_id=? and influencer_id=?',(project,r['id'])).fetchone()
   if has:
    score,reasons=associate_influencer(conn,project,r['id'],prof)
 conn.commit()
 # statistiques utiles rapport
 report['vintalyze_fr_with_email']=conn.execute("select count(distinct a.influencer_id) from influencer_brand_associations a join influencers i on i.id=a.influencer_id where a.project_id='vintalyze' and i.language='fr' and exists(select 1 from influencer_emails e where e.influencer_id=i.id and e.syntax_valid=1 and coalesce(e.status,'found')!='invalid')").fetchone()[0]
 Path('storage/language-reanalysis-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps(report,ensure_ascii=False))
 conn.close()
if __name__=='__main__':main()
