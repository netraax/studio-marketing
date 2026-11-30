import { useState, useEffect } from 'react'
import { get, post } from '../api'

function OppCard({ o, onAction }) {
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const m = o.metrics_28d

  async function act(fn, confirmMsg) {
    setBusy(true)
    try { await fn() } finally { setBusy(false) }
  }

  return (
    <div className={`rec opp-card ${o.status !== 'proposed' ? 'done' : ''}`}>
      <div className="rec-head">
        <span className="score-badge" title="score = 45% demande + 30% atteignabilité + 25% écart CTR">{Math.round(o.score)}</span>
        <strong>{o.query || o.page_url || 'opportunité technique'}</strong>
        <span className="badge pending">{o.type_label}</span>
        {o.status !== 'proposed' && <span className="badge approved">{o.status === 'accepted' ? 'recommandation générée' : o.status}</span>}
      </div>
      <div className="opp-meta small dim">
        {o.page_url && <span className="url">{o.page_url.replace('https://www.vintalyze.fr', '')}</span>}
        {m && (
          <span>
            {m.impressions} impressions · {m.clicks} clics · CTR {m.ctr}% · pos. {m.position ?? '—'}
            <em> (28 j réels)</em>
          </span>
        )}
        <span>confiance : {o.confidence}</span>
        {o.intent && <span>intention : {o.intent}</span>}
      </div>
      <div className="small" style={{ margin: '6px 0', color: 'var(--text-dim)' }}>
        action recommandée : {o.recommended_action}
      </div>

      {open && (
        <div className="opp-detail">
          <h3>détails et preuves</h3>
          <table className="mini-table">
            <tbody>
              <tr><td className="small">détectée le</td><td className="small mono">{(o.detected_at || '').slice(0, 10)}</td></tr>
              <tr><td className="small">score</td><td className="small">{o.score} / 100 — méthode : 45% demande + 30% atteignabilité + 25% écart CTR</td></tr>
              {o.impact_estimate && <tr><td className="small">impact estimé</td><td className="small">{o.impact_estimate}</td></tr>}
              {o.effort_estimate && <tr><td className="small">effort estimé</td><td className="small">{o.effort_estimate}</td></tr>}
              {o.evidence && Object.keys(o.evidence).length > 0 && (
                <tr><td className="small">preuves</td>
                  <td className="small mono">{JSON.stringify(o.evidence)}</td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      <div className="actions">
        <button onClick={() => setOpen(!open)}>{open ? 'masquer' : 'voir les détails'}</button>
        <button disabled={busy} title="lance une mission Devin qui analyse cette opportunité en profondeur"
          onClick={() => act(() => onAction('analyze', o))}>analyser avec Devin</button>
        <button className="ok" disabled={busy || o.status === 'accepted'}
          title="crée une recommandation concrète dans Validations — doublons fusionnés automatiquement"
          onClick={() => act(() => onAction('generate', o))}>générer une recommandation</button>
        <button className="ko" disabled={busy} onClick={() => act(() => onAction('ignore', o))}>ignorer</button>
      </div>
    </div>
  )
}

export default function Opportunities({ project, onNavigate }) {
  const [data, setData] = useState(null)
  const [msg, setMsg] = useState(null)
  const [filter, setFilter] = useState('')

  const load = () => project && get(`/api/projects/${project}/opportunities`).then(setData)
  useEffect(() => { load().catch(() => setData(null)) }, [project])
  if (!data) return <p>chargement…</p>

  async function handle(action, o) {
    if (action === 'generate') {
      const r = await post(`/api/opportunities/${o.id}/generate-recommendation`, {})
      setMsg(r.dedupliquee
        ? `opportunité « ${o.query} » — recommandation existante #${r.recommendation.id} actualisée (doublon fusionné, aucun duplicata)`
        : `recommandation #${r.recommendation.id} créée — retrouvez-la dans Validations`)
      load()
    } else if (action === 'ignore') {
      await post(`/api/opportunities/${o.id}/ignore`, {})
      setMsg(`opportunité « ${o.query} » ignorée`)
      load()
    } else if (action === 'analyze') {
      const prompt = [
        `Analyse approfondie de l'opportunité SEO #${o.id} du projet ${project}.`,
        `Requête : « ${o.query} » — page : ${o.page_url} — type : ${o.type_label} — score : ${o.score}.`,
        o.metrics_28d ? `Métriques 28j réelles : ${o.metrics_28d.impressions} impressions, ${o.metrics_28d.clicks} clics, CTR ${o.metrics_28d.ctr}%, position ${o.metrics_28d.position}.` : '',
        `Vérifie la réalité de cette opportunité dans les données SQLite du studio (engine/db.py, base storage/marketing-studio.db), analyse la SERP et la page concernée, puis produis un rapport dans reports/${project}/ avec : validation ou invalidation de l'opportunité, plan d'action précis, estimation d'impact honnête. N'invente aucune donnée.`,
      ].join('\n')
      const r = await post('/api/devin/missions', {
        project_id: project, mission_type: 'custom', custom_prompt: prompt, mode: 'accept-edits',
      })
      setMsg(`mission d'analyse lancée (${r.run_id?.slice(0, 8)}…) — suivez-la dans Pilotage Devin`)
    }
  }

  const list = data.opportunities.filter(o =>
    !filter || (o.query || '').toLowerCase().includes(filter.toLowerCase()) ||
    (o.page_url || '').toLowerCase().includes(filter.toLowerCase()))

  return (
    <div className="opps-page">
      <h2>Opportunités — {project}</h2>
      <p className="note">
        {data.methodology}. Métriques réelles {data.period?.start} → {data.period?.end}.
      </p>
      {msg && <p className="flash">{msg}</p>}
      <div className="table-tools">
        <input className="search-input" placeholder="filtrer par requête ou page…"
          value={filter} onChange={e => setFilter(e.target.value)} />
        <span className="small dim">{list.length} opportunité{list.length > 1 ? 's' : ''}</span>
      </div>
      {list.map(o => <OppCard key={o.id} o={o} onAction={handle} />)}
      {list.length === 0 && <p className="dim">aucune opportunité ne correspond au filtre</p>}
    </div>
  )
}
