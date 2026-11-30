import { useState, useEffect } from 'react'
import { get, post } from '../api'

export default function Validations({ project }) {
  const [data, setData] = useState(null)
  const [msg, setMsg] = useState(null)

  const load = () => project && get(`/api/projects/${project}/recommendations`).then(setData)
  useEffect(() => { load().catch(() => setData(null)) }, [project])
  if (!data) return <p>chargement…</p>

  async function decide(id, decision, deployed_at) {
    const body = { decision }
    if (deployed_at) body.deployed_at = deployed_at
    const r = await post(`/api/recommendations/${id}/validate`, body)
    setMsg(`recommandation #${id} → ${r.recommendation.validation_status} — aucune publication automatique`)
    load()
  }

  const pending = data.recommendations.filter(r => r.validation_status === 'pending')
  const done = data.recommendations.filter(r => r.validation_status !== 'pending')

  return (
    <div>
      <h2>Validations — contrôle humain</h2>
      <p className="note">Approuver ne publie rien : la mise en œuvre reste manuelle ou via mission validée.</p>
      {msg && <p className="flash">{msg}</p>}
      <h3>En attente ({pending.length})</h3>
      {pending.map(r => (
        <div className="rec" key={r.id}>
          <div className="rec-head">
            <span className={`prio ${r.priority}`}>{r.priority}</span>
            <strong>{r.title}</strong>
            <span className="dim">{r.action_type}</span>
          </div>
          <p>{r.detail}</p>
          <div className="actions">
            <button className="ok" onClick={() => decide(r.id, 'approved')}>approuver</button>
            <button className="ko" onClick={() => decide(r.id, 'rejected')}>rejeter</button>
          </div>
        </div>
      ))}
      {done.length > 0 && <>
        <h3>Décidées ({done.length})</h3>
        {done.map(r => (
          <div className="rec done" key={r.id}>
            <div className="rec-head">
              <span className={`badge ${r.validation_status}`}>{r.validation_status}</span> {r.title}
              <button className="link" onClick={() => decide(r.id, 'pending')}>remettre en attente</button>
            </div>
            {r.validation_status === 'approved' && (
              <div className="publish-row">
                <span className="small dim">déployée par vos soins ? déclarez la mise en production pour activer la mesure avant/après :</span>
                <input type="date" defaultValue={new Date().toISOString().slice(0, 10)}
                  id={`dep-${r.id}`} max={new Date().toISOString().slice(0, 10)} />
                <button className="ok"
                  onClick={() => decide(r.id, 'published', document.getElementById(`dep-${r.id}`).value)}>
                  déclarer en production
                </button>
              </div>
            )}
          </div>
        ))}
      </>}
    </div>
  )
}
