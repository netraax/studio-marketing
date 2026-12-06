import { useEffect, useState } from 'react'
import { get, post, put } from '../api'

const CLI = '__cli_default__'
const empty = { model: '', thought_level: '' }
const defaultText = (value) => value || 'défaut CLI'

export function DevinConfigSummary({ run }) {
  const req = run?.requested_config, actual = run?.confirmed_config
  if (!req && !actual) return <p className="small dim">Configuration IA non enregistrée pour cette ancienne mission.</p>
  return <div className="small dim">
    {req && <div>Demandé : {defaultText(req.model)} · {defaultText(req.thought_level)}</div>}
    <div>Confirmé par ACP avant le prompt : {actual?.model || 'non confirmé'} · {actual?.thought_level || 'non confirmé'}</div>
  </div>
}

function Picker({ state, value, onChange, global = false, onDiscover, busy }) {
  const prefs = state?.preferences || {}
  const model = value.model || ''
  const effective = global ? model : model === CLI ? '' : model || prefs.model || ''
  const options = state?.catalogs?.[effective]?.options
  const models = state?.models || []
  const thoughts = options?.thought_level?.choices || []
  const chosenThought = value.thought_level || ''
  const hasModel = !model || model === CLI || models.some(x => x.value === model)
  const hasThought = !chosenThought || chosenThought === CLI || thoughts.some(x => x.value === chosenThought)
  return <>
    <div className="form-grid">
      <label>Modèle Devin
        <select value={model} disabled={busy || !state} onChange={e => {
          const selected = e.target.value
          onChange({model: selected, thought_level: ''})
          const target = global ? selected : selected === CLI ? '' : selected || prefs.model || ''
          if (state?.cli_found) onDiscover(target)
        }}>
          <option value="">{global ? 'Défaut du CLI Devin' : 'Hériter du Studio (' + defaultText(prefs.model) + ')'}</option>
          {!global && <option value={CLI}>Défaut du CLI pour cette mission</option>}
          {!hasModel && <option value={model}>Indisponible — {model}</option>}
          {models.map(m => <option key={m.value} value={m.value}>{m.name === m.value ? m.name : m.name + ' (' + m.value + ')'}</option>)}
        </select>
      </label>
      <label>Réflexion ACP
        <select value={chosenThought} disabled={busy || !options} onChange={e => onChange({...value,thought_level:e.target.value})}>
          <option value="">{global ? 'Défaut du modèle' : (model === CLI || (model && model !== prefs.model) ? 'Défaut du modèle' : 'Hériter du Studio (' + defaultText(prefs.thought_level) + ')')}</option>
          {!global && <option value={CLI}>Défaut du CLI pour cette mission</option>}
          {!hasThought && <option value={chosenThought}>Indisponible — {chosenThought}</option>}
          {thoughts.map(t => <option key={t.value} value={t.value}>{t.name === t.value ? t.name : t.name + ' (' + t.value + ')'}</option>)}
        </select>
      </label>
    </div>
    <p className="small dim">{options ? 'Catalogue observé pour ce modèle : ' + thoughts.length + ' niveau(x) ACP. Les variantes intégrées figurent dans la liste des modèles.' : 'Catalogue non observé pour ce choix. Actualisez les options.'}</p>
    <button type="button" className="link" disabled={busy || !state?.cli_found} onClick={() => onDiscover(effective)}>{busy ? 'Découverte ACP…' : 'Actualiser les options Devin'}</button>
    {state && !state.cli_found && <p className="warn-text small">CLI Devin non détecté. Les préférences précédentes restent enregistrées.</p>}
  </>
}

function useCatalog() {
  const [state,setState] = useState(null)
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  useEffect(() => {
    let stopped=false
    get('/api/devin/settings').then(d => {if(!stopped)setState(d)}).catch(e=>{if(!stopped)setError(e.message)})
    return ()=>{stopped=true}
  },[])
  async function discover(model) {
    if (busy) return
    setBusy(true);setError('')
    try { setState(await post('/api/devin/settings/discover',{model:model||null})) }
    catch(e){setError(e.message)}
    finally{setBusy(false)}
  }
  return {state,setState,busy,setBusy,error,setError,discover}
}

export function DevinGlobalSettings() {
  const c=useCatalog()
  const [value,setValue]=useState(null)
  const [notice,setNotice]=useState('')
  useEffect(()=>{
    if(c.state && value===null) setValue({model:c.state.preferences.model||'',thought_level:c.state.preferences.thought_level||''})
  },[c.state,value])
  async function save(){
    if(c.busy || !value) return
    c.setBusy(true);c.setError('');setNotice('')
    try {
      c.setState(await put('/api/devin/settings',{model:value.model||null,thought_level:value.thought_level||null}))
      setNotice('Préférences globales enregistrées pour les prochaines missions.')
      window.dispatchEvent(new CustomEvent('devin-settings-changed'))
    } catch(e){c.setError(e.message)}
    finally{c.setBusy(false)}
  }
  const opts=c.state?.catalogs?.[value?.model||'']?.options
  const valid=!!value && (!value.model || c.state?.models?.some(m=>m.value===value.model)) &&
      (!value.thought_level || opts?.thought_level?.choices?.some(t=>t.value===value.thought_level))
  return <section className="set-card" style={{marginBottom:16}}>
    <h3>Configuration IA globale — Devin</h3>
    <p className="note">Tous les projets et toutes les nouvelles missions Devin : SEO, articles, mises en œuvre, Ads, influenceurs et messagerie. Les missions actives et les permissions restent inchangées.</p>
    <Picker global state={c.state} value={value||empty} onChange={v=>{setValue(v);setNotice('')}} onDiscover={c.discover} busy={c.busy}/>
    <p className="small dim">La découverte ouvre une session ACP sans prompt de mission. La sélection est revérifiée avant chaque exécution.</p>
    <div className="actions"><button type="button" className="ok" disabled={c.busy||!valid||!c.state} onClick={save}>Enregistrer les préférences IA</button></div>
    {c.state && <p className="small dim">Enregistré : {defaultText(c.state.preferences.model)} · {defaultText(c.state.preferences.thought_level)}</p>}
    {notice&&<p role="status" className="flash">{notice}</p>}
    {c.error&&<p role="alert" className="warn-text">{c.error}</p>}
  </section>
}

export function DevinOverride({model,thought,onChange}) {
  const c=useCatalog()
  useEffect(()=>{
    const refresh=()=>get('/api/devin/settings').then(c.setState).catch(e=>c.setError(e.message))
    window.addEventListener('devin-settings-changed',refresh)
    return ()=>window.removeEventListener('devin-settings-changed',refresh)
  },[c.setState,c.setError])
  return <div className="devin-config">
    <Picker state={c.state} value={{model,thought_level:thought}} onChange={v=>onChange(v.model,v.thought_level)} onDiscover={c.discover} busy={c.busy}/>
    {c.error&&<p className="warn-text small" role="alert">{c.error}</p>}
    <p className="small dim">Dérogation pour ce lancement uniquement ; le réglage global reste inchangé.</p>
  </div>
}
