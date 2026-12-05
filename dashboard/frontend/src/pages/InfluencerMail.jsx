import { useEffect, useMemo, useState } from 'react'
import { get, post, put } from '../api'
import { navTo } from '../App'
import './influencers.css'

const apiPatch=async(path,body)=>{const r=await fetch((import.meta.env.DEV?'http://127.0.0.1:8765':'')+path,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(!r.ok)throw new Error((await r.json()).detail||r.statusText);return r.json()}
const short=(s,n=110)=>(s||'').length>n?s.slice(0,n-1)+'…':(s||'')
const dt=s=>s?String(s).slice(0,16).replace('T',' '):'—'
const boxes=[
 ['all','Tous'],['to_contact','À contacter'],['drafts','Brouillons'],['waiting','En attente'],['replies','Réponses'],['followup','À relancer'],['discussion','En discussion'],['partnership','Partenariats'],['refused','Refusés'],['archived','Archivés']
]
const statusLabel={discovered:'découvert',contact_pending:'à contacter',contacted:'contacté',waiting_reply:'attente réponse',replied:'réponse reçue',followup_due:'à relancer',in_discussion:'en discussion',partnership:'partenariat',refused:'refusé',excluded:'exclu',archived:'archivé'}
const finalStatuses=['completed','failed','cancelled','interrupted','error']

export default function InfluencerMail({project,focus}){
 const [box,setBox]=useState('all'),[contacts,setContacts]=useState({items:[],counts:{}}),[dashboard,setDashboard]=useState(null)
 const [accounts,setAccounts]=useState([]),[templates,setTemplates]=useState([]),[sync,setSync]=useState(null),[settings,setSettings]=useState(null)
 const [selectedId,setSelectedId]=useState(null),[dossier,setDossier]=useState(null),[conv,setConv]=useState(null)
 const [composer,setComposer]=useState(null),[err,setErr]=useState(null),[notice,setNotice]=useState(null)
 const [assistantOpen,setAssistantOpen]=useState(true),[assistantTab,setAssistantTab]=useState('analysis'),[mission,setMission]=useState(null)
 const [instructions,setInstructions]=useState(''),[showAccount,setShowAccount]=useState(false),[showTpl,setShowTpl]=useState(false),[showSettings,setShowSettings]=useState(false)
 const [devinCaps,setDevinCaps]=useState(null),[model,setModel]=useState(''),[thought,setThought]=useState('')

 const loadLists=()=>{if(!project)return
  get(`/api/influencers/crm/contacts?project_id=${project}&box=${box}`).then(setContacts).catch(e=>setErr(e.message))
  get(`/api/influencers/crm/dashboard?project_id=${project}`).then(setDashboard).catch(()=>{})
  get(`/api/influencers/mail/accounts?project_id=${project}`).then(d=>setAccounts(d.items)).catch(()=>{})
  get(`/api/influencers/mail/templates?project_id=${project}`).then(d=>setTemplates(d.items)).catch(()=>{})
  get(`/api/influencers/mail/sync/status?project_id=${project}`).then(setSync).catch(()=>{})
  get(`/api/influencers/crm/followup-settings?project_id=${project}`).then(setSettings).catch(()=>{})
  get('/api/devin/capabilities').then(setDevinCaps).catch(()=>{})
 }
 const loadDossier=id=>{
  if(!id||!project)return setDossier(null)
  get(`/api/influencers/crm/contacts/${id}?project_id=${project}`).then(d=>{
    setDossier(d)
    const first=(d.conversations||[])[0]
    if(first)get(`/api/influencers/mail/conversations/${first.id}?project_id=${project}`).then(setConv).catch(()=>setConv(null))
    else setConv(null)
  }).catch(e=>{setErr(e.message);setDossier(null);setConv(null)})
 }
 useEffect(loadLists,[project,box])
 useEffect(()=>{if(focus?.influencer_id){setSelectedId(focus.influencer_id);setAssistantOpen(true)}},[focus])
 useEffect(()=>{loadDossier(selectedId)},[selectedId,project])

 const selectedContact=useMemo(()=>contacts.items.find(x=>x.id===selectedId),[contacts,selectedId])
 const addContact=async id=>{try{await post(`/api/influencers/crm/contacts?project_id=${project}`,{influencer_ids:[id]});setNotice('contact commercial initialisé — aucun e-mail envoyé');loadLists();loadDossier(id)}catch(e){setErr(e.message)}}
 const startMission=async(type,objective='',extra={})=>{
  if(!selectedId&&type!=='influencer_performance_review')return setErr('sélectionnez d’abord un contact')
  setErr(null);setAssistantOpen(true)
  try{
    const r=await post(`/api/influencers/devin/missions?project_id=${project}`,{
      mission_type:type,influencer_id:selectedId,conversation_id:extra.conversation_id||conv?.id||null,
      objective:objective||instructions,instructions:instructions,force:!!extra.force,model:model||null,thought:thought||null
    })
    setMission(r);setAssistantTab(type==='influencer_chat'?'chat':type.includes('draft')||type==='influencer_followup'?'drafts':type.includes('reply')?'reply':'analysis')
  }catch(e){setErr(e.message)}
 }
 useEffect(()=>{
  if(!mission?.mission_id||finalStatuses.includes(mission.status))return
  const t=setInterval(async()=>{
    try{
      const m=await get(`/api/influencers/devin/missions/${mission.mission_id}?project_id=${project}`)
      setMission(m)
      if(finalStatuses.includes(m.status)){loadDossier(selectedId);loadLists()}
    }catch(e){setErr(e.message)}
  },2200)
  return()=>clearInterval(t)
 },[mission?.mission_id,mission?.status,project,selectedId])

 const openComposer=async(seed={})=>{
  const inf=seed.influencer||dossier
  const account_id=seed.account_id||conv?.email_account_id||accounts[0]?.id||''
  const emails=(inf?.emails||[]).filter(e=>e.syntax_valid&&e.status!=='invalid')
  setComposer({
    influencer_id:seed.influencer_id??inf?.id??null,influencer:inf,account_id,
    to_email:seed.to_email??emails.find(e=>e.is_primary)?.email??emails[0]?.email??conv?.recipient_email??'',
    subject:seed.subject??(conv?`Re: ${conv.subject}`:''),body:seed.body??'',conversation_id:seed.conversation_id??conv?.id??null,draft_id:seed.draft_id??null
  })
 }
 const saveDraft=async(send=false)=>{
  if(!composer)return
  const body={influencer_id:composer.influencer_id,account_id:+composer.account_id,to_email:composer.to_email,subject:composer.subject,body:composer.body,conversation_id:composer.conversation_id}
  try{
    let mid=composer.draft_id
    if(mid)await put(`/api/influencers/mail/messages/${mid}/draft?project_id=${project}`,body)
    else mid=(await post(`/api/influencers/mail/drafts?project_id=${project}`,body)).id
    if(send){
      if(!window.confirm('Valider ce contenu exact et envoyer réellement cet e-mail maintenant ?'))return
      const v=await post(`/api/influencers/mail/messages/${mid}/validate?project_id=${project}`,{})
      await post(`/api/influencers/mail/messages/${mid}/send?project_id=${project}`,{validation_hash:v.validation_hash})
      setNotice('e-mail accepté par le serveur SMTP — suivi programmé côté backend')
    }else setNotice('brouillon enregistré — validation requise avant envoi')
    setComposer(null);loadDossier(selectedId);loadLists()
  }catch(e){setErr(e.message)}
 }
 const applyAiDraft=async(result,draft,index)=>{
  try{
    const accountId=conv?.email_account_id||accounts[0]?.id
    const r=await post(`/api/influencers/crm/ai-drafts?project_id=${project}`,{mission_id:result.mission_id,draft_index:index,account_id:accountId,conversation_id:conv?.id||null})
    setNotice('variante Devin enregistrée comme brouillon — relisez, modifiez puis validez')
    loadDossier(selectedId);loadLists()
    openComposer({draft_id:r.draft_id,conversation_id:r.conversation_id,subject:draft.subject,body:draft.body,to_email:composer?.to_email})
  }catch(e){setErr(e.message)}
 }
 const saveAiTemplate=async(result,draft)=>{
  try{
    const stamp=new Date().toISOString().slice(0,16).replace(/[:T]/g,'-')
    const name=`devin-${(dossier?.handle||result.result_type||'message').replace(/[^a-z0-9]+/gi,'-').toLowerCase()}-${stamp}`
    await post(`/api/influencers/mail/templates?project_id=${project}`,{name,language:draft.language||dossier?.language||'fr',subject:draft.subject,body:draft.body,category:'personalized',approach:draft.approach||null,source_mission_id:result.mission_id})
    setNotice('message enregistré comme template personnalisé — relisez-le avant réutilisation');setShowTpl(true);loadLists()
  }catch(e){setErr(e.message)}
 }

 return <div className="mail-page crm-page">
  <div className="page-head"><div><h2>Messagerie CRM Influenceurs</h2><p className="dim">Contacts commerciaux, conversations, relances surveillées et assistant Devin. Aucun envoi sans validation humaine.</p></div>
   <div className="head-actions"><button className="secondary" onClick={()=>setShowSettings(!showSettings)}>Suivi & IA</button><button className="secondary" onClick={()=>setShowAccount(!showAccount)}>Comptes</button><button className="secondary" onClick={()=>setShowTpl(!showTpl)}>Templates</button><button onClick={()=>openComposer({})}>Nouveau message</button><button className={assistantOpen?'secondary':''} onClick={()=>setAssistantOpen(!assistantOpen)}>Assistant Devin</button></div></div>
  {err&&<div className="error-box">{err}<button onClick={()=>setErr(null)}>×</button></div>}
  {notice&&<div className="notice-box">{notice}<button onClick={()=>setNotice(null)}>×</button></div>}
  <CrmDashboard dashboard={dashboard} sync={sync} project={project} reload={loadLists}/>
  {showSettings&&<FollowupSettings project={project} settings={settings} reload={loadLists}/>}
  {showAccount&&<Accounts project={project} accounts={accounts} reload={loadLists} sync={sync}/>}
  {showTpl&&<TemplateEditor project={project} templates={templates} reload={loadLists}/>}

  <div className={`crm-layout ${assistantOpen?'with-assistant':''}`}>
   <aside className="crm-contacts">
    <nav className="crm-boxes">{boxes.map(([k,l])=><button key={k} className={box===k?'active':''} onClick={()=>setBox(k)}><span>{l}</span><b>{contacts.counts?.[k]??0}</b></button>)}</nav>
    <div className="contact-list">{contacts.items.map(c=><button key={c.id} className={`contact-card ${selectedId===c.id?'active':''}`} onClick={()=>setSelectedId(c.id)}>
      <img src={c.avatar_url||''} alt=""/>
      <span className="contact-main"><strong>{c.channel_name}</strong><small>{c.language||'langue ?'} · {statusLabel[c.crm_status]||c.crm_status}</small><small>{short(c.primary_email||'coordonnées manquantes',42)}</small><small>activité {dt(c.last_activity)}</small></span>
      <span className="contact-indicators">{c.unread_count>0&&<i className="dot unread" title="message non lu"/>}{c.draft_count>0&&<em title="brouillon">✎</em>}{c.next_action_at&&<em title="prochaine action">⏱</em>}{c.open_actions>0&&<b>{c.open_actions}</b>}</span>
    </button>)}
    {!contacts.items.length&&<div className="empty-state compact">Aucun contact dans cette catégorie. Ajoutez des créateurs depuis le dashboard Influenceurs.</div>}</div>
   </aside>

   <main className="crm-center">
    {!dossier?<div className="mail-empty"><h3>Sélectionnez un contact commercial</h3><p>Le dossier central affichera la chronologie complète, les brouillons, les échéances et les décisions.</p></div>:
    <>
     <ContactHeader dossier={dossier} contact={selectedContact} conv={conv} addContact={addContact} startMission={startMission} openComposer={openComposer}/>
     <div className="center-scroll">
      {conv?<Conversation conv={conv} project={project} openComposer={openComposer} startMission={startMission}/>:<NoConversation dossier={dossier} openComposer={openComposer}/>}
      <CommercialDossier dossier={dossier} project={project} reload={()=>loadDossier(selectedId)}/>
     </div>
     {composer&&<Composer composer={composer} setComposer={setComposer} accounts={accounts} templates={templates} project={project} close={()=>setComposer(null)} save={saveDraft}/>}
    </>}
   </main>

   {assistantOpen&&<DevinPanel dossier={dossier} tab={assistantTab} setTab={setAssistantTab} mission={mission} setMission={setMission} startMission={startMission} instructions={instructions} setInstructions={setInstructions} applyAiDraft={applyAiDraft} saveAiTemplate={saveAiTemplate} project={project} caps={devinCaps} model={model} setModel={setModel} thought={thought} setThought={setThought}/>}
  </div>
 </div>
}

function CrmDashboard({dashboard,sync,project,reload}){
 if(!dashboard)return null
 const s=dashboard.stats||{}
 const cards=[['Contacts',s.contacts],['À traiter',s.to_contact],['Brouillons',s.drafts],['Contactés',s.contacted],['Réponses',s.replies],['Sans réponse',s.without_reply],['À relancer',s.followups],['Discussions',s.discussions],['Partenariats',s.partnerships],['Taux réponse',s.response_rate?`${s.response_rate}%`:'0%']]
 return <section className="crm-summary"><div className="crm-stats">{cards.map(([l,v])=><div key={l}><span>{l}</span><strong>{v??0}</strong></div>)}</div>
  <div className="sync-state"><strong>{sync?.scheduler?.active?'Surveillance locale active':'Surveillance inactive'}</strong><span>{sync?.scheduler?.honest_note}</span><button className="tiny secondary" onClick={()=>post(`/api/influencers/crm/followups/scan?project_id=${project}`,{}).then(reload)}>examiner les relances</button></div>
  {!!dashboard.actions?.length&&<div className="recommended-actions"><strong>Actions recommandées</strong>{dashboard.actions.slice(0,5).map(a=><div key={a.id}><span>{a.title}</span><small>{a.reason}</small><button className="tiny secondary" onClick={()=>apiPatch(`/api/influencers/crm/actions/${a.id}?project_id=${project}`,{status:'done'}).then(reload)}>fait</button></div>)}</div>}
 </section>
}

function ContactHeader({dossier,contact,conv,addContact,startMission,openComposer}){
 const missing=dossier.contact_missing_info
 return <header className="contact-header">
  <img src={dossier.avatar_url||''} alt=""/><div className="contact-title"><h3>{dossier.channel_name}</h3><p>{dossier.handle} · {dossier.language||'langue indéterminée'} · {dossier.subscribers_text||`${dossier.subscribers||'—'} abonnés`}</p><p className={missing?'warning-text':'dim'}>{missing?'Coordonnées manquantes — ajout possible, envoi impossible sans adresse valide':(dossier.emails?.[0]?.email||conv?.recipient_email||'aucune adresse')}</p></div>
  <div className="contact-actions">
   {!dossier.is_contact&&<button onClick={()=>addContact(dossier.id)}>Ajouter aux contacts</button>}
   <button className="secondary" onClick={()=>startMission('influencer_analysis','Analyser ce profil pour la marque active')}>Analyser avec Devin</button>
   <button onClick={()=>startMission('influencer_outreach_draft','Rédiger plusieurs propositions de premier contact')}>Rédiger avec Devin</button>
   <button className="secondary" onClick={()=>openComposer({})}>rédiger manuellement</button>
   <button className="secondary" onClick={()=>navTo('influencers',{influencer_id:dossier.id})}>fiche découverte</button>
  </div>
 </header>
}

function NoConversation({dossier,openComposer}){
 return <div className="mail-empty crm-empty"><h3>Aucune conversation pour ce contact</h3><p>Préparez un premier message avec Devin ou manuellement. L’envoi restera bloqué tant que le brouillon exact n’est pas validé.</p><button onClick={()=>openComposer({})}>créer un premier brouillon</button><p className="small dim">{dossier.is_contact?'Contact commercial initialisé.':'Ce créateur peut être ajouté aux contacts sans adresse e-mail.'}</p></div>
}

function Conversation({conv,project,openComposer,startMission}){
 const lastInbound=(conv.messages||[]).slice().reverse().find(m=>m.direction==='inbound')
 return <section className="conversation crm-conversation"><div className="conv-head"><div>{conv.avatar_url&&<img src={conv.avatar_url}/>}<div><h3>{conv.subject}</h3><p>{conv.channel_name||conv.recipient_email} · {conv.recipient_email}</p></div></div>
  <div className="conv-actions">{lastInbound&&<button className="secondary" onClick={()=>startMission('influencer_reply_analysis','Analyser la dernière réponse et recommander la suite',{conversation_id:conv.id})}>Analyser la réponse</button>}<button className="secondary" onClick={()=>startMission('influencer_reply_draft','Préparer une réponse adaptée',{conversation_id:conv.id})}>Réponse Devin</button><button onClick={()=>openComposer({conversation_id:conv.id,subject:lastInbound?.subject?.startsWith('Re:')?lastInbound.subject:'Re: '+(lastInbound?.subject||conv.subject)})}>répondre</button></div></div>
  {(conv.next_action_at||conv.followup_stopped_reason)&&<div className="deadline-strip"><strong>suivi</strong> {conv.next_action_at?`échéance ${dt(conv.next_action_at)} · ${conv.next_action_type||''}`:'aucune échéance'} {conv.followup_stopped_reason&&<span> · arrêt : {conv.followup_stopped_reason}</span>}{conv.sync_suspended?<span className="warning-text"> · synchronisation incertaine — suivi suspendu</span>:null}</div>}
  <div className="messages">{(conv.messages||[]).map(m=><article key={m.id} className={`message ${m.direction} ${m.kind}`}><header><strong>{m.direction==='inbound'?m.from_email:(m.to_email||m.from_email)}</strong><span>{m.kind} · {m.generation_method||'manuel'} · {dt(m.sent_at||m.received_at||m.created_at)}</span></header><pre>{m.body_text}</pre>{m.error&&<p className="error-text">{m.error}</p>}{m.kind==='draft'&&<footer><button className="tiny" onClick={()=>openComposer({draft_id:m.id,conversation_id:conv.id,subject:m.subject,body:m.body_text,to_email:m.to_email})}>modifier / valider</button></footer>}</article>)}</div>
 </section>
}

function CommercialDossier({dossier,project,reload}){
 const saveNotes=async v=>{await apiPatch(`/api/influencers/crm/contacts/${dossier.id}?project_id=${project}`,{notes:v});reload()}
 return <section className="commercial-dossier"><div className="dossier-grid">
  <div><h4>Notes commerciales</h4><textarea className="notes-editor" defaultValue={dossier.notes||''} placeholder="Décisions, angle validé, retours, conditions acceptées…" onBlur={e=>saveNotes(e.target.value)}/></div>
  <div><h4>Chronologie</h4><div className="event-list timeline">{(dossier.events||[]).slice(0,12).map(e=><div key={e.id}><span>{dt(e.occurred_at)}</span><strong>{e.event_type}</strong><p>{e.summary}</p></div>)}{!dossier.events?.length&&<p className="small dim">aucun événement commercial</p>}</div></div>
  <div><h4>Actions ouvertes</h4>{(dossier.actions||[]).filter(a=>a.status==='open').map(a=><div className="action-row" key={a.id}><strong>{a.title}</strong><span>{a.reason}</span><small>échéance {dt(a.due_at)}</small></div>)}{!(dossier.actions||[]).some(a=>a.status==='open')&&<p className="small dim">aucune action ouverte</p>}</div>
  <div><h4>Offres mentionnées</h4>{(dossier.commercial_offers||[]).map(o=><div className="action-row offer-row" key={o.id}><strong>{o.amount?`${o.amount} ${o.currency||''}`:o.offer_type}</strong><span>{o.status} · proposé par {o.proposed_by}</span>{o.source_excerpt&&<small>source : {short(o.source_excerpt,150)}</small>}</div>)}{!dossier.commercial_offers?.length&&<p className="small dim">aucune proposition tarifaire extraite — rien n'est validé automatiquement</p>}</div>
  <div><h4>Décision commerciale</h4><label className="small dim">statut<select className="status-select" value={dossier.crm_status||'contact_pending'} onChange={async e=>{await apiPatch(`/api/influencers/crm/contacts/${dossier.id}?project_id=${project}`,{crm_status:e.target.value});reload()}}>{Object.entries(statusLabel).filter(([k])=>k!=='discovered').map(([k,l])=><option key={k} value={k}>{l}</option>)}</select></label><label className="check"><input type="checkbox" checked={!!dossier.followup_enabled} onChange={async e=>{await apiPatch(`/api/influencers/crm/contacts/${dossier.id}?project_id=${project}`,{followup_enabled:e.target.checked});reload()}}/> suivi/relances autorisés</label><label className="check"><input type="checkbox" checked={!!dossier.archived} onChange={async e=>{await apiPatch(`/api/influencers/crm/contacts/${dossier.id}?project_id=${project}`,{archived:e.target.checked});reload()}}/> archivé</label><p className="small dim">La décision finale reste humaine ; Devin ne conclut ni n'archive seul.</p></div>
 </div></section>
}

function Composer({composer,setComposer,accounts,templates,project,close,save}){
 const [note,setNote]=useState('')
 const generate=async(template_id=null)=>{
  if(!composer.influencer_id)return setNote('sélectionnez un influenceur pour une génération contextuelle')
  try{const r=await post(`/api/influencers/mail/generate?project_id=${project}`,{influencer_id:composer.influencer_id,account_id:composer.account_id?+composer.account_id:null,template_id});setComposer({...composer,subject:r.subject,body:r.body});setNote('proposition locale/template — ce n’est pas un résultat Devin')}catch(e){setNote(e.message)}
 }
 return <div className="inline-composer"><header><h3>{composer.draft_id?'Modifier le brouillon':'Nouveau brouillon'}</h3><button onClick={close}>×</button></header>
  <div className="composer-grid"><label>Compte<select value={composer.account_id} onChange={e=>setComposer({...composer,account_id:e.target.value})}>{accounts.map(a=><option key={a.id} value={a.id}>{a.label} — {a.email_address}</option>)}</select></label>
  <label>Destinataire<input value={composer.to_email} onChange={e=>setComposer({...composer,to_email:e.target.value})}/></label><label>Objet<input value={composer.subject} onChange= {e=>setComposer({...composer,subject:e.target.value})}/></label></div>
  <div className="compose-tools"><select defaultValue="" onChange={e=>e.target.value&&generate(+e.target.value)}><option value="">template manuel…</option>{templates.map(t=><option key={t.id} value={t.id}>{t.name} ({t.language})</option>)}</select><button className="secondary" onClick={()=>generate(null)}>proposition locale honnête</button><span className="small dim">{note}</span></div>
  <textarea className="compose-body" value={composer.body} onChange={e=>setComposer({...composer,body:e.target.value})} rows="10"/>
  <footer><button className="secondary" onClick={()=>save(false)}>enregistrer le brouillon</button><button disabled={!composer.account_id||!composer.to_email||!composer.subject||!composer.body} onClick={()=>save(true)}>valider ce contenu exact et envoyer</button></footer>
  <p className="small dim">Toute modification du destinataire, de l’objet ou du corps invalide la validation. Le backend bloque les doubles envois et les exclusions.</p>
 </div>
}

function DevinPanel({dossier,tab,setTab,mission,setMission,startMission,instructions,setInstructions,applyAiDraft,saveAiTemplate,project,caps,model,setModel,thought,setThought}){
 const results=dossier?.ai_results||[]
 const current=t=>results.find(r=>r.result_type===t&&r.is_current)
 const analysis=current('influencer_analysis'),reply=current('influencer_reply_analysis')
 const drafts=results.filter(r=>(r.structured?.drafts||[]).length)
 const [chatInput,setChatInput]=useState('')
 const active=mission&&!finalStatuses.includes(mission.status)
 return <aside className="devin-panel"><header><div><h3>Assistant Devin</h3><p>{dossier?dossier.channel_name:'aucun contact'} · mode plan isolé</p></div>{mission&&active&&<button className="tiny danger" onClick={()=>post(`/api/influencers/devin/missions/${mission.mission_id}/cancel?project_id=${project}`,{}).then(()=>setMission({...mission,status:'cancelled'}))}>annuler</button>}</header>
  {mission&&<div className={`mission-strip ${mission.status}`}><strong>{mission.label||mission.mission_type}</strong><span>{mission.status}</span>{mission.error&&<small>{mission.error}</small>}{active&&<div className="progress compact-progress"><i style={{width:'55%'}}/></div>}{mission.result_valid===0&&mission.status==='completed'&&<small className="warning-text">résultat reçu mais rejeté par validation backend</small>}{mission.status==='completed'&&mission.result_valid!==0&&mission.result&&<MissionResultSummary result={mission.result}/>}</div>}
  <nav>{[['analysis','Analyse'],['drafts','Messages'],['reply','Réponse'],['actions','Actions'],['chat','Discussion'],['history','Historique']].map(([k,l])=><button key={k} className={tab===k?'active':''} onClick={()=>setTab(k)}>{l}</button>)}</nav>
  <div className="devin-scroll">
   <div className="devin-config"><label>modèle<select value={model} onChange={e=>setModel(e.target.value)}><option value="">par défaut</option>{(caps?.models||[]).map(m=><option key={m} value={m}>{m}</option>)}</select></label><label>réflexion<select value={thought} onChange={e=>setThought(e.target.value)}><option value="">par défaut</option>{(caps?.thought_levels||[]).map(t=><option key={t} value={t}>{t}</option>)}</select></label></div>
   <label className="instructions-box">Instructions personnalisées<textarea value={instructions} onChange={e=>setInstructions(e.target.value)} placeholder="ex. plus court, vouvoiement, ne pas proposer de rémunération, rédiger en anglais…"/></label>
   {tab==='analysis'&&<AnalysisView analysis={analysis} startMission={startMission}/>}
   {tab==='drafts'&&<DraftsView drafts={drafts} applyAiDraft={applyAiDraft} saveAiTemplate={saveAiTemplate} startMission={startMission}/>}
   {tab==='reply'&&<ReplyView reply={reply} startMission={startMission}/>}
   {tab==='actions'&&<ActionsView dossier={dossier} startMission={startMission}/>}
   {tab==='chat'&&<ChatView dossier={dossier} input={chatInput} setInput={setChatInput} send={()=>{startMission('influencer_chat',chatInput);setChatInput('')}}/>}
   {tab==='history'&&<HistoryView results={results}/>}
  </div>
 </aside>
}


function MissionResultSummary({result}){
 if(result.answer)return <div className="mission-result"><strong>réponse Devin</strong><p>{result.answer}</p></div>
 if(result.summary||result.insights||result.recommendations)return <div className="mission-result"><strong>bilan Devin</strong>{result.summary&&<p>{result.summary}</p>}{!!result.insights?.length&&<ul>{result.insights.slice(0,4).map((x,i)=><li key={i}>{x}</li>)}</ul>}{!!result.recommendations?.length&&<p><b>priorités :</b> {result.recommendations.slice(0,3).join(' · ')}</p>}{!!result.limitations?.length&&<small>limites : {result.limitations.slice(0,2).join(' · ')}</small>}</div>
 if(result.analysis)return <div className="mission-result"><strong>analyse terminée</strong><p>{result.analysis.summary}</p><small>priorité {result.analysis.priority} · angle : {result.analysis.recommended_angle}</small></div>
 if(result.reply_analysis)return <div className="mission-result"><strong>réponse analysée</strong><p>{result.reply_analysis.summary}</p><small>intention {result.reply_analysis.intent} · confiance {result.reply_analysis.confidence}</small></div>
 if(result.drafts?.length)return <div className="mission-result"><strong>{result.drafts.length} proposition(s) de message</strong><p>{result.drafts.map(d=>d.label).filter(Boolean).join(' · ')}</p><small>comparables dans l’onglet Messages après persistance</small></div>
 return null
}

function AnalysisView({analysis,startMission}){
 const a=analysis?.structured?.analysis
 return <div><div className="panel-actions"><button onClick={()=>startMission('influencer_analysis','Analyse commerciale complète',{force:true})}>{analysis?'régénérer':'Analyser avec Devin'}</button></div>
 {!a?<div className="empty-state compact">Aucune analyse conservée. Elle ne sera pas régénérée automatiquement à chaque ouverture.</div>:<div className="ai-card"><h4>{a.summary}</h4><span className={`priority ${a.priority}`}>priorité {a.priority}</span><h5>Points favorables</h5><ul>{a.strengths?.map((x,i)=><li key={i}>{x}</li>)}</ul><h5>Vigilance</h5><ul>{a.concerns?.map((x,i)=><li key={i}>{x}</li>)}</ul><h5>Angle recommandé</h5><p>{a.recommended_angle}</p><h5>Fonctionnalités</h5><p>{a.recommended_features?.join(' · ')||'—'}</p><h5>Incertitudes</h5><ul>{a.uncertainties?.map((x,i)=><li key={i}>{x}</li>)}</ul></div>}</div>
}
function DraftsView({drafts,applyAiDraft,saveAiTemplate,startMission}){
 return <div><div className="panel-actions"><button onClick={()=>startMission('influencer_outreach_draft','Générer plusieurs variantes de message',{force:true})}>Rédiger avec Devin</button><button className="secondary" onClick={()=>startMission('influencer_followup','Préparer une relance adaptée à l’historique',{force:true})}>préparer relance</button></div>
 {drafts.map(r=><div className="ai-result" key={r.id}><h4>{r.result_type} · {dt(r.created_at)}</h4>{r.structured.drafts.map((d,i)=><article className="draft-variant" key={i}><header><strong>{d.label}</strong><span>{d.language} · {d.approach}</span></header><h5>{d.subject}</h5><pre>{d.body}</pre><p>{d.rationale}</p><button onClick={()=>applyAiDraft(r,d,i)}>enregistrer comme brouillon</button><button className="secondary" onClick={()=>saveAiTemplate(r,d)}>enregistrer comme template validé</button></article>)}</div>)}
 {!drafts.length&&<div className="empty-state compact">Aucune proposition structurée disponible.</div>}</div>
}
function ReplyView({reply,startMission}){
 const a=reply?.structured?.reply_analysis
 return <div><div className="panel-actions"><button onClick={()=>startMission('influencer_reply_analysis','Analyser la dernière réponse reçue',{force:true})}>Analyser la réponse</button><button className="secondary" onClick={()=>startMission('influencer_reply_draft','Proposer une réponse',{force:true})}>proposer une réponse</button><button className="secondary" onClick={()=>startMission('influencer_negotiation_assist','Assister la négociation en cours',{force:true})}>assister négociation</button></div>
 {!a?<div className="empty-state compact">Aucune analyse de réponse.</div>:<div className="ai-card"><h4>{a.summary}</h4><p><b>intention :</b> {a.intent} · confiance {a.confidence}</p><h5>Questions</h5><ul>{a.questions?.map((x,i)=><li key={i}>{x}</li>)}</ul><h5>Conditions / sources</h5><ul>{(a.source_excerpts||[]).map((x,i)=><li key={i}>{x}</li>)}</ul><h5>Prochaine action</h5><p>{a.next_action}</p></div>}</div>
}
function ActionsView({dossier,startMission}){
 return <div><div className="panel-actions"><button className="secondary" onClick={()=>startMission('influencer_performance_review','Bilan commercial de la marque',{force:true})}>bilan de performance</button></div>{(dossier?.actions||[]).map(a=><div className="action-row" key={a.id}><strong>{a.title}</strong><span>{a.reason}</span><small>{a.status} · {dt(a.due_at)}</small></div>)}{!dossier?.actions?.length&&<div className="empty-state compact">Aucune action recommandée persistée.</div>}</div>
}
function ChatView({dossier,input,setInput,send}){
 return <div className="chat-view"><div className="chat-log">{(dossier?.chat||[]).map(m=><div key={m.id} className={`chat-msg ${m.role}`}>{m.content}</div>)}{!dossier?.chat?.length&&<p className="small dim">Posez une question sur ce contact. Le contexte de la marque et du dossier est transmis automatiquement.</p>}</div><textarea value={input} onChange={e=>setInput(e.target.value)} placeholder="Que penses-tu de cet influenceur pour cette marque ?"/><button disabled={!input.trim()} onClick={send}>envoyer à Devin</button></div>
}
function HistoryView({results}){
 return <div>{results.map(r=><details key={r.id} className="history-item"><summary>{r.result_type} · {dt(r.created_at)} · {r.is_current?'courant':'ancien'}</summary><pre>{JSON.stringify(r.structured,null,2)}</pre></details>)}{!results.length&&<div className="empty-state compact">Aucun résultat structuré conservé.</div>}</div>
}

function FollowupSettings({project,settings,reload}){
 const [f,setF]=useState(settings||{}),[msg,setMsg]=useState('')
 useEffect(()=>setF(settings||{}),[settings])
 const save=async()=>{try{await put(`/api/influencers/crm/followup-settings?project_id=${project}`,f);setMsg('paramètres enregistrés');reload()}catch(e){setMsg(e.message)}}
 if(!settings)return null
 return <section className="card followup-card"><h3>Suivi, relances et automatisations IA</h3><div className="followup-grid"><label className="check"><input type="checkbox" checked={!!f.followups_enabled} onChange={e=>setF({...f,followups_enabled:e.target.checked})}/> relances autorisées</label><label>délai 1<input type="number" value={f.first_delay_days||4} onChange={e=>setF({...f,first_delay_days:+e.target.value})}/></label><label>délai 2<input type="number" value={f.second_delay_days||7} onChange={e=>setF({...f,second_delay_days:+e.target.value})}/></label><label>max<input type="number" value={f.max_followups||2} onChange={e=>setF({...f,max_followups:+e.target.value})}/></label><label className="check"><input type="checkbox" checked={!!f.ai_enabled} onChange={e=>setF({...f,ai_enabled:e.target.checked})}/> assistance IA activée</label><label className="check"><input type="checkbox" checked={!!f.auto_analyze_contacts} onChange={e=>setF({...f,auto_analyze_contacts:e.target.checked})}/> analyse auto contacts (désactivée par défaut)</label><label className="check"><input type="checkbox" checked={!!f.auto_analyze_replies} onChange={e=>setF({...f,auto_analyze_replies:e.target.checked})}/> analyse auto réponses</label><label className="check"><input type="checkbox" checked={!!f.auto_prepare_followups} onChange={e=>setF({...f,auto_prepare_followups:e.target.checked})}/> préparation auto relances</label><button onClick={save}>enregistrer</button></div><p className="small dim">Les automatisations ne déclenchent jamais d’envoi. {msg}</p></section>
}

function Accounts({project,accounts,reload,sync}){
 const [f,setF]=useState({label:'',email_address:'',username:'',password:'',smtp_host:'',smtp_port:587,smtp_security:'starttls',imap_host:'',imap_port:993,imap_security:'ssl',from_name:'',signature:''}),[msg,setMsg]=useState('')
 const create=async e=>{e.preventDefault();try{await post(`/api/influencers/mail/accounts?project_id=${project}`,{...f,username:f.username||f.email_address});setMsg('compte enregistré — mot de passe chiffré localement');reload()}catch(x){setMsg(x.message)}}
 const syncNow=async id=>{try{await post(`/api/influencers/mail/accounts/${id}/sync-now?project_id=${project}`,{});setMsg('synchronisation locale lancée')}catch(e){setMsg(e.message)}}
 const patchSync=async(id,body)=>{await apiPatch(`/api/influencers/mail/accounts/${id}/sync-settings?project_id=${project}`,body);reload()}
 return <section className="card account-card"><h3>Comptes e-mail et synchronisation</h3>{accounts.map(a=><div key={a.id} className="account-row"><strong>{a.label}</strong><span>{a.email_address}</span><label className="check"><input type="checkbox" checked={!!a.sync_enabled} onChange={e=>patchSync(a.id,{sync_enabled:e.target.checked})}/> sync</label><input type="number" min="5" max="1440" defaultValue={a.sync_frequency_minutes||15} onBlur={e=>patchSync(a.id,{sync_frequency_minutes:+e.target.value})}/><button className="tiny" onClick={()=>syncNow(a.id)}>sync maintenant</button><small>{a.last_sync_status||'jamais'} · prochaine {dt(a.next_sync_at)}</small></div>)}
 <form onSubmit={create} className="account-form"><input required placeholder="label" value={f.label} onChange={e=>setF({...f,label:e.target.value})}/><input required type="email" placeholder="adresse" value={f.email_address} onChange={e=>setF({...f,email_address:e.target.value})}/><input placeholder="nom affiché" value={f.from_name} onChange={e=>setF({...f,from_name:e.target.value})}/><input required type="password" placeholder="mot de passe applicatif" value={f.password} onChange={e=>setF({...f,password:e.target.value})}/><input required placeholder="SMTP host" value={f.smtp_host} onChange={e=>setF({...f,smtp_host:e.target.value})}/><input type="number" value={f.smtp_port} onChange={e=>setF({...f,smtp_port:+e.target.value})}/><select value={f.smtp_security} onChange={e=>setF({...f,smtp_security:e.target.value})}><option>starttls</option><option>ssl</option><option>none</option></select><input required placeholder="IMAP host" value={f.imap_host} onChange={e=>setF({...f,imap_host:e.target.value})}/><input type="number" value={f.imap_port} onChange={e=>setF({...f,imap_port:+e.target.value})}/><select value={f.imap_security} onChange={e=>setF({...f,imap_security:e.target.value})}><option>ssl</option><option>starttls</option><option>none</option></select><input className="span2" placeholder="signature" value={f.signature} onChange={e=>setF({...f,signature:e.target.value})}/><button>Enregistrer</button></form><p className="small dim">{msg} {sync?.scheduler?.honest_note}</p></section>
}

function TemplateEditor({project,templates,reload}){
 const [f,setF]=useState({name:'premier-contact',language:'fr',category:'brand',approach:'first_contact',subject:'Collaboration {{brand_name}} x {{channel_name}}',body:'Bonjour {{creator_name}},\n\nJ’ai découvert votre chaîne {{channel_name}} et notamment « {{recent_video_title}} ». Chez {{brand_name}} ({{brand_website}}), nous pensons que votre audience pourrait apprécier une collaboration honnête.\n\nSeriez-vous disponible pour en discuter ?\n\n{{signature}}'}),[msg,setMsg]=useState(''),[aiMission,setAiMission]=useState(null),[aiInstruction,setAiInstruction]=useState('créer trois variantes courtes et naturelles, sans promesse commerciale non autorisée')
 const save=async e=>{e.preventDefault();await post(`/api/influencers/mail/templates?project_id=${project}`,f);setMsg('template enregistré après relecture humaine');reload()}
 const startAi=async()=>{try{const r=await post(`/api/influencers/devin/missions?project_id=${project}`,{mission_type:'influencer_template_assist',objective:aiInstruction,instructions:aiInstruction,force:true});setAiMission(r);setMsg('mission Devin templates lancée')}catch(e){setMsg(e.message)}}
 useEffect(()=>{
  if(!aiMission?.mission_id||finalStatuses.includes(aiMission.status))return
  const t=setInterval(async()=>{try{setAiMission(await get(`/api/influencers/devin/missions/${aiMission.mission_id}?project_id=${project}`))}catch(e){setMsg(e.message)}},2200)
  return()=>clearInterval(t)
 },[aiMission?.mission_id,aiMission?.status,project])
 const adopt=(d,lang)=>setF({...f,language:d.language||lang||f.language,subject:d.subject,body:d.body})
 return <section className="card template-card"><h3>Templates</h3><div className="template-list">{templates.map(t=><button key={t.id} onClick={()=>setF({name:t.name,language:t.language,category:t.category||'brand',approach:t.approach||'',subject:t.subject,body:t.body})}>{t.name} <small>{t.language}</small></button>)}</div>
  <div className="template-ai"><strong>Assistant templates Devin</strong><textarea value={aiInstruction} onChange={e=>setAiInstruction(e.target.value)}/><button className="secondary" onClick={startAi}>créer / améliorer avec Devin</button>{aiMission&&<div className="mission-strip"><strong>{aiMission.status}</strong>{aiMission.error&&<small>{aiMission.error}</small>}{(aiMission.result?.drafts||[]).map((d,i)=><article className="draft-variant" key={i}><header><strong>{d.label}</strong><span>{d.language}</span></header><h5>{d.subject}</h5><pre>{d.body}</pre><button onClick={()=>adopt(d)}>reprendre dans l’éditeur</button></article>)}</div>}</div>
  <form onSubmit={save} className="template-form"><input value={f.name} onChange={e=>setF({...f,name:e.target.value})}/><input value={f.language} onChange={e=>setF({...f,language:e.target.value})}/><select value={f.category||'brand'} onChange={e=>setF({...f,category:e.target.value})}><option value="generic">générique</option><option value="brand">marque</option><option value="language">langue</option><option value="approach">approche</option><option value="personalized">personnalisé</option></select><input placeholder="angle commercial" value={f.approach||''} onChange={e=>setF({...f,approach:e.target.value})}/><input value={f.subject} onChange={e=>setF({...f,subject:e.target.value})}/><textarea rows="7" value={f.body} onChange={e=>setF({...f,body:e.target.value})}/><button>Enregistrer</button></form><p className="small dim">Les variantes Devin ne deviennent un template qu’après reprise et enregistrement manuel. Variables : {'{{channel_name}} {{brand_name}} {{signature}}'}</p>{msg&&<p>{msg}</p>}</section>
}
