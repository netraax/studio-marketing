import { useState, useEffect } from 'react'
import { get, post } from '../api'

const STATUS_LABELS = {
  a_faire: 'à faire', en_cours: 'en cours', attente_validation: 'à valider par vous',
  attente_donnees: 'en attente', terminee: 'terminée', bloquee: 'bloquée',
  echouee: 'échouée', reportee: 'reportée', ignoree: 'ignorée',
}
const STATUS_CLASS = {
  a_faire: 'pending', en_cours: 'running', attente_validation: 'pending',
  attente_donnees: 'pending', terminee: 'completed', bloquee: 'error',
  echouee: 'error', reportee: 'cancelled', ignoree: 'cancelled',
}

/* ou mene l'action principale d'une mission selon son type et sa prochaine etape */
function actionTarget(mission) {
  const t = mission.mission_type
  const next = mission.next_step
  if (!next) return null
  if (t === 'cycle_hebdo') return { screen: 'pilotage', label: 'lancer le cycle dans Pilotage' }
  if (t === 'revue_opportunites') return { screen: 'opportunities', label: 'ouvrir les Opportunités' }
  if (t === 'article') {
    if (['redaction', 'import', 'relecture', 'validation'].includes(next.id)) return { screen: 'articles', label: 'ouvrir l\'espace éditorial' }
    return { screen: 'validations', label: 'suivre dans Validations' }
  }
  if (t === 'mesures') return { screen: 'overview', label: 'voir les mesures' }
  if (next.id === 'approve' || next.id === 'implement' || next.id === 'diff' || next.id === 'commit' || next.id === 'push' || next.id === 'production')
    return { screen: 'validations', label: 'agir dans Validations' }
  if (next.id === 'devin_done') return { screen: 'pilotage', label: 'suivre dans Pilotage' }
  return { screen: 'validations', label: 'ouvrir Validations' }
}

function StepRow({ missionId, step, onChanged }) {
  const [busy, setBusy] = useState(false)
  async function toggle() {
    setBusy(true)
    if (step.done) {
      await fetch(`http://127.0.0.1:8765/api/workplan/missions/${missionId}/manual-step/${step.id}`, { method: 'DELETE' })
    } else {
      await post(`/api/workplan/missions/${missionId}/manual-step`, { step_id: step.id })
    }
    setBusy(false)
    onChanged()
  }
  return (
    <div className={`wp-step ${step.done ? 'wp-step-done' : ''}`}>
      <span className={`wp-step-check ${step.done ? 'done' : ''}`}>{step.done ? '✓' : ''}</span>
      <div className="wp-step-body">
        <span className="wp-step-label">{step.label}</span>
        {step.manual && <span className="wp-tag manual">validation humaine</span>}
        {!step.manual && !step.done && <span className="wp-tag auto">vérification auto</span>}
        {step.done && step.proof && (
          <span className="wp-proof" title={step.at ? `validé le ${step.at.slice(0, 16).replace('T', ' ')}` : ''}>
            preuve : {step.proof}
          </span>
        )}
      </div>
      {step.manual && (
        <button className="wp-mini-btn" disabled={busy} onClick={toggle}>
          {step.done ? 'annuler' : 'marquer fait'}
        </button>
      )}
    </div>
  )
}

function MissionCard({ mission, guided, onChanged, onIgnore, onPostpone }) {
  const [open, setOpen] = useState(guided)
  const target = actionTarget(mission)
  const pct = mission.total_steps ? Math.round(100 * mission.completed_steps / mission.total_steps) : 0
  const terminal = ['terminee', 'ignoree', 'echouee'].includes(mission.status)

  return (
    <div className={`wp-card ${guided ? 'wp-guided' : ''} ${mission.status === 'terminee' ? 'wp-done' : ''} ${mission.status === 'bloquee' ? 'wp-blocked' : ''}`}>
      <div className="wp-card-head" onClick={() => setOpen(!open)}>
        <span className={`prio ${mission.priority}`}>{mission.priority}</span>
        <div className="wp-card-titles">
          <strong>{mission.title}</strong>
          <span className="small dim">{mission.reason}</span>
        </div>
        <div className="wp-card-meta">
          <span className="wp-time">{mission.estimated_minutes} min</span>
          <span className={`badge ${STATUS_CLASS[mission.status]}`}>{STATUS_LABELS[mission.status]}</span>
        </div>
      </div>

      <div className="wp-progress"><div className="wp-progress-fill" style={{ width: `${pct}%` }} /></div>

      {open && (
        <div className="wp-card-body">
          <div className="wp-steps">
            {mission.steps.map(st => (
              <StepRow key={st.id} missionId={mission.id} step={st} onChanged={onChanged} />
            ))}
          </div>

          {mission.instructions.length > 0 && (
            <details className="wp-instructions">
              <summary>instructions détaillées</summary>
              <ol>
                {mission.instructions.map((ins, i) => <li key={i}>{ins}</li>)}
              </ol>
            </details>
          )}

          {!terminal && (
            <div className="wp-actions">
              {target && (
                <button className="ok wp-go"
                  onClick={() => window.dispatchEvent(new CustomEvent('nav', { detail: target.screen }))}>
                  {target.label} →
                </button>
              )}
              {mission.mission_type === 'corrections_techniques' && (
                <span className="small dim">modèle conseillé : swe-2-flash-medium</span>
              )}
              <div style={{ flex: 1 }} />
              <button className="link" onClick={() => onPostpone(mission)}>reporter à demain</button>
              <button className="link dim" onClick={() => onIgnore(mission)}>ignorer…</button>
            </div>
          )}
          {mission.status === 'terminee' && (
            <p className="wp-done-note">✓ mission terminée — preuves horodatées conservées dans l'historique</p>
          )}
          {mission.status === 'bloquee' && (
            <p className="wp-blocked-note">mission bloquée — la réalisation associée a échoué ou a été interrompue. Consultez l'onglet Missions pour le détail, ou ignorez cette mission avec justification.</p>
          )}
        </div>
      )}
    </div>
  )
}

function WeekView({ project }) {
  const [data, setData] = useState(null)
  useEffect(() => { get(`/api/projects/${project}/workplan/week`).then(setData).catch(() => {}) }, [project])
  if (!data) return null
  const dayNames = ['lun', 'mar', 'mer', 'jeu', 'ven', 'sam', 'dim']
  return (
    <div className="wp-week">
      <h3>Vue hebdomadaire <span className="small dim">— les jours futurs sont prévisionnels et s'adaptent</span></h3>
      <div className="wp-week-grid">
        {data.week.map((d, i) => (
          <div key={d.date} className={`wp-day-col ${d.date === new Date().toISOString().slice(0, 10) ? 'today' : ''}`}>
            <div className="wp-day-head">{dayNames[i]} <span className="small dim">{d.date.slice(8)}</span></div>
            {d.missions.length === 0 && <p className="small dim">—</p>}
            {d.missions.map(m => (
              <div key={m.id} className={`wp-day-item st-${m.status}`} title={m.title}>
                {m.status === 'terminee' ? '✓ ' : ''}{m.title.slice(0, 28)}{m.title.length > 28 ? '…' : ''}
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  )
}

function RoadmapView({ project }) {
  const [data, setData] = useState(null)
  useEffect(() => { get(`/api/projects/${project}/workplan/roadmap`).then(setData).catch(() => {}) }, [project])
  if (!data) return null
  return (
    <div className="wp-roadmap">
      <h3>Feuille de route 30 jours <span className="small dim">— progression du travail, pas du référencement</span></h3>
      {data.objectives.map(o => (
        <div key={o.id} className="wp-objective">
          <div className="wp-obj-head">
            <strong>{o.title}</strong>
            <span className="small dim">{o.work.done}/{o.work.missions} missions terminées</span>
          </div>
          <div className="wp-progress"><div className="wp-progress-fill obj" style={{ width: `${o.work.pct}%` }} /></div>
          <p className="small dim">{o.description} · {o.seo_note}</p>
        </div>
      ))}
      <p className="small dim wp-honest">{data.note_honnete}</p>
    </div>
  )
}

export default function PlanTravail({ project }) {
  const [plan, setPlan] = useState(null)
  const [guided, setGuided] = useState(false)
  const [ignoreFor, setIgnoreFor] = useState(null)
  const [ignoreReason, setIgnoreReason] = useState('')
  const [msg, setMsg] = useState(null)

  const load = () => {
    if (!project) return
    get(`/api/projects/${project}/workplan/today`).then(setPlan).catch(() => {})
  }
  useEffect(load, [project])
  if (!plan) return <p>chargement du plan…</p>

  async function onIgnore(m) {
    setIgnoreFor(m)
  }
  async function confirmIgnore() {
    await post(`/api/workplan/missions/${ignoreFor.id}/ignore`, { reason: ignoreReason })
    setIgnoreFor(null); setIgnoreReason('')
    setMsg('mission ignorée avec justification — elle ne sera pas reproposée')
    load()
  }
  async function onPostpone(m) {
    await post(`/api/workplan/missions/${m.id}/postpone`, {})
    setMsg(`« ${m.title} » reportée à demain — historique conservé`)
    load()
  }

  const s = plan.stats
  // la premiere mission non terminee = cible du mode guide
  const firstAction = plan.missions.find(m => !['terminee'].includes(m.status))

  return (
    <div className="wp-page">
      <div className="wp-header">
        <div>
          <h2>Mon plan de travail</h2>
          <p className="wp-date-line">
            {plan.weekday} {plan.date} — thème du jour : <strong className="wp-theme">{plan.theme}</strong>
          </p>
        </div>
        {firstAction && !guided && (
          <button className="wp-start" onClick={() => setGuided(true)}>
            ▶ Commencer ma journée
          </button>
        )}
      </div>

      {msg && <p className="flash">{msg}</p>}

      {plan.empty ? (
        <div className="wp-empty">
          <h3>aucune action nécessaire aujourd'hui</h3>
          <p className="dim">Le moteur n'a détecté aucune action pertinente — pas de tâches artificielles pour remplir la journée.
          Vous pouvez attendre sereinement, ou consulter la <button className="link" onClick={() => window.dispatchEvent(new CustomEvent('nav', { detail: 'overview' }))}>Vue d'ensemble</button> par curiosité.</p>
        </div>
      ) : (
        <>
          <div className="wp-dashboard">
            <div className="wp-stat"><span className="wp-stat-n">{s.total}</span><span className="small dim">mission{s.total > 1 ? 's' : ''} du jour</span></div>
            <div className="wp-stat"><span className="wp-stat-n lime">{s.done_today}</span><span className="small dim">terminée{s.done_today > 1 ? 's' : ''}</span></div>
            <div className="wp-stat"><span className="wp-stat-n">{s.in_progress}</span><span className="small dim">en cours</span></div>
            <div className="wp-stat"><span className="wp-stat-n amber">{s.waiting_validation}</span><span className="small dim">à valider</span></div>
            <div className="wp-stat"><span className="wp-stat-n">{s.remaining_minutes} min</span><span className="small dim">temps restant estimé</span></div>
            <div className="wp-progress-global">
              <div className="wp-progress"><div className="wp-progress-fill" style={{ width: `${s.progress_pct}%` }} /></div>
              <span className="small dim">progression du jour : {s.progress_pct}%</span>
            </div>
          </div>

          {guided && firstAction && (
            <div className="wp-guide-banner">
              <span>mode guidé — votre prochaine action :</span>
              <strong>{firstAction.next_step ? firstAction.next_step.label : firstAction.title}</strong>
              <button className="link" onClick={() => setGuided(false)}>quitter le mode guidé</button>
            </div>
          )}

          {plan.missions.map(m => (
            <MissionCard key={m.id} mission={m} guided={guided && firstAction && m.id === firstAction.id}
              onChanged={load} onIgnore={onIgnore} onPostpone={onPostpone} />
          ))}

          {plan.deferred_count > 0 && (
            <p className="small dim">{plan.deferred_count} mission{plan.deferred_count > 1 ? 's' : ''} supplémentaire{plan.deferred_count > 1 ? 's' : ''} en file — volontairement limitée{plan.deferred_count > 1 ? 's' : ''} à {3} par jour pour ne pas vous submerger.</p>
          )}

          {plan.done_today.length > 0 && (
            <details className="wp-done-list">
              <summary className="small">terminées aujourd'hui ({plan.done_today.length})</summary>
              {plan.done_today.map(m => (
                <div key={m.id} className="wp-day-item st-terminee">✓ {m.title}</div>
              ))}
            </details>
          )}
        </>
      )}

      {ignoreFor && (
        <div className="wp-modal">
          <div className="wp-modal-box">
            <h3>ignorer « {ignoreFor.title} » ?</h3>
            <p className="small dim">une justification est obligatoire — les décisions restent explicables dans le temps.</p>
            <textarea rows={2} value={ignoreReason} onChange={e => setIgnoreReason(e.target.value)}
              placeholder="pourquoi ignorer cette mission ?" />
            <div className="actions">
              <button className="ko" disabled={ignoreReason.trim().length < 5} onClick={confirmIgnore}>confirmer l'ignorance</button>
              <button className="link" onClick={() => setIgnoreFor(null)}>annuler</button>
            </div>
          </div>
        </div>
      )}

      <WeekView project={project} />
      <RoadmapView project={project} />
    </div>
  )
}
