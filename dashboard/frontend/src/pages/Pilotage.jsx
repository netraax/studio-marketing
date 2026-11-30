import { useState, useEffect, useRef } from 'react'
import { get, post } from '../api'

function MissionLive({ runId, onClose }) {
  const [data, setData] = useState(null)
  const cursor = useRef(0)
  const feedRef = useRef(null)

  useEffect(() => {
    let stop = false
    async function poll() {
      while (!stop) {
        try {
          const d = await get(`/api/devin/missions/${runId}?events_since=${cursor.current}`)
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
    await post(`/api/devin/missions/${runId}/permission`, { option_id: optionId })
  }

  return (
    <div className="mission-live">
      <div className="rec-head">
        <h3>{data.label} — {data.run_id}</h3>
        <span className={`badge ${data.status}`}>{data.status}</span>
        <span className="dim">{duration}s · mode {data.mode}</span>
        {toolCount > 0 && <span className="dim small">· {toolCount} commandes exécutées</span>}
        {['running', 'starting'].includes(data.status) &&
          <button className="ko" onClick={() => post(`/api/devin/missions/${runId}/cancel`, {})}>annuler</button>}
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

export default function Pilotage({ project }) {
  const [types, setTypes] = useState(null)
  const [caps, setCaps] = useState(null)
  const [missions, setMissions] = useState(null)
  const [form, setForm] = useState({ mission_type: 'cycle_complet', mode: '', model: '', thought_level: '', custom_prompt: '' })
  const [liveRun, setLiveRun] = useState(null)
  const [error, setError] = useState(null)

  const loadMissions = () => project && get(`/api/devin/missions?project_id=${project}`).then(setMissions)
  useEffect(() => {
    get('/api/devin/mission-types').then(setTypes)
    get('/api/devin/capabilities').then(setCaps)
    loadMissions()
    const iv = setInterval(loadMissions, 5000)
    return () => clearInterval(iv)
  }, [project])

  async function launch() {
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
      const r = await post('/api/devin/missions', body)
      setLiveRun(r.run_id)
      loadMissions()
    } catch (e) { setError(e.message) }
  }

  if (!types || !caps) return <p>chargement…</p>
  if (!caps.cli_found) return <div>
    <h2>Pilotage Devin</h2>
    <p>⚠ CLI Devin non détecté — l'intégration ne peut pas démarrer honnêtement.</p>
  </div>

  const active = missions?.active || []
  const history = missions?.history || []

  return (
    <div>
      <h2>Pilotage des missions Devin</h2>
      <p className="note">Missions réelles exécutées par Devin via ACP (protocole vérifié).
        {types.mode_warning}</p>

      {!liveRun && (
        <div className="launch-panel">
          <h3>Nouvelle mission — {project}</h3>
          <div className="form-grid">
            <label>Type de mission
              <select value={form.mission_type} onChange={e => setForm({ ...form, mission_type: e.target.value })}>
                {types.types.map(t => <option key={t.id} value={t.id}>{t.label}</option>)}
              </select>
            </label>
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
          </div>
          {form.mission_type === 'custom' &&
            <textarea rows={4} placeholder="prompt libre — doit utiliser les skills/moteur du projet"
              value={form.custom_prompt} onChange={e => setForm({ ...form, custom_prompt: e.target.value })} />}
          <button className="ok big" onClick={launch}>lancer la mission réelle</button>
          {error && <p className="flash" style={{ background: '#fee2e2', borderColor: '#fca5a5' }}>{error}</p>}
        </div>
      )}

      {liveRun && <MissionLive runId={liveRun} onClose={() => { setLiveRun(null); loadMissions() }} />}

      {active.filter(a => a.run_id !== liveRun).length > 0 && <>
        <h3>Missions actives</h3>
        {active.filter(a => a.run_id !== liveRun).map(a => (
          <div className="rec" key={a.run_id}>
            <span className={`badge ${a.status}`}>{a.status}</span> {a.label}
            <button className="link" onClick={() => setLiveRun(a.run_id)}>suivre</button>
          </div>
        ))}
      </>}

      <h3>Historique</h3>
      <table>
        <thead><tr><th>Mission</th><th>Type</th><th>Statut</th><th>Tokens</th><th>Début</th><th></th></tr></thead>
        <tbody>
          {history.map(h => (
            <tr key={h.run_id}>
              <td className="mono small">{h.run_id}</td>
              <td>{h.mission_type}</td>
              <td><span className={`badge ${h.status}`}>{h.status}</span></td>
              <td>{(() => { try { return JSON.parse(h.usage_json || '{}').totalTokens ?? '—' } catch { return '—' } })()}</td>
              <td className="small">{h.started_at?.slice(0, 16).replace('T', ' ')}</td>
              <td><button className="link" onClick={() => setLiveRun(h.run_id)}>détail</button></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
