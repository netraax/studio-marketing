import { useState, useEffect } from 'react'
import { get } from '../api'
import { navTo } from '../App'

/* Bandeau de mission active — visible dans tous les onglets, reducible.
   Persiste cote serveur : survive a l'actualisation et au redemarrage. */
export default function MissionBanner({ project, screen }) {
  const [state, setState] = useState(null)
  const [collapsed, setCollapsed] = useState(false)

  const load = () => {
    if (!project) return
    get(`/api/projects/${project}/workplan/state`).then(setState).catch(() => {})
  }
  useEffect(() => {
    load()
    const t = setInterval(load, 10000)
    const onRefresh = () => load()
    window.addEventListener('workplan-changed', onRefresh)
    return () => { clearInterval(t); window.removeEventListener('workplan-changed', onRefresh) }
  }, [project])

  const m = state && state.active_mission
  if (!m) return null

  const next = m.next_step
  const pct = m.total_steps ? Math.round(100 * m.completed_steps / m.total_steps) : 0
  const act = next && next.action

  if (collapsed) {
    return (
      <div className="mission-banner collapsed" onClick={() => setCollapsed(false)} title="déplier le bandeau de mission">
        <span className="mb-dot" />
        <span className="mb-title-mini">{m.title}</span>
        <span className="small dim">{m.completed_steps}/{m.total_steps}</span>
        <span className="mb-expand">▸</span>
      </div>
    )
  }

  return (
    <div className="mission-banner">
      <div className="mb-row">
        <div className="mb-info">
          <span className="mb-kicker">mission active</span>
          <strong>{m.title}</strong>
          <div className="wp-progress mb-progress"><div className="wp-progress-fill" style={{ width: `${pct}%` }} /></div>
        </div>
        <div className="mb-next">
          {next ? (
            <>
              <span className="small dim">prochaine action :</span>
              <span className="mb-next-label">{next.label}</span>
              {act && act.instruction && <span className="small dim mb-instr">{act.instruction}</span>}
            </>
          ) : <span className="small dim">toutes les étapes sont franchies — validation finale en cours</span>}
        </div>
        <div className="mb-actions">
          {act && act.screen && act.screen !== screen && (
            <button className="ok" onClick={() => navTo(act.screen, act.focus)}>
              {act.cta || 'y aller'} →
            </button>
          )}
          {screen !== 'plan' && (
            <button className="link" onClick={() => navTo('plan')}>retour à ma mission</button>
          )}
          <button className="mb-collapse" title="réduire" onClick={() => setCollapsed(true)}>▾</button>
        </div>
      </div>
    </div>
  )
}
