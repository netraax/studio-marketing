import { useState, useEffect } from 'react'
import { get, post } from '../api'

const ENGINE_STEP_LABELS = {
  init: 'initialisation', gsc_collect: 'collecte GSC', audit: 'audit technique',
  opportunities: 'opportunités', competitors: 'analyse concurrentielle',
  actions: 'plan d\'actions', record: 'enregistrement',
}
const STATUS_LABELS = {
  completed: 'terminée', running: 'en cours', partial: 'partielle', failed: 'échouée',
  blocked: 'bloquée', cancelled: 'annulée', error: 'erreur', awaiting_permission: 'permission attendue',
  done: 'terminée', queued: 'en file', interrupted: 'interrompue',
}

function statusLabel(s) { return STATUS_LABELS[s] || s }

function DevinRunCard({ run, onOpen }) {
  const dur = run.duration_s ? `${Math.floor(run.duration_s / 60)} min ${run.duration_s % 60} s` : '—'
  return (
    <tr className="run-row" onClick={() => onOpen(run)}>
      <td>
        <strong>{run.label}</strong>
        {run.implementation && <span className="badge running impl-badge">impl #{run.implementation.id}</span>}
        <div className="small dim mono">{run.run_id.slice(0, 12)} · {run.mode}</div>
      </td>
      <td>{run.started_at?.slice(0, 16).replace('T', ' ')}</td>
      <td>{dur}</td>
      <td className="small">{run.tokens_input ? `${(run.tokens_input / 1000).toFixed(0)}k in / ${(run.tokens_output / 1000).toFixed(0)}k out` : '—'}</td>
      <td><span className={`badge ${run.status}`}>{statusLabel(run.status)}</span></td>
    </tr>
  )
}

export default function Missions({ project }) {
  const [engine, setEngine] = useState(null)
  const [runs, setRuns] = useState([])
  const [detail, setDetail] = useState(null)
  const [runDetail, setRunDetail] = useState(null)

  useEffect(() => {
    if (!project) return
    get(`/api/projects/${project}/missions`).then(setEngine).catch(() => setEngine(null))
    get(`/api/projects/${project}/devin-runs`).then(d => setRuns(d.runs || [])).catch(() => {})
  }, [project])
  if (!engine) return <p>chargement…</p>

  async function openRun(run) {
    const d = await get(`/api/devin/missions/${run.run_id}`).catch(() => null)
    setRunDetail(d)
  }

  return (
    <div className="missions-page">
      <h2>Missions</h2>
      <p className="note">Missions Devin (agent IA) et cycles moteur (scripts déterministes). Les statuts reflètent l'état réel — une étape bloquée n'est jamais masquée.</p>

      <h3>Missions Devin</h3>
      {runs.length === 0 ? <p className="dim small">aucune mission Devin enregistrée</p> : (
        <table>
          <thead><tr><th>Mission</th><th>Début</th><th>Durée</th><th>Tokens</th><th>Statut</th></tr></thead>
          <tbody>{runs.map(r => <DevinRunCard key={r.run_id} run={r} onOpen={openRun} />)}</tbody>
        </table>
      )}

      {runDetail && (
        <div className="drawer">
          <h3>{runDetail.label || runDetail.mission_type} — détail</h3>
          <p className="small dim mono">{runDetail.run_id} · session {runDetail.session_id || '—'}</p>
          {runDetail.error && <p className="warn-text small">erreur : {runDetail.error}</p>}
          {runDetail.status === "interrupted" && <p className="warn-text">Mission interrompue par un redémarrage. Le journal montre les dernières traces enregistrées, pas une garantie de réussite. Pour une mise en œuvre liée, ouvrez Validations et cliquez sur Reprendre la mission.</p>}
          <h4 className="drawer-sub">journal des événements</h4>
          <div className="events-log">
            {(runDetail.events || []).slice(-60).map((e, i) => (
              <div key={i} className="event-line">
                <span className="small dim mono">{(e.t || '').slice(11, 19)}</span>
                <span className="small event-kind">{e.kind}</span>
                <span className="small event-msg">{(e.text || e.title || e.tool || (typeof e.data === 'string' ? e.data : JSON.stringify(e.data || e))).slice(0, 500)}</span>
              </div>
            ))}
            {(!runDetail.events || runDetail.events.length === 0) && <p className="dim small">aucun événement enregistré</p>}
          </div>
          {['running', 'awaiting_permission'].includes(runDetail.status) && (
            <div className="actions">
              <button className="ko" onClick={async () => {
                await post(`/api/devin/missions/${runDetail.run_id}/cancel`, {})
                openRun(runDetail)
              }}>annuler la mission</button>
              <a className="button-link" href="/pilotage" onClick={e => { e.preventDefault(); window.dispatchEvent(new CustomEvent('nav', { detail: 'pilotage' })) }}>suivre dans Pilotage →</a>
            </div>
          )}
          <button onClick={() => setRunDetail(null)}>fermer</button>
        </div>
      )}

      <h3>Cycles moteur</h3>
      <table>
        <thead><tr><th>Mission</th><th>Début</th><th>Statut</th><th></th></tr></thead>
        <tbody>
          {engine.missions.map(m => (
            <tr key={m.mission_id}>
              <td className="mono small">{m.mission_id}</td>
              <td>{m.started_at?.slice(0, 16).replace('T', ' ')}</td>
              <td><span className={`badge ${m.status}`}>{statusLabel(m.status)}</span></td>
              <td><button onClick={() => get(`/api/missions/${m.mission_id}`).then(setDetail)}>étapes</button></td>
            </tr>
          ))}
        </tbody>
      </table>
      {detail && (
        <div className="drawer">
          <h3>Étapes — {detail.mission.mission_id}</h3>
          <table>
            <thead><tr><th>Étape</th><th>Statut</th><th>Nature données</th><th>Note</th></tr></thead>
            <tbody>
              {detail.steps.map(s => (
                <tr key={s.step}>
                  <td>{ENGINE_STEP_LABELS[s.step] || s.step}</td>
                  <td><span className={`badge ${s.status}`}>{statusLabel(s.status)}</span></td>
                  <td className={s.data_nature === 'fixture' ? 'warn-text' : ''}>{s.data_nature}</td>
                  <td className="small dim">{s.status === 'blocked' ? 'exige le jugement de l\'agent — closable après travail réel' : ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="small dim">les étapes bloquées peuvent être clôturées par l'agent avec preuves après réalisation effective du travail (commande complete-step).</p>
          <button onClick={() => setDetail(null)}>fermer</button>
        </div>
      )}
    </div>
  )
}
