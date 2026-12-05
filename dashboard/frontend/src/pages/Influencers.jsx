import { useEffect, useMemo, useState } from 'react'
import { get, post, del } from '../api'
import { navTo } from '../App'
import './influencers.css'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts'

const statuses = [['new','Nouveau'],['qualified','Qualifié'],['contact_pending','À contacter'],['contacted','Contacté'],['replied','Répondu'],['excluded','Exclu'],['archived','Archivé']]
const cols = [
 ['avatar','Profil'],['channel_name','Chaîne'],['handle','YouTube'],['subscribers','Abonnés'],['video_count','Vidéos'],['total_views','Vues totales'],['avg_views','Vues moy.'],['median_views','Vues méd.'],['last_video_published_at','Dernière publication'],['primary_email','E-mail'],['language','Langue'],['country','Pays'],['relevance_score','Score'],['prospect_status','Statut'],['last_analyzed_at','Analysé']
]
const sortApi={channel_name:'name',video_count:'videos',avg_views:'avg',relevance_score:'score',last_video_published_at:'last',last_analyzed_at:'updated'}
const defaultCols=['avatar','channel_name','handle','subscribers','avg_views','last_video_published_at','primary_email','language','country','relevance_score','prospect_status']
const fmt = v => v == null || v === '' ? '—' : typeof v === 'number' ? v.toLocaleString('fr-FR') : String(v)
const dateShort = v => v ? String(v).slice(0,10) : '—'
const clip = (v,n=72) => (v||'').length>n ? v.slice(0,n-1)+'…' : (v||'')
const searchFullTitle = s => (s?.config?.queries||[]).join(', ')||s?.config?.channel_url||s?.config?.mode||s?.search_id||''
const searchTitle = s => {
  const queries=s?.config?.queries||[]
  if(queries.length>1)return `${clip(queries[0],52)} +${queries.length-1} requêtes`
  return clip(searchFullTitle(s),72)
}

export default function Influencers({ project, focus, clearFocus }) {
  const [overview,setOverview]=useState(null),[items,setItems]=useState([]),[total,setTotal]=useState(0)
  const [searches,setSearches]=useState([]),[presets,setPresets]=useState([]),[err,setErr]=useState(null)
  const [q,setQ]=useState(''),[status,setStatus]=useState(''),[hasEmail,setHasEmail]=useState(false),[minScore,setMinScore]=useState(''),[langFilter,setLangFilter]=useState(''),[countryFilter,setCountryFilter]=useState(''),[minLangConf,setMinLangConf]=useState(''),[includeUnknown,setIncludeUnknown]=useState(true),[langSettings,setLangSettings]=useState(null)
  const [sort,setSort]=useState('score'),[dir,setDir]=useState('desc'),[page,setPage]=useState(1),[searchFilter,setSearchFilter]=useState('')
  const [visible,setVisible]=useState(()=>new Set(defaultCols))
  const [showCols,setShowCols]=useState(false),[selected,setSelected]=useState(new Set()),[showAllSearches,setShowAllSearches]=useState(false)
  const [detailId,setDetailId]=useState(focus?.influencer_id||null)
  const [form,setForm]=useState({mode:'query',queries:'',similar_channels:'',channel_url:'',target_count:8,video_count:8,detail_count:3,scan_emails:true,scan_vanity:true,min_subscribers:'',country:'',language:'',require_email:false,preset_name:'',use_brand_context:true})

  const load=()=>{
    if(!project)return
    get(`/api/influencers/overview?project_id=${project}`).then(setOverview).catch(e=>setErr(e.message))
    const params=new URLSearchParams({project_id:project,q,status,has_email:hasEmail?'1':'0',sort,direction:dir,page:String(page),per_page:'20'})
    if(minScore)params.set('min_score',minScore);if(langFilter)params.set('languages',langFilter);if(countryFilter)params.set('country',countryFilter);if(minLangConf)params.set('min_language_confidence',minLangConf);if(searchFilter)params.set('search_id',searchFilter);params.set('include_unknown_language',includeUnknown?'1':'0')
    get('/api/influencers?'+params).then(d=>{setItems(d.items);setTotal(d.total)}).catch(e=>setErr(e.message))
    get(`/api/influencers/searches?project_id=${project}&limit=8`).then(d=>setSearches(d.items)).catch(()=>{})
    get(`/api/influencers/presets?project_id=${project}`).then(d=>setPresets(d.items)).catch(()=>{});get(`/api/influencers/settings/language?project_id=${project}`).then(setLangSettings).catch(()=>{})
  }
  useEffect(load,[project,q,status,hasEmail,minScore,langFilter,countryFilter,minLangConf,includeUnknown,searchFilter,sort,dir,page])
  useEffect(()=>{const t=setInterval(()=>{if(project)get(`/api/influencers/searches?project_id=${project}&limit=8`).then(d=>setSearches(d.items)).catch(()=>{})},3500);return()=>clearInterval(t)},[project])
  useEffect(()=>{if(focus?.influencer_id)setDetailId(focus.influencer_id)},[focus])
  useEffect(()=>{setSearchFilter('');setPage(1)},[project])

  const launch=async e=>{
    e.preventDefault();setErr(null)
    const cfg={...form,target_count:+form.target_count,video_count:+form.video_count,detail_count:+form.detail_count,
      queries:form.queries.split('\n').map(x=>x.trim()).filter(Boolean),similar_channels:form.similar_channels.split('\n').map(x=>x.trim()).filter(Boolean),
      min_subscribers:form.min_subscribers?+form.min_subscribers:null,max_subscribers:null,
      min_avg_views:null,min_score:null,recent_days:null,
      preset_name:form.preset_name||null,target_languages:String(form.target_languages||form.language||"").split(",").map(x=>x.trim()).filter(Boolean)}
    try{await post(`/api/influencers/searches?project_id=${project}`,cfg);load()}catch(x){setErr(x.message)}
  }
  const analyzeDirect=async()=>{
    if(!form.channel_url)return;setErr(null)
    try{const r=await post(`/api/influencers/analyze?project_id=${project}`,{channel_url:form.channel_url,video_count:+form.video_count,scan_emails:form.scan_emails});setDetailId(r.id);load()}catch(x){setErr(x.message)}
  }
  const patchOne=async(id,body)=>{try{await fetchPatch(`/api/influencers/${id}?project_id=${project}`,body);load();if(detailId===id)setDetailId(0+id)}catch(e){setErr(e.message)}}
  const bulk=body=>{selected.forEach(id=>patchOne(id,body));setSelected(new Set())}
  const addContacts=async ids=>{
    try{
      const r=await post(`/api/influencers/crm/contacts?project_id=${project}`,{influencer_ids:ids})
      if(r.errors?.length)setErr(r.errors.join(' · '))
      setSelected(new Set());load()
    }catch(e){setErr(e.message)}
  }
  const exportUrl=`/api/influencers/export.csv?project_id=${project}`
  const active=searches.filter(s=>['pending','running'].includes(s.status))
  const visibleSearches=showAllSearches?searches:searches.filter((s,i)=>i<3||['pending','running'].includes(s.status))
  const filteredSearch=useMemo(()=>searches.find(s=>s.search_id===searchFilter),[searches,searchFilter])
  const showSearchResults=s=>{setSearchFilter(s.search_id);setPage(1);setSelected(new Set())}
  const clearSearchFilter=()=>{setSearchFilter('');setPage(1)}

  return <div className="influencers-page">
    <div className="page-head"><div><h2>Influenceurs YouTube</h2><p className="dim">Recherche réelle, analyse publique, qualification et prospection validée manuellement.</p></div><a className="btn secondary" href={exportUrl}>Export CSV</a></div>
    {err&&<div className="error-box">{err}</div>}
    <section className="stat-grid influencer-stats">
      {[['Découverts',overview?.total],['Avec e-mail',overview?.with_email],['Pertinents',overview?.relevant],['Contactés',overview?.contacted],['Réponses',overview?.replies],['Taux e-mail',overview?overview.email_rate+'%':'—'],['Taux réponse',overview?overview.response_rate+'%':'—']].map(([l,v])=><div className="stat-card" key={l}><span>{l}</span><strong>{v??'—'}</strong></div>)}
    </section>

    <section className="card influencer-search-card">
      <div className="section-title"><div><h3>Nouvelle recherche</h3><p className="small dim">Exécution asynchrone, progression réelle, persistance et arrêt possible.</p></div>{presets.length>0&&<select defaultValue="" onChange={e=>{const p=presets.find(x=>String(x.id)===e.target.value);if(p)setForm({...form,...p.config,queries:(p.config.queries||[]).join('\n'),similar_channels:(p.config.similar_channels||[]).join('\n')})}}><option value="">charger un preset…</option>{presets.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select>}</div>
      <form onSubmit={launch} className="influencer-search-form">
        <label>Mode<select value={form.mode} onChange={e=>setForm({...form,mode:e.target.value})}><option value="query">mots-clés / thématique</option><option value="site">contexte de la marque / URL SaaS</option><option value="similar">chaînes similaires</option><option value="direct">chaîne directe</option></select></label>
        {form.mode==='similar'?<label className="span2">Chaînes sources (une par ligne)<textarea value={form.similar_channels} onChange={e=>setForm({...form,similar_channels:e.target.value})} placeholder="@AupianoFr"/></label>:form.mode==='direct'?<label className="span2">URL ou handle de chaîne<input value={form.channel_url} onChange={e=>setForm({...form,channel_url:e.target.value})} placeholder="https://www.youtube.com/@…"/></label>:<label className="span2">Mots-clés / thèmes (une recherche par ligne)<textarea value={form.queries} onChange={e=>setForm({...form,queries:e.target.value})} placeholder={project==='pianity'?'Apprendre le piano\nPiano Synthesia':'Vinted achat-revente\nBusiness Vinted'}/></label>}
        <label>Nombre cible<input type="number" min="1" max="50" value={form.target_count} onChange={e=>setForm({...form,target_count:e.target.value})}/></label>
        <label>Vidéos analysées<input type="number" min="1" max="20" value={form.video_count} onChange={e=>setForm({...form,video_count:e.target.value})}/></label>
        <label>Abonnés min<input type="number" value={form.min_subscribers} onChange={e=>setForm({...form,min_subscribers:e.target.value})}/></label>
        <label>Pays<input value={form.country} onChange={e=>setForm({...form,country:e.target.value})} placeholder="France"/></label>
        <label>Langues cibles<input value={form.target_languages||form.language} onChange={e=>setForm({...form,target_languages:e.target.value,language:e.target.value.split(",")[0]})} placeholder="fr,en"/></label>
        <label className="check"><input type="checkbox" checked={form.scan_emails} onChange={e=>setForm({...form,scan_emails:e.target.checked})}/> chercher e-mails publics</label>
        <label className="check"><input type="checkbox" checked={form.scan_vanity} onChange={e=>setForm({...form,scan_vanity:e.target.checked})}/> tester domaines simples</label>
        <label className="check"><input type="checkbox" checked={form.require_email} onChange={e=>setForm({...form,require_email:e.target.checked})}/> e-mail obligatoire</label>
        <label className="check"><input type="checkbox" checked={form.use_brand_context} onChange={e=>setForm({...form,use_brand_context:e.target.checked})}/> contexte marque</label>
        <label>Nom preset (optionnel)<input value={form.preset_name} onChange={e=>setForm({...form,preset_name:e.target.value})}/></label>
        <div className="form-actions"><button type="submit">Lancer la recherche</button>{form.mode==='direct'&&<button type="button" className="secondary" onClick={analyzeDirect}>Analyser immédiatement</button>}</div>
      </form>
    </section>

    <section className="card search-history-card"><div className="section-title"><h3>Recherches</h3><div className="history-actions"><span className="small dim">{active.length?`${active.length} en cours`:'aucune recherche active'}</span>{searches.length>3&&<button className="tiny secondary" onClick={()=>setShowAllSearches(!showAllSearches)}>{showAllSearches?'réduire':'voir tout'}</button>}</div></div>
      <div className="search-run-list compact-list">{searches.length?visibleSearches.map(s=>{
        const running=['pending','running'].includes(s.status)
        return <div className={`search-run compact ${s.status}`} key={s.search_id}>
          <div className="run-compact" title={searchFullTitle(s)}>
            <span className={`status-dot status-${s.status}`}/>
            <div className="run-text">
              <div className="run-title"><strong>{searchTitle(s)}</strong><span className={`badge status-${s.status}`}>{s.status}</span></div>
              <div className="run-meta">{dateShort(s.created_at)} · {s.total_targets||0} candidates · {s.analyzed_count||0} analysées · {s.discovered_count||0} retenues · {s.emails_found_count||0} e-mails · {s.errors_count||0} erreurs</div>
              {running&&<div className="progress compact-progress"><i style={{width:`${s.progress_percent||0}%`}}/></div>}
              {running&&s.current_step&&<div className="run-step">{s.current_step}</div>}
            </div>
            <div className="run-actions compact-actions"><button className="tiny secondary" onClick={()=>showSearchResults(s)}>{searchFilter===s.search_id?'Filtrée':'Résultats'}</button>{running&&<button className="tiny danger" onClick={()=>post(`/api/influencers/searches/${s.search_id}/cancel?project_id=${project}`,{}).then(load)}>Arrêter</button>}</div>
          </div>
          {s.error&&<div className="small error-text run-error">{s.error}</div>}
        </div>
      }):<div className="empty-state">Aucune recherche lancée pour cette marque.</div>}</div>
    </section>

    <section className="card influencer-table-card"><div className="table-toolbar">
      <input className="table-search" value={q} onChange={e=>{setQ(e.target.value);setPage(1)}} placeholder="Recherche instantanée…"/>
      <select value={status} onChange={e=>setStatus(e.target.value)}><option value="">tous statuts</option>{statuses.map(([v,l])=><option key={v} value={v}>{l}</option>)}</select>
      <label className="check"><input type="checkbox" checked={hasEmail} onChange={e=>setHasEmail(e.target.checked)}/> avec e-mail</label>
      <input className="score-filter" type="number" placeholder="score ≥" value={minScore} onChange={e=>setMinScore(e.target.value)}/>
      <input className="score-filter" value={langFilter} onChange={e=>setLangFilter(e.target.value)} placeholder="langues fr,en" title="Filtre langues, séparées par virgule"/>
      <input className="score-filter" value={countryFilter} onChange={e=>setCountryFilter(e.target.value)} placeholder="pays" title="Filtre pays indépendant"/>
      <input className="score-filter" type="number" min="0" max="100" value={minLangConf} onChange={e=>setMinLangConf(e.target.value)} placeholder="confiance ≥" title="Confiance linguistique minimale"/>
      <label className="check"><input type="checkbox" checked={includeUnknown} onChange={e=>setIncludeUnknown(e.target.checked)}/> inclure indéterminées</label>
      {searchFilter&&<span className="search-filter-chip" title={searchTitle(filteredSearch)||searchFilter}><span className="chip-label">recherche : {searchTitle(filteredSearch)||searchFilter}</span><button className="tiny" onClick={clearSearchFilter}>tout voir</button></span>}
      <div className="col-picker"><button className="secondary" onClick={()=>setShowCols(!showCols)}>Colonnes</button>{showCols&&<div className="col-menu">{cols.map(([k,l])=><label key={k}><input type="checkbox" checked={visible.has(k)} onChange={()=>{const n=new Set(visible);n.has(k)?n.delete(k):n.add(k);setVisible(n)}}/>{l}</label>)}</div>}</div>
      {selected.size>0&&<><button className="tiny" onClick={()=>bulk({favorite:true})}>☆ favoris</button><button className="tiny" onClick={()=>bulk({prospect_status:'contact_pending'})}>à contacter</button><button className="tiny primary" onClick={()=>addContacts([...selected])}>Ajouter aux contacts</button><button className="tiny danger" onClick={()=>bulk({archived:true})}>archiver</button></>}
    </div>
    <div className="table-wrap"><table className="influencer-table"><thead><tr><th><input type="checkbox" checked={items.length&&items.every(x=>selected.has(x.id))} onChange={e=>setSelected(e.target.checked?new Set(items.map(x=>x.id)):new Set())}/></th>{cols.filter(c=>visible.has(c[0])).map(([k,l])=><th key={k} onClick={()=>{const sk=sortApi[k]||k;if(sort===sk)setDir(dir==='asc'?'desc':'asc');else{setSort(sk);setDir('desc')}}}>{l}{sort===(sortApi[k]||k)?(dir==='asc'?' ↑':' ↓'):''}</th>)}<th>Actions</th></tr></thead>
    <tbody>{items.map(x=><tr key={x.id} className={selected.has(x.id)?'selected':''}><td><input type="checkbox" checked={selected.has(x.id)} onChange={e=>{const n=new Set(selected);e.target.checked?n.add(x.id):n.delete(x.id);setSelected(n)}}/></td>
      {cols.filter(c=>visible.has(c[0])).map(([k])=><td key={k} onClick={()=>setDetailId(x.id)}>{
        k==='avatar'?<div className="channel-cell"><img src={x.avatar_url||''} alt=""/>{x.favorite?'★':''}</div>:
        k==='channel_name'?<strong>{x.channel_name}</strong>:
        k==='handle'?<span className="mono">{x.handle||'—'}</span>:
        k==='primary_email'?x.primary_email?<span className="email-found">{x.primary_email}</span>:<span className="dim">introuvable</span>:
        k==='language'?x.language?<span className={`lang-chip ${x.language_confidence>=70?'high':x.language_confidence>=42?'mid':'low'}`} title={`confiance ${x.language_confidence||0}%`}>{x.language}{x.language_secondary?.length?' +'+x.language_secondary.length:''}</span>:<span className="dim">indéterminée</span>:
        k==='relevance_score'?<span className={`score-chip s${Math.floor((x.relevance_score||0)/25)}`}>{x.relevance_score??'—'}</span>:
        k==='prospect_status'?<span className={`badge prospect-${x.prospect_status}`}>{statuses.find(s=>s[0]===x.prospect_status)?.[1]||x.prospect_status}</span>:
        k.includes('at')?dateShort(x[k]):fmt(x[k])
      }</td>)}
      <td className="row-actions"><button className="tiny" onClick={()=>setDetailId(x.id)}>Fiche</button><button className="tiny primary" title="Ajouter aux contacts commerciaux" onClick={()=>addContacts([x.id])}>+ contact</button><a className="tiny secondary" href={x.channel_url} target="_blank">YouTube</a><button className="tiny" onClick={()=>navTo('influencer-mail',{influencer_id:x.id})}>E-mail</button></td></tr>)}
    </tbody></table>{!items.length&&<div className="empty-state">{searchFilter?'Aucun profil rattaché à cette recherche avec les filtres actuels.':'Aucun influenceur pour ces filtres. Lancez une recherche réelle ou élargissez les critères.'}</div>}</div>
    <div className="pagination"><button disabled={page<=1} onClick={()=>setPage(page-1)}>←</button><span>page {page} · {total} profils</span><button disabled={page*20>=total} onClick={()=>setPage(page+1)}>→</button></div></section>
    {detailId&&<InfluencerDetail id={detailId} project={project} close={()=>{setDetailId(null);clearFocus?.();load()}} onError={setErr}/>}
  </div>
}

async function fetchPatch(path,body){const r=await fetch((import.meta.env.DEV?'http://127.0.0.1:8765':'')+path,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(!r.ok)throw new Error((await r.json()).detail||r.statusText);return r.json()}

function InfluencerDetail({id,project,close,onError}){
  const [d,setD]=useState(null),[busy,setBusy]=useState(false)
  const load=()=>get(`/api/influencers/${id}?project_id=${project}`).then(setD).catch(e=>onError(e.message))
  useEffect(()=>{setD(null);load()},[id,project])
  if(!d)return <aside className="influencer-drawer"><button className="drawer-close" onClick={close}>×</button><p>chargement…</p></aside>
  const chart=(d.videos||[]).slice(0,10).reverse().map(v=>({name:(v.title||'').slice(0,18),vues:v.view_count||0}))
  const patch=async b=>{await fetchPatch(`/api/influencers/${id}?project_id=${project}`,b);load()}
  return <aside className="influencer-drawer"><button className="drawer-close" onClick={close}>×</button>
    {d.banner_url&&<div className="drawer-banner" style={{backgroundImage:`url(${d.banner_url})`}}/>}
    <div className="drawer-profile"><img src={d.avatar_url||''} alt=""/><div><h3>{d.channel_name}</h3><a href={d.channel_url} target="_blank">{d.handle||d.channel_url}</a><p className="small dim">{d.country||'pays indisponible'} · {d.joined_at_text||'ancienneté indisponible'}</p></div></div>
    <p className="drawer-desc">{d.description||'description publique indisponible'}</p>
    <div className="mini-stats">{[['Abonnés',d.subscribers_text||fmt(d.subscribers)],['Vidéos',d.video_count_text||fmt(d.video_count)],['Vues totales',d.total_views_text||fmt(d.total_views)],['Moyenne échantillon',fmt(d.avg_views)],['Vidéos longues',`${d.regular_videos_count||0} · moy. ${fmt(d.avg_regular_views)}`],['Shorts',`${d.short_videos_count||0} · moy. ${fmt(d.avg_short_views)}`],['Échantillon',`${fmt(d.videos_sampled)} vidéos`],['Médiane',fmt(d.median_views)],['Min / max',`${fmt(d.min_views)} / ${fmt(d.max_views)}`]].map(([l,v])=><div key={l}><span>{l}</span><strong>{v||'—'}</strong></div>)}</div>
    <section><h4>Score de pertinence <span className={`score-chip s${Math.floor((d.relevance_score||0)/25)}`}>{d.relevance_score??'—'}/100</span></h4><p className="small dim">{d.relevance_method}</p><ul className="reasons">{(d.relevance_reasons||[]).map((r,i)=><li key={i}>{r}</li>)}</ul></section>
    <section><h4>Coordonnées publiques</h4>{d.emails.length?d.emails.map(e=><div className="email-row" key={e.id}><strong>{e.email}</strong><span className={`badge mail-${e.status}`}>{e.status}</span><span className="small dim">{e.source_type} · <a href={e.source_url} target="_blank">source</a></span><details><summary>contexte</summary><p className="small">{e.context_snippet}</p></details><div><button className="tiny" onClick={()=>fetchPatch(`/api/influencers/emails/${e.id}?project_id=${project}`,{status:'validated_manual'}).then(load)}>valider</button><button className="tiny danger" onClick={()=>fetchPatch(`/api/influencers/emails/${e.id}?project_id=${project}`,{status:'invalid'}).then(load)}>invalide</button></div></div>):<div className="empty-state compact">Aucune adresse publique trouvée. YouTube masque souvent l’e-mail professionnel derrière connexion/captcha — non contourné.</div>}</section>
    <section><h4>Dernières vidéos</h4>{chart.length>0&&<div className="chart-box"><ResponsiveContainer width="100%" height={170}><BarChart data={chart}><XAxis dataKey="name" hide/><YAxis width={45}/><Tooltip/><Bar dataKey="vues" fill="#A391FF" radius={[4,4,0,0]}/></BarChart></ResponsiveContainer></div>}
    <div className="video-list">{(d.videos||[]).slice(0,8).map(v=><a className="video-row" href={v.url} target="_blank" key={v.id}><img src={v.thumbnail_url||''} alt=""/><div><strong>{v.title}</strong><span className="small dim">{v.video_format==='short'?'Short · ':v.video_format==='short_possible'?'short possible · ':''}{dateShort(v.published_at)} · {fmt(v.view_count)} vues · {fmt(v.like_count)} likes · {fmt(v.comment_count)} commentaires</span></div></a>)}</div></section>
    <section><h4>Liens et réseaux</h4><div className="link-cloud">{(d.external_links||[]).map(x=><a key={x} href={x} target="_blank">{new URL(x).hostname}</a>)}</div><p className="small dim">{Object.entries(d.socials||{}).map(([k,v])=>`${k}: ${v}`).join(' · ')||'réseaux indisponibles'}</p></section>
    <section><h4>Historique</h4><div className="event-list">{(d.events||[]).map(e=><div key={e.id}><span>{dateShort(e.occurred_at)}</span><strong>{e.event_type}</strong><p>{e.summary}</p></div>)}{!d.events?.length&&<p className="small dim">aucun événement</p>}</div></section>
    <section><h4>Notes personnelles</h4><textarea className="notes-editor" defaultValue={d.notes||''} placeholder="Notes internes, angle de collaboration, retours…" onBlur={e=>patch({notes:e.target.value})}/><p className="small dim">Langue: {d.language||'indéterminée'} ({d.language_confidence||0}%) {d.language_method?` — ${d.language_method}`:''} · correction: <select value={d.language||''} onChange={e=>fetchPatch(`/api/influencers/${id}/language?project_id=${project}`,{language:e.target.value||null}).then(load)}><option value="">indéterminée</option><option value="fr">français</option><option value="en">anglais</option><option value="es">espagnol</option><option value="de">allemand</option></select> · sources {(d.language_sources?.sources||[]).join(', ')||'indisponibles'} · données calculées sur {d.videos_sampled||0} vidéos récentes maximum.</p></section>
    <div className="drawer-actions"><select value={d.prospect_status} onChange={e=>patch({prospect_status:e.target.value})}>{statuses.map(([v,l])=><option key={v} value={v}>{l}</option>)}</select><button className="secondary" onClick={()=>patch({favorite:!d.favorite})}>{d.favorite?'retirer favori':'favori'}</button><button className="secondary" disabled={busy} onClick={async()=>{setBusy(true);await post(`/api/influencers/${id}/refresh?project_id=${project}`,{}).catch(e=>onError(e.message));setBusy(false);load()}}>{busy?'actualisation…':'actualiser'}</button><button className="primary" onClick={async()=>{try{await post(`/api/influencers/crm/contacts?project_id=${project}`,{influencer_ids:[id]});navTo('influencer-mail',{influencer_id:id})}catch(e){onError(e.message)}}}>Ajouter aux contacts</button><button onClick={()=>navTo('influencer-mail',{influencer_id:id})}>rédiger un e-mail</button><button className="danger" onClick={()=>patch({archived:true}).then(close)}>archiver</button></div>
  </aside>
}
