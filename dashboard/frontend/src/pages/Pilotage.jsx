import { useState, useEffect, useRef } from 'react'
import { get, post } from '../api'

function MissionLive({ project, runId, onClose }) {
  const [data, setData] = useState(null)
  const cursor = useRef(0)
  const feedRef = useRef(null)

  useEffect(() => {
    let stop = false
    async function poll() {
      while (!stop) {
        try {
          const d = await get(`/api/devin/missions/${runId}?project_id=${encodeURIComponent(project)}&events_since=${cursor.current}`)
          cursor.current = d.event_count
          setData(prev => {
            if (!prev) return d
            return { ...d, events: [...prev.events, ...d.events] }
          })
          if (!['running', 'starting', 'awaiting_permission'].includes(d.status)) return
        } catch { return }
        await new Promise(r => setTimeout(r, 1500))
      }
    }
    poll()
    return () => { stop = true }
  }, [runId])

  useEffect(() => {
    if (feedRef.current) feedRef.current.scrollTop = feedRef.current.scrollHeight
  }, [data?.events?.length])

  if (!data) return <p>connexion au flux réel…</p>

  // version epuree : fusion des fragments + filtrage du bruit technique
  const items = []
  let toolCount = 0
  for (const e of (data.events || [])) {
    if (e.kind === 'tool_update') { toolCount++; continue }
    if (e.kind === 'config') continue
    const last = items[items.length - 1]
    if ((e.kind === 'message' || e.kind === 'thought') && last && last.kind === e.kind) {
      last.text = (last.text || '') + (e.text || '')
      continue
    }
    if (e.kind === 'execute' || e.kind === 'edit') {
      items.push({ ...e, kind: 'action' })
      continue
    }
    items.push({ ...e })
  }
  // activite courante : derniere action ou reflexion significative
  const significant = items.filter(e => ['action', 'thought', 'message'].includes(e.kind) && (e.title || e.text))
  const current = significant.length ? significant[significant.length - 1] : null
  const currentText = current ? (current.title || (current.text || '').slice(0, 90)) : null

  const duration = data.started_at
    ? Math.round(((data.ended_at ? new Date(data.ended_at) : new Date()) - new Date(data.started_at)) / 1000)
    : 0

  async function answerPermission(optionId) {
    await post(`/api/devin/missions/${runId}/permission?project_id=${encodeURIComponent(project)}`, { option_id: optionId })
  }

  return (
    <div className="mission-live">
      <div className="rec-head">
        <h3>{data.label} — {data.run_id}</h3>
        <span className={`badge ${data.status}`}>{data.status}</span>
        <span className="dim">{duration}s · mode {data.mode}</span>
        {toolCount > 0 && <span className="dim small">· {toolCount} commandes exécutées</span>}
        {['running', 'starting'].includes(data.status) &&
          <button className="ko" onClick={() => post(`/api/devin/missions/${runId}/cancel?project_id=${encodeURIComponent(project)}`, {})}>annuler</button>}
        <button className="link" onClick={onClose}>fermer</button>
      </div>

      {data.usage?.totalTokens != null &&
        <p className="note">usage réel : {data.usage.totalTokens} tokens
          ({data.usage.inputTokens} entrée / {data.usage.outputTokens} sortie)</p>}

      {data.pending_permission && (
        <div className="permission-box">
          <strong>⚠ Devin demande une autorisation humaine</strong>
          <p>action : {data.pending_permission.tool_call}</p>
          <div className="actions">
            {data.pending_permission.options.map(o => (
              <button key={o.id} onClick={() => answerPermission(o.id)}>{o.name}</button>
            ))}
          </div>
          <p className="note">L'approbation d'une action ici n'est PAS une autorisation de publier
            ou modifier un site externe — celles-ci restent manuelles.</p>
        </div>
      )}

      {['running', 'starting', 'awaiting_permission'].includes(data.status) && currentText && (
        <div className="activity-now">
          <span className="activity-pulse" />
          {currentText}{(currentText || '').length >= 90 ? '…' : ''}
        </div>
      )}

      <div className="feed feed-clean" ref={feedRef}>
        {items.map((e, i) => (
          <div key={i} className={`evt-clean evt-${e.kind}`}>
            {e.kind === 'message' && (
              <div className="msg-bubble"><span className="who">devin</span><p>{e.text}</p></div>
            )}
            {e.kind === 'thought' && (
              <div className="thought-panel"><span className="who thought">💭 réflexion</span><p>{e.text}</p></div>
            )}
            {e.kind === 'action' && (
              <div className="action-pill">
                <span className="action-icon">{e.title?.startsWith('Ran') ? '🔍' : e.title?.startsWith('Read') ? '📄' : '✏️'}</span>
                <span className="action-title">{e.title || 'action'}</span>
              </div>
            )}
            {e.kind === 'error' && <div className="thought-panel error-panel"><span className="who error">erreur</span><p>{e.text}</p></div>}
            {e.kind === 'done' && <div className="done-banner">✓ mission terminée — {e.stopReason}</div>}
            {e.kind === 'notification' && e.text && <div className="msg-bubble notif"><p>{e.text}</p></div>}
          </div>
        ))}
      </div>
    </div>
  )
}

export default function Pilotage({ project, focus }) {
  const [types, setTypes] = useState(null)
  const [caps, setCaps] = useState(null)
  const [missions, setMissions] = useState(null)
  const [form, setForm] = useState({ mission_type: 'cycle_complet', mode: '', model: '', thought_level: '', custom_prompt: '' })
  const [liveRun, setLiveRun] = useState(null)
  const [advanced, setAdvanced] = useState(false)
  const [launching, setLaunching] = useState(false)
  const [error, setError] = useState(null)

  const loadMissions = () => project && get(`/api/devin/missions?project_id=${project}`).then(setMissions)
  useEffect(() => {
    get('/api/devin/mission-types').then(setTypes)
    get('/api/devin/capabilities').then(setCaps)
    loadMissions()
    const iv = setInterval(loadMissions, 5000)
    return () => clearInterval(iv)
  }, [project])

  const guided = focus?.type === 'devin_guided' ? focus : null
  useEffect(() => {
    if (focus?.type === 'devin_run' && focus.ids?.[0]) setLiveRun(focus.ids[0])
    if (focus?.type === 'devin_guided' && focus.mission_type) {
      setLiveRun(null)
      setForm({ mission_type: focus.mission_type, mode: '', model: '', thought_level: '', custom_prompt: '' })
      setAdvanced(false)
      setError(null)
    }
  }, [focus])
  async function launch() {
    if (launching) return
    setLaunching(true)
    setError(null)
    try {
      const body = {
        project_id: project,
        mission_type: form.mission_type,
        mode: form.mode || null,
        model: form.model || null,
        thought_level: form.thought_level || null,
        custom_prompt: form.mission_type === 'custom' ? form.custom_prompt : null,
      }
      const r = guided?.workplan_mission_id
        ? await post(`/api/projects/${encodeURIComponent(project)}/workplan/missions/${guided.workplan_mission_id}/launch`, {})
        : await post('/api/devin/missions', body)
      window.dispatchEvent(new CustomEvent('workplan-changed'))
      setLiveRun(r.run_id)
      loadMissions()
    } catch (e) { setError(e.message) }
    finally { setLaunching(false) }
  }

  if (!types || !caps) return <p>chargement…</p>


  const active = (missions?.active || []).filter(r => r.project_id === project)
  const history = (missions?.history || []).filter(r => !active.some(a => a.run_id === r.run_id))
  const interrupted = history.filter(r => ['interrupted', 'failed', 'error', 'cancelled'].includes(r.status))
  const finished = history.filter(r => !interrupted.includes(r))

  return (
    <div>
      <h2>Pilotage des missions Devin</h2>
      <p className="note">Missions réelles exécutées par Devin via ACP (protocole vérifié).
        {types.mode_warning}</p>

      {!caps.cli_found && <p className="warn-text">CLI Devin non détecté : lancement indisponible. Les conversations enregistrées restent consultables.</p>}
      {!liveRun && caps.cli_found && (
        <div className="launch-panel">
          <h3>{guided ? "Analyse proposée par votre plan de travail" : "Nouvelle mission"} — {project}</h3>
          {guided && <p className="note">Le type d’analyse est présélectionné par le guide. Vérifiez-le puis lancez Devin ; aucune publication automatique.</p>}
          <div className="form-grid">
            <label>Type de mission
              <select disabled={!!guided} value={form.mission_type} onChange={e => setForm({ ...form, mission_type: e.target.value })}>
                {types.types.map(t => <option key={t.id} value={t.id}>{t.label}</option>)}
              </select>
            </label>
          </div>
          {!guided?.workplan_mission_id && <button className="link" onClick={() => setAdvanced(v => !v)}>{advanced ? 'Masquer les réglages avancés' : 'Réglages avancés (modèle, permissions, réflexion)'}</button>}
          {advanced && !guided?.workplan_mission_id && <div className="form-grid">
            <label>Mode de permission
              <select value={form.mode} onChange={e => setForm({ ...form, mode: e.target.value })}>
                <option value="">défaut ({types.types.find(t => t.id === form.mission_type)?.default_mode})</option>
                {types.modes.filter(m => m !== 'bypass').map(m => <option key={m} value={m}>{m}</option>)}
              </select>
            </label>
            <label>Modèle
              <select value={form.model} onChange={e => setForm({ ...form, model: e.target.value })}>
                <option value="">défaut CLI</option>
                {caps.models.map(m => <option key={m} value={m}>{m}</option>)}
              </select>
            </label>
            <label>Niveau de réflexion
              <select value={form.thought_level} onChange={e => setForm({ ...form, thought_level: e.target.value })}>
                <option value="">défaut CLI</option>
                {caps.thought_levels.map(t => <option key={t} value={t}>{t}</option>)}
              </select>
            </label>
          </div>}
          {form.mission_type === 'custom' &&
            <textarea rows={4} placeholder="prompt libre — doit utiliser les skills/moteur du projet"
              value={form.custom_prompt} onChange={e => setForm({ ...form, custom_prompt: e.target.value })} />}
          <button className="ok big" disabled={launching} onClick={launch}>{launching ? 'Lancement…' : 'Lancer la mission réelle'}</button>
          {error && <p className="flash" style={{ background: '#fee2e2', borderColor: '#fca5a5' }}>{error}</p>}
        </div>
      )}

      {liveRun && <MissionLive key={liveRun} project={project} runId={liveRun} onClose={() => { setLiveRun(null); loadMissions(); window.dispatchEvent(new CustomEvent('workplan-changed')) }} />}

      {active.filter(a => a.run_id !== liveRun).length > 0 && <>
        <h3>Missions actives</h3>
        {active.filter(a => a.run_id !== liveRun).map(a => (
          <div className="rec" key={a.run_id}>
            <span className={`badge ${a.status}`}>{a.status}</span> {a.label}
            <button className="link" onClick={() => setLiveRun(a.run_id)}>suivre</button>
          </div>
        ))}
      </>}

      {[
        ['Interrompues / à vérifier', interrupted],
        ['Historique des missions', finished],
      ].map(([label, entries]) => <section key={label}>
        <h3>{label} ({entries.length})</h3>
        {entries.length === 0 && <p className="small dim">Aucune mission dans cette catégorie.</p>}
        {entries.map(h => <div className="rec" key={h.run_id}>
          <strong>{types.types.find(t => t.id === h.mission_type)?.label || h.mission_type}</strong>
          {' '}<span className={`badge ${h.status}`}>{h.status}</span>
          {' '}<span className="small dim">{h.started_at?.slice(0, 16).replace('T', ' ')}</span>
          {' '}<button className="link" onClick={() => setLiveRun(h.run_id)}>Conversation et détails</button>
          {h.error && <p className="small dim">{h.error}</p>}
          <details><summary className="small dim">Informations techniques</summary>
            <p className="mono small">{h.run_id}</p>
            <p className="small">Tokens : {(() => { try { return JSON.parse(h.usage_json || '{}').totalTokens ?? '—' } catch { return '—' } })()}</p>
          </details>
        </div>)}
      </section>)}
    </div>
  )
}
