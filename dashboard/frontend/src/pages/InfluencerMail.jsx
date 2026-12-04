import { useEffect, useState } from 'react'
import { get, post, put } from '../api'
import { navTo } from '../App'
import './influencers.css'

const apiPatch=async(path,body)=>{const r=await fetch((import.meta.env.DEV?'http://127.0.0.1:8765':'')+path,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(!r.ok)throw new Error((await r.json()).detail||r.statusText);return r.json()}
const short=s=>(s||'').length>110?s.slice(0,110)+'…':s

export default function InfluencerMail({project,focus}){
 const [box,setBox]=useState('inbox'),[items,setItems]=useState([]),[accounts,setAccounts]=useState([]),[templates,setTemplates]=useState([])
 const [conv,setConv]=useState(null),[err,setErr]=useState(null),[compose,setCompose]=useState(null),[showAccount,setShowAccount]=useState(false),[showTpl,setShowTpl]=useState(false)
 const load=()=>{if(!project)return;get(`/api/influencers/mail/conversations?project_id=${project}&box=${box}`).then(d=>setItems(d.items)).catch(e=>setErr(e.message));get(`/api/influencers/mail/accounts?project_id=${project}`).then(d=>setAccounts(d.items)).catch(()=>{});get(`/api/influencers/mail/templates?project_id=${project}`).then(d=>setTemplates(d.items)).catch(()=>{})}
 useEffect(load,[project,box])
 useEffect(()=>{if(focus?.influencer_id)openCompose({influencer_id:focus.influencer_id})},[focus])
 const openCompose=async seed=>{
   const a=accounts[0];let inf=null,to=seed.to_email||''
   if(seed.influencer_id){try{inf=await get(`/api/influencers/${seed.influencer_id}?project_id=${project}`);to=to||inf.emails?.[0]?.email||''}catch(e){setErr(e.message)}}
   setCompose({influencer:inf,influencer_id:seed.influencer_id||inf?.id||null,account_id:seed.account_id||a?.id||'',to_email:to,subject:seed.subject||'',body:seed.body||'',conversation_id:seed.conversation_id||null,draft_id:seed.draft_id||null})
 }
 const saveDraft=async(send=false)=>{
   if(!compose)return
   const body={influencer_id:compose.influencer_id,account_id:+compose.account_id,to_email:compose.to_email,subject:compose.subject,body:compose.body,conversation_id:compose.conversation_id}
   try{
     let mid=compose.draft_id
     if(mid)await put(`/api/influencers/mail/messages/${mid}/draft?project_id=${project}`,body)
     else mid=(await post(`/api/influencers/mail/drafts?project_id=${project}`,body)).id
     if(send)await post(`/api/influencers/mail/messages/${mid}/send?project_id=${project}`,{})
     setCompose(null);load()
   }catch(e){setErr(e.message)}
 }
 return <div className="mail-page">
  <div className="page-head"><div><h2>Messagerie Influenceurs</h2><p className="dim">Conversations ciblées, brouillons assistés et envoi uniquement après validation manuelle.</p></div><div><button className="secondary" onClick={()=>setShowAccount(!showAccount)}>Comptes SMTP/IMAP</button> <button className="secondary" onClick={()=>setShowTpl(!showTpl)}>Templates</button> <button onClick={()=>openCompose({})}>Nouveau message</button></div></div>
  {err&&<div className="error-box">{err}<button onClick={()=>setErr(null)}>×</button></div>}
  {showAccount&&<Accounts project={project} accounts={accounts} reload={load}/>}
  {showTpl&&<TemplateEditor project={project} reload={load} templates={templates}/>}
  <div className="mail-layout">
   <aside className="mail-list"><nav>{[['inbox','Boîte de réception'],['replies','Réponses'],['pending','En attente'],['drafts','Brouillons'],['archived','Archives']].map(([k,l])=><button key={k} className={box===k?'active':''} onClick={()=>{setBox(k);setConv(null)}}>{l}</button>)}</nav>
    <div className="mail-items">{box==='drafts'?items.map(m=><button key={m.id} className="mail-item" onClick={()=>openCompose({draft_id:m.id,conversation_id:m.conversation_id,influencer_id:m.influencer_id,to_email:m.to_email,subject:m.subject,body:m.body_text})}><strong>{m.subject||'sans objet'}</strong><span>à {m.to_email}</span><p>{short(m.body_text)}</p><small>brouillon · {m.channel_name||'influenceur inconnu'}</small></button>):
    items.map(c=><button key={c.id} className={`mail-item ${conv?.id===c.id?'active':''}`} onClick={()=>get(`/api/influencers/mail/conversations/${c.id}?project_id=${project}`).then(setConv)}><strong>{c.channel_name||c.recipient_email}</strong><span>{c.subject}</span><p>{short(c.preview)}</p><small>{c.status} · {c.message_count||0} messages {c.unread_count?`· ${c.unread_count} non lu(s)`:''}</small></button>)}
    {!items.length&&<div className="empty-state compact">Aucun élément dans cette section.</div>}</div>
   </aside>
   <main className="mail-content">{conv?<Conversation conv={conv} project={project} reply={m=>openCompose({conversation_id:conv.id,influencer_id:conv.influencer_id,to_email:conv.recipient_email,subject:m?.subject?.startsWith('Re:')?m.subject:'Re: '+(m?.subject||conv.subject),body:''})}/>:<div className="mail-empty"><h3>Sélectionnez une conversation</h3><p>La synchronisation IMAP n’importe que les messages des adresses déjà liées à vos influenceurs — pas votre boîte personnelle complète.</p>{accounts.map(a=><SyncButton key={a.id} a={a} project={project} reload={load}/>)}</div>}</main>
  </div>
  {compose&&<Composer compose={compose} setCompose={setCompose} accounts={accounts} templates={templates} project={project} close={()=>setCompose(null)} save={saveDraft}/>}
 </div>
}

function SyncButton({a,project,reload}){
 const [st,setSt]=useState('')
 return <div className="sync-row"><strong>{a.label}</strong><span>{a.email_address}</span><button onClick={async()=>{setSt('synchronisation…');try{const r=await post(`/api/influencers/mail/accounts/${a.id}/sync?project_id=${project}`,{});setSt(`${r.imported} importé(s), ${r.duplicates} doublon(s)`);reload()}catch(e){setSt(e.message)}}}>Synchroniser IMAP</button><small>{st}</small></div>
}

function Conversation({conv,reply}){
 return <div className="conversation"><div className="conv-head"><div>{conv.avatar_url&&<img src={conv.avatar_url}/>}<div><h3>{conv.subject}</h3><p>{conv.channel_name||conv.recipient_email} · {conv.recipient_email}</p></div></div><div>{conv.influencer_id&&<button className="secondary" onClick={()=>navTo('influencers',{influencer_id:conv.influencer_id})}>fiche influenceur</button>} <button onClick={()=>reply(conv.messages?.slice().reverse().find(m=>m.direction==='inbound')||conv.messages?.slice(-1)[0])}>répondre</button></div></div>
 <div className="messages">{(conv.messages||[]).map(m=><article key={m.id} className={`message ${m.direction} ${m.kind}`}><header><strong>{m.direction==='inbound'?m.from_email:m.to_email}</strong><span>{m.kind} · {(m.sent_at||m.received_at||m.created_at||'').slice(0,16).replace('T',' ')}</span></header><pre>{m.body_text}</pre>{m.error&&<p className="error-text">{m.error}</p>}</article>)}</div></div>
}

function Composer({compose,setCompose,accounts,templates,project,close,save}){
 const [genNote,setGenNote]=useState('')
 const generate=async(template_id=null)=>{
   if(!compose.influencer_id)return setGenNote('sélectionnez d’abord un influenceur')
   try{const r=await post(`/api/influencers/mail/generate?project_id=${project}`,{influencer_id:compose.influencer_id,account_id:compose.account_id?+compose.account_id:null,template_id});setCompose({...compose,subject:r.subject,body:r.body});setGenNote(r.note)}catch(e){setGenNote(e.message)}
 }
 return <div className="composer-modal"><div className="composer"><header><h3>{compose.influencer?`Message à ${compose.influencer.channel_name}`:'Nouveau message'}</h3><button onClick={close}>×</button></header>
 {compose.influencer&&<div className="compose-context"><img src={compose.influencer.avatar_url||''}/><div><strong>{compose.influencer.channel_name}</strong><span>{compose.influencer.subscribers_text||''} · {compose.influencer.relevance_score??'—'}/100</span><p>{short(compose.influencer.description)}</p></div></div>}
 <label>Compte expéditeur<select value={compose.account_id} onChange={e=>setCompose({...compose,account_id:e.target.value})}><option value="">choisir…</option>{accounts.map(a=><option key={a.id} value={a.id}>{a.label} — {a.email_address}</option>)}</select></label>
 <label>Destinataire<input value={compose.to_email} onChange={e=>setCompose({...compose,to_email:e.target.value})} placeholder="email public de l'influenceur"/></label>
 <label>Objet<input value={compose.subject} onChange={e=>setCompose({...compose,subject:e.target.value})}/></label>
 <div className="compose-tools"><select defaultValue="" onChange={e=>e.target.value&&generate(+e.target.value)}><option value="">utiliser un template…</option>{templates.map(t=><option key={t.id} value={t.id}>{t.name} ({t.language})</option>)}</select><button className="secondary" onClick={()=>generate(null)}>générer une proposition assistée</button></div>
 {genNote&&<p className="small dim">{genNote}</p>}
 <textarea className="compose-body" value={compose.body} onChange={e=>setCompose({...compose,body:e.target.value})} rows="14"/>
 <details><summary>Prévisualisation</summary><pre className="mail-preview">{compose.body}</pre></details>
 <footer><button className="secondary" onClick={()=>save(false)}>enregistrer le brouillon</button><button disabled={!compose.account_id||!compose.to_email||!compose.subject||!compose.body} onClick={()=>{if(confirm('Envoyer réellement cet e-mail maintenant ? Cette action est manuelle et définitive.'))save(true)}}>Valider et envoyer</button></footer>
 </div></div>
}

function Accounts({project,accounts,reload}){
 const [f,setF]=useState({label:'',email_address:'',username:'',password:'',smtp_host:'',smtp_port:587,smtp_security:'starttls',imap_host:'',imap_port:993,imap_security:'ssl',from_name:'',signature:''}),[msg,setMsg]=useState('')
 const create=async e=>{e.preventDefault();try{await post(`/api/influencers/mail/accounts?project_id=${project}`,{...f,username:f.username||f.email_address,signature:f.signature});setMsg('compte enregistré — mot de passe chiffré localement');reload()}catch(x){setMsg(x.message)}}
 return <section className="card account-card"><h3>Comptes e-mail</h3><div className="account-list">{accounts.map(a=><div key={a.id} className="account-row"><strong>{a.label}</strong><span>{a.email_address}</span><span>SMTP {a.smtp_host}:{a.smtp_port}</span><span>IMAP {a.imap_host}:{a.imap_port}</span><button className="tiny" onClick={async()=>{const r=await post(`/api/influencers/mail/accounts/${a.id}/test?project_id=${project}`,{});setMsg(r.ok?'connexion SMTP/IMAP réussie':`SMTP:${r.smtp.error||'ok'} · IMAP:${r.imap.error||'ok'}`)}}>tester</button></div>)}</div>
 <form onSubmit={create} className="account-form"><input required placeholder="label (ex. Vintalyze prospection)" value={f.label} onChange={e=>setF({...f,label:e.target.value})}/><input required type="email" placeholder="adresse e-mail" value={f.email_address} onChange={e=>setF({...f,email_address:e.target.value})}/><input placeholder="nom affiché" value={f.from_name} onChange={e=>setF({...f,from_name:e.target.value})}/><input required type="password" placeholder="mot de passe / mot de passe applicatif" value={f.password} onChange={e=>setF({...f,password:e.target.value})}/><input required placeholder="SMTP host" value={f.smtp_host} onChange={e=>setF({...f,smtp_host:e.target.value})}/><input type="number" value={f.smtp_port} onChange={e=>setF({...f,smtp_port:+e.target.value})}/><select value={f.smtp_security} onChange={e=>setF({...f,smtp_security:e.target.value})}><option>starttls</option><option>ssl</option><option>none</option></select><input required placeholder="IMAP host" value={f.imap_host} onChange={e=>setF({...f,imap_host:e.target.value})}/><input type="number" value={f.imap_port} onChange={e=>setF({...f,imap_port:+e.target.value})}/><select value={f.imap_security} onChange={e=>setF({...f,imap_security:e.target.value})}><option>ssl</option><option>starttls</option><option>none</option></select><input className="span2" placeholder="signature de marque" value={f.signature} onChange={e=>setF({...f,signature:e.target.value})}/><button>Enregistrer le compte</button></form>{msg&&<p className="small dim">{msg}</p>}</section>
}

function TemplateEditor({project,templates,reload}){
 const [f,setF]=useState({name:'premier-contact',language:'fr',subject:'Collaboration {{brand_name}} x {{channel_name}}',body:'Bonjour {{creator_name}},\n\nJ’ai découvert votre chaîne {{channel_name}} et notamment « {{recent_video_title}} ». Chez {{brand_name}} ({{brand_website}}), nous pensons que votre audience pourrait apprécier une collaboration honnête.\n\nSeriez-vous disponible pour en discuter ?\n\n{{signature}}'}),[msg,setMsg]=useState('')
 const save=async e=>{e.preventDefault();await post(`/api/influencers/mail/templates?project_id=${project}`,f);setMsg('template enregistré');reload()}
 return <section className="card template-card"><h3>Templates</h3><div className="template-list">{templates.map(t=><button key={t.id} onClick={()=>setF({name:t.name,language:t.language,subject:t.subject,body:t.body})}>{t.name} <small>{t.language}</small></button>)}</div><form onSubmit={save} className="template-form"><input value={f.name} onChange={e=>setF({...f,name:e.target.value})}/><input value={f.language} onChange={e=>setF({...f,language:e.target.value})}/><input value={f.subject} onChange={e=>setF({...f,subject:e.target.value})}/><textarea rows="7" value={f.body} onChange={e=>setF({...f,body:e.target.value})}/><button>Enregistrer</button></form><p className="small dim">Variables : {'{{channel_name}} {{creator_name}} {{brand_name}} {{brand_website}} {{subscriber_count}} {{recent_video_title}} {{signature}}'}</p>{msg&&<p>{msg}</p>}</section>
}
