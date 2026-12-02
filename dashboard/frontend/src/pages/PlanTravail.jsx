import { useState, useEffect } from 'react'
import { get, post, put } from '../api'
import { navTo } from '../App'

const STATUS_LABELS = {
  a_faire: 'à faire', en_cours: 'en cours', attente_validation: 'à valider par vous',
  attente_donnees: 'en attente de résultats', terminee: 'terminée', bloquee: 'bloquée',
  echouee: 'échouée', reportee: 'reportée', ignoree: 'ignorée',
}
const STATUS_CLASS = {
  a_faire: 'pending', en_cours: 'running', attente_validation: 'pending',
  attente_donnees: 'pending', terminee: 'completed', bloquee: 'error',
  echouee: 'error', reportee: 'cancelled', ignoree: 'cancelled',
}

function refreshBanner() {
  window.dispatchEvent(new CustomEvent('workplan-changed'))
}

function StepRow({ project, missionId, step, num, onChanged }) {
  const [busy, setBusy] = useState(false)
  async function toggle() {
    setBusy(true)
    if (step.done) {
      await fetch(`http://127.0.0.1:8765/api/workplan/missions/${missionId}/manual-step/${step.id}?project_id=${encodeURIComponent(project)}`, { method: 'DELETE' })
    } else {
      await post(`/api/workplan/missions/${missionId}/manual-step?project_id=${encodeURIComponent(project)}`, { step_id: step.id })
    }
    setBusy(false)
    onChanged()
  }
  return (
    <div className={`wp-step ${step.done ? 'wp-step-done' : ''}`}>
      <span className={`wp-step-check ${step.done ? 'done' : ''}`}>{step.done ? '✓' : num}</span>
      <div className="wp-step-body">
        <span className="wp-step-label">{step.label}</span>
        {step.manual && <span className="wp-tag manual" title="cette étape ne peut pas être vérifiée automatiquement — c'est vous qui décidez">à valider vous-même</span>}
        {step.done && step.mode === 'manuel' && <span className="wp-tag manual">validée par vous</span>}
        {!step.manual && !step.done && <span className="wp-tag auto" title="le studio vérifie tout seul que c'est fait">vérification auto</span>}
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

function MissionCard({ project, mission, onChanged, onIgnore, onPostpone, onActivate, isActive, defaultOpen }) {
  const [open, setOpen] = useState(!!defaultOpen)
  const pct = mission.total_steps ? Math.round(100 * mission.completed_steps / mission.total_steps) : 0
  const terminal = ['terminee', 'ignoree', 'echouee'].includes(mission.status)
  const next = mission.next_step
  const act = next && next.action

  return (
    <div className={`wp-card ${isActive ? 'wp-guided' : ''} ${mission.status === 'terminee' ? 'wp-done' : ''} ${mission.status === 'bloquee' ? 'wp-blocked' : ''}`}
      data-focus-type="workplan_mission" data-focus-id={mission.id}>
      <div className="wp-card-head" onClick={() => setOpen(!open)}>
        <span className={`prio ${mission.priority}`}>{mission.priority}</span>
        <div className="wp-card-titles">
          <strong>{mission.title}</strong>
          <span className="small dim">{mission.reason}</span>
        </div>
        <div className="wp-card-meta">
          <span className="wp-time" title="estimation de VOTRE temps — le travail de Devin n'est pas compté">{mission.estimated_minutes} min pour vous</span>
          <span className={`badge ${STATUS_CLASS[mission.status]}`}>{STATUS_LABELS[mission.status]}</span>
        </div>
      </div>

      <div className="wp-progress"><div className="wp-progress-fill" style={{ width: `${pct}%` }} /></div>

      {open && (
        <div className="wp-card-body">
          <div className="wp-steps">
            {mission.steps.map((st, idx) => (
              <StepRow project={project} key={st.id} missionId={mission.id} step={st} num={idx + 1} onChanged={onChanged} />
            ))}
          </div>

          {!terminal && (
            <div className="wp-actions">
              {act && act.screen && (
                <button className="ok wp-go" onClick={() => navTo(act.screen, act.focus)}>
                  {act.cta || 'y aller'} →
                </button>
              )}
              {!isActive && (
                <button className="wp-mini-btn" onClick={() => onActivate(mission)}>en faire ma mission active</button>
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
          {mission.status === 'bloquee' && mission.links?.implementation_id && (
            <button className="ok" onClick={() => navTo("validations", {type: "implementation", ids: [mission.links.implementation_id]})}>Reprendre la mission →</button>
          )}
          {mission.status === 'bloquee' && (
            <p className="wp-blocked-note">mission bloquée — la réalisation associée a échoué ou a été interrompue. Consultez les détails dans Missions ; reprenez la mise en œuvre depuis Validations si elle est liée.</p>
          )}
        </div>
      )}
    </div>
  )
}

/* cartouche hero — UNE seule action principale, impossible de se tromper */
function NextActionHero({ project, mission, onValidated }) {
  const [busy, setBusy] = useState(false)
  if (!mission) return null
  const next = mission.next_step
  const act = next && next.action

  async function validateManual() {
    setBusy(true)
    await post(`/api/workplan/missions/${mission.id}/manual-step?project_id=${encodeURIComponent(project)}`, { step_id: next.id })
    setBusy(false)
    if (onValidated) onValidated()
    window.dispatchEvent(new CustomEvent('workplan-changed'))
  }

  return (
    <div className="wp-hero">
      <span className="wp-hero-kicker">votre prochaine action</span>
      <h3>{next ? next.label : mission.title}</h3>
      {act && act.instruction && <p className="wp-hero-instr">{act.instruction}</p>}
      <p className="small dim">mission : {mission.title} — étape {mission.completed_steps + 1} sur {mission.total_steps}</p>
      <div className="wp-hero-actions">
        {act && act.screen && (
          <button className="wp-start" onClick={() => navTo(act.screen, act.focus)}>
            {act.cta || 'commencer'} →
          </button>
        )}
        {next && next.manual && (
          <button className="wp-validate" disabled={busy} onClick={validateManual}>
            {busy ? 'validation…' : '✓ j’ai fait cette étape — la marquer comme vérifiée'}
          </button>
        )}
      </div>
      {next && next.manual && act && act.screen && (
        <p className="small dim wp-hero-hint">allez voir avec le bouton vert, puis revenez cliquer « j'ai fait cette étape » — ou cochez la case dans la mission ci-dessous</p>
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
    <details className="wp-week">
      <summary><h3 style={{ display: 'inline' }}>Vue hebdomadaire</h3> <span className="small dim">— les jours futurs sont prévisionnels</span></summary>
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
    </details>
  )
}

function RoadmapView({ project }) {
  const [data, setData] = useState(null)
  useEffect(() => { get(`/api/projects/${project}/workplan/roadmap`).then(setData).catch(() => {}) }, [project])
  if (!data) return null
  return (
    <details className="wp-roadmap">
      <summary><h3 style={{ display: 'inline' }}>Feuille de route 30 jours</h3> <span className="small dim">— progression du travail, pas du référencement</span></summary>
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
    </details>
  )
}

const BUDGETS = [15, 30, 45, 60]

export default function PlanTravail({ project }) {
  const [plan, setPlan] = useState(null)
  const [wpState, setWpState] = useState(null)
  const [ignoreFor, setIgnoreFor] = useState(null)
  const [ignoreReason, setIgnoreReason] = useState('')
  const [msg, setMsg] = useState(null)
  const [customBudget, setCustomBudget] = useState('')
  const [refreshing, setRefreshing] = useState(false)
  const [refreshInfo, setRefreshInfo] = useState(null)

  const load = () => {
    if (!project) return
    get(`/api/projects/${project}/workplan/today`).then(setPlan).catch(() => {})
    get(`/api/projects/${project}/workplan/state`).then(setWpState).catch(() => {})
  }
  useEffect(load, [project])
  useEffect(() => {
    if (!project) return
    const t = setInterval(load, 10000)
    return () => clearInterval(t)
  }, [project])

  useEffect(() => {
    const runId = refreshInfo?.runId
    if (!runId) return
    let stopped = false
    let timer
    async function check() {
      try {
        const d = await get(`/api/devin/missions/${runId}?project_id=${encodeURIComponent(project)}`)
        if (stopped) return
        const labels = { starting: 'Cycle SEO en démarrage', running: 'Devin analyse le SEO', awaiting_permission: 'Devin attend votre autorisation', completed: 'Cycle SEO terminé — actualisation du plan demandée', failed: 'Cycle SEO échoué', cancelled: 'Cycle SEO annulé', interrupted: 'Cycle SEO interrompu' }
        const status = labels[d.status] || ('État du cycle : ' + d.status)
        setRefreshInfo(p => p?.runId === runId ? { ...p, seo: status + (d.error ? ' : ' + d.error : '') } : p)
        if (['starting', 'running', 'awaiting_permission'].includes(d.status)) {
          timer = setTimeout(check, 5000)
        } else {
          load()
          refreshBanner()
        }
      } catch (e) {
        if (!stopped) {
          setRefreshInfo(p => p?.runId === runId ? { ...p, seo: 'Suivi temporairement indisponible : ' + e.message } : p)
          timer = setTimeout(check, 5000)
        }
      }
    }
    check()
    return () => { stopped = true; clearTimeout(timer) }
  }, [project, refreshInfo?.runId])

  async function refreshMarketing() {
    if (refreshing) return
    setRefreshing(true)
    setRefreshInfo({ seo: 'Vérification…', ads: 'Synchronisation…', runId: null })
    const seo = async () => {
      try {
        const d = await get(`/api/devin/missions?project_id=${encodeURIComponent(project)}`)
        const active = (d.active || []).find(r => r.project_id === project && r.mission_type === 'cycle_complet')
        if (active) {
          setRefreshInfo(p => ({ ...p, seo: 'Cycle SEO déjà en cours', runId: active.run_id }))
          return
        }
        const caps = await get('/api/devin/capabilities')
        if (!caps.cli_found) throw new Error('CLI Devin non détecté')
        const r = await post('/api/devin/missions', { project_id: project, mission_type: 'cycle_complet', mode: 'plan' })
        setRefreshInfo(p => ({ ...p, seo: 'Cycle SEO lancé — résultats en attente', runId: r.run_id }))
      } catch (e) {
        setRefreshInfo(p => ({ ...p, seo: 'Cycle SEO non confirmé : ' + e.message }))
      }
    }
    const ads = async () => {
      try {
        const result = await post(`/api/projects/${project}/ads/sync`, {})
        if (result.status !== 'completed') throw new Error(result.error || 'Collecte non confirmée')
        setRefreshInfo(p => ({ ...p, ads: 'Synchronisation Google Ads terminée' }))
      } catch (e) {
        setRefreshInfo(p => ({ ...p, ads: 'Google Ads non actualisé : ' + e.message }))
      }
    }
    await Promise.all([seo(), ads()])
    load()
    refreshBanner()
    setRefreshing(false)
  }
  if (!plan || !wpState) return <p>chargement du plan…</p>

  async function onIgnore(m) { setIgnoreFor(m) }
  async function confirmIgnore() {
    await post(`/api/workplan/missions/${ignoreFor.id}/ignore?project_id=${encodeURIComponent(project)}`, { reason: ignoreReason })
    setIgnoreFor(null); setIgnoreReason('')
    setMsg('mission ignorée avec justification — elle ne sera pas reproposée')
    load()
  }
  async function onPostpone(m) {
    await post(`/api/workplan/missions/${m.id}/postpone?project_id=${encodeURIComponent(project)}`, {})
    setMsg(`« ${m.title} » reportée à demain — historique conservé`)
    load()
  }
  async function onActivate(m) {
    await put(`/api/projects/${project}/workplan/state`, { active_mission_id: m.id, guided: true })
    refreshBanner()
    setMsg(`« ${m.title} » est maintenant votre mission active — le bandeau vous suit dans tous les onglets`)
    load()
  }
  async function startDay() {
    const target = nextMission
    if (!target) return
    await put(`/api/projects/${project}/workplan/state`, { active_mission_id: target.id, guided: true })
    refreshBanner()
    const act = target.next_step && target.next_step.action
    if (act && act.screen) navTo(act.screen, act.focus)
    load()
  }
  async function setBudget(min) {
    await put(`/api/projects/${project}/workplan/state`, { budget_minutes: min })
    setMsg(`budget quotidien réglé sur ${min} minutes — le plan s'adapte`)
    load()
  }

  const s = plan.stats
  // LA mission prioritaire : active si definie, sinon la premiere non terminee
  const activeId = wpState.active_mission_id
  const notDone = plan.missions.filter(m => m.status !== 'terminee')
  const nextMission = (activeId && notDone.find(m => m.id === activeId)) || notDone[0] || null
  const waiting = notDone.filter(m => m.status === 'attente_validation' && (!nextMission || m.id !== nextMission.id))
  const inProgress = notDone.filter(m => ['en_cours', 'bloquee'].includes(m.status) && (!nextMission || m.id !== nextMission.id))
  const waitingData = notDone.filter(m => m.status === 'attente_donnees')
  const others = notDone.filter(m => ['a_faire', 'reportee'].includes(m.status) && (!nextMission || m.id !== nextMission.id))

  return (
    <div className="wp-page">
      <div className="wp-header">
        <div>
          <h2>Aujourd'hui — mon plan de travail</h2>
          <p className="wp-date-line">
            {plan.weekday} {plan.date} — thème du jour : <strong className="wp-theme">{plan.theme}</strong>
          </p>
        </div>
        <div className="wp-header-actions">
          {nextMission && (
            <button className="wp-start" onClick={startDay}>▶ Commencer ma journée</button>
          )}
          <button className={nextMission ? 'wp-mini-btn' : 'wp-start'} disabled={refreshing}
            onClick={refreshMarketing}>{refreshing ? 'Actualisation…' : 'Actualiser mon plan marketing'}</button>
        </div>
      </div>

      {msg && <p className="flash">{msg}</p>}
      <p className="small dim wp-refresh-note">Le plan se recalcule à partir des recommandations et des preuves enregistrées. L'actualisation lance le cycle SEO en mode analyse et synchronise Google Ads en lecture seule ; aucune publication ni dépense.</p>
      {refreshInfo && <div className="flash" role="status">
        <div>{refreshInfo.seo}</div><div>{refreshInfo.ads}</div>
        {refreshInfo.runId && <button className="link" onClick={() => navTo('pilotage', { type: 'devin_run', ids: [refreshInfo.runId] })}>Suivre Devin en direct →</button>}
        <p className="small dim">Les nouvelles missions apparaissent lorsque les résultats sont enregistrés. Les missions en attente de mesure sont conservées.</p>
      </div>}

      <div className="wp-budget-bar">
        <span className="small dim">mon temps disponible aujourd'hui :</span>
        {BUDGETS.map(b => (
          <button key={b} className={`wp-budget-btn ${plan.budget_minutes === b ? 'active' : ''}`} onClick={() => setBudget(b)}>
            {b} min
          </button>
        ))}
        {![15, 30, 45, 60].includes(plan.budget_minutes) ? (
          <span className="wp-budget-btn active">{plan.budget_minutes} min</span>
        ) : (
          <span className="wp-budget-custom">
            <input type="number" min="5" max="480" value={customBudget} placeholder="autre"
              onChange={e => setCustomBudget(e.target.value)}
              onKeyDown={e => { if (e.key === 'Enter' && +customBudget >= 5) setBudget(+customBudget) }} />
            {customBudget && +customBudget >= 5 && <button className="wp-mini-btn" onClick={() => setBudget(+customBudget)}>ok</button>}
          </span>
        )}
        <span className="small dim wp-budget-note" title="les validations urgentes restent toujours visibles, meme si le budget est depasse">
          plan du jour : ~{s.remaining_minutes} min pour vous
        </span>
      </div>

      {plan.empty ? (
        <div className="wp-empty">
          <h3>aucune action nécessaire aujourd'hui</h3>
          <p className="dim">Le moteur n'a détecté aucune action pertinente — pas de tâches artificielles pour remplir la journée.
          Vous pouvez attendre de nouvelles données, actualiser votre plan marketing ci-dessus ou consulter les <button className="link" onClick={() => navTo('overview')}>résultats</button>.</p>
        </div>
      ) : (
        <>
          <NextActionHero project={project} mission={nextMission} onActivate={onActivate} onValidated={load} />

          {nextMission && (
            <section className="wp-section">
              <h4 className="wp-sec-title">mission active — cochez ici les étapes que vous faites vous-même</h4>
              <MissionCard project={project} mission={nextMission} isActive={true} defaultOpen={true}
                onChanged={load} onIgnore={onIgnore} onPostpone={onPostpone} onActivate={onActivate} />
            </section>
          )}

          {waiting.length > 0 && (
            <section className="wp-section">
              <h4 className="wp-sec-title amber">en attente de votre validation ({waiting.length})</h4>
              {waiting.map(m => <MissionCard project={project} key={m.id} mission={m} isActive={m.id === activeId} defaultOpen={m.id === activeId}
                onChanged={load} onIgnore={onIgnore} onPostpone={onPostpone} onActivate={onActivate} />)}
            </section>
          )}

          {inProgress.length > 0 && (
            <section className="wp-section">
              <h4 className="wp-sec-title">en cours — Devin travaille ou la mission avance ({inProgress.length})</h4>
              {inProgress.map(m => <MissionCard project={project} key={m.id} mission={m} isActive={m.id === activeId} defaultOpen={m.id === activeId}
                onChanged={load} onIgnore={onIgnore} onPostpone={onPostpone} onActivate={onActivate} />)}
            </section>
          )}

          {others.length > 0 && (
            <section className="wp-section">
              <h4 className="wp-sec-title">autres missions prévues aujourd'hui ({others.length})</h4>
              {others.map(m => <MissionCard project={project} key={m.id} mission={m} isActive={m.id === activeId}
                onChanged={load} onIgnore={onIgnore} onPostpone={onPostpone} onActivate={onActivate} />)}
            </section>
          )}

          {waitingData.length > 0 && (
            <section className="wp-section">
              <h4 className="wp-sec-title dim">en attente de résultats — patience ({waitingData.length})</h4>
              {waitingData.map(m => <MissionCard project={project} key={m.id} mission={m} isActive={false}
                onChanged={load} onIgnore={onIgnore} onPostpone={onPostpone} onActivate={onActivate} />)}
            </section>
          )}

          {plan.deferred && plan.deferred.length > 0 && (
            <details className="wp-done-list">
              <summary className="small">file d'attente — au-delà de votre budget du jour ({plan.deferred.length})</summary>
              {plan.deferred.map(m => (
                <div key={m.id} className="wp-day-item st-a_faire">
                  {m.title} <span className="dim">({m.estimated_minutes} min)</span>
                </div>
              ))}
            </details>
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
