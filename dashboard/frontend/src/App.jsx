import './App.css'
import { useState, useEffect, useCallback } from 'react'
import { get } from './api'
import Overview from './pages/Overview'
import PlanTravail from './pages/PlanTravail'
import Keywords from './pages/Keywords'
import Pages from './pages/Pages'
import Missions from './pages/Missions'
import Opportunities from './pages/Opportunities'
import Validations from './pages/Validations'
import Articles from './pages/Articles'
import Pilotage from './pages/Pilotage'
import Guide from './pages/Guide'
import Settings from './pages/Settings'
import AdsDashboard from './pages/AdsDashboard'
import Influencers from './pages/Influencers'
import InfluencerMail from './pages/InfluencerMail'

const NAV = [
  { label: 'Aujourd’hui', home: 'plan', pages: [['plan', 'Mes missions'], ['overview', 'Résultats']] },
  { label: 'SEO', home: 'keywords', pages: [['keywords', 'Mots-clés'], ['pages', 'Pages'], ['opportunities', 'Opportunités']] },
  { label: 'Publicité', home: 'ads', pages: [['ads', 'Publicité']] },
  { label: 'Influenceurs', home: 'influencers', pages: [['influencers', 'Dashboard Influenceurs'], ['influencer-mail', 'Messagerie']] },
  { label: 'Articles', home: 'articles', pages: [['articles', 'Articles']] },
  { label: 'Devin', home: 'missions', pages: [['missions', 'Suivi et historique'], ['validations', 'À valider / reprendre'], ['pilotage', 'Lancer et suivre en direct']] },
]
const SECONDARY = [['settings', 'Paramètres'], ['guide', 'Aide']]
const isActiveRun = r => ['starting', 'running', 'awaiting_permission'].includes(r.status)

import { Component } from 'react'

class ScreenErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { error: null }
  }
  static getDerivedStateFromError(error) { return { error } }
  componentDidUpdate(prev) {
    if (prev.screenKey !== this.props.screenKey && this.state.error) this.setState({ error: null })
  }
  render() {
    if (this.state.error) {
      return (
        <div className="screen-error">
          <h3>Cet écran a rencontré une erreur</h3>
          <p className="small dim">{String(this.state.error.message || this.state.error)}</p>
          <p className="small dim">Les autres onglets restent utilisables — changez d'écran dans le menu pour continuer.</p>
          <button onClick={() => this.setState({ error: null })}>réessayer</button>
        </div>
      )
    }
    return this.props.children
  }
}

/* navigation contextuelle — utilisable depuis n'importe quel ecran :
   navTo('validations', { type: 'recommendation', ids: [8] }) */
export function navTo(screen, focus = null) {
  window.dispatchEvent(new CustomEvent('nav', { detail: focus ? { screen, focus } : screen }))
}

export default function App() {
  const [screen, setScreen] = useState('plan')
  const [focus, setFocus] = useState(null)
  const [projects, setProjects] = useState([])
  const [project, setProject] = useState(null)
  const [error, setError] = useState(null)
  const [ts, setTs] = useState(null)
  const [guidance, setGuidance] = useState(null)
  const [runs, setRuns] = useState(null)

  useEffect(() => {
    get('/api/projects')
      .then(d => {
        setProjects(d.projects)
        if (d.projects.length) setProject(d.projects[0].project_id)
      })
      .catch(e => setError(`backend inaccessible: ${e.message}`))
    // navigation interne — accepte 'ecran' ou { screen, focus }
    const onNav = e => {
      if (!e.detail) return
      if (typeof e.detail === 'string') {
        setScreen(e.detail)
        setFocus(null)
      } else {
        setScreen(e.detail.screen)
        setFocus(e.detail.focus || null)
      }
    }
    window.addEventListener('nav', onNav)
    return () => window.removeEventListener('nav', onNav)
  }, [])

  useEffect(() => {
    setGuidance(null)
    setRuns(null)
    setTs(null)
    if (!project) return
    let stopped = false
    const refresh = () => {
      get(`/api/projects/${encodeURIComponent(project)}/timeseries`)
        .then(d => { if (!stopped) setTs(d.series?.length ? { project, date: d.series[d.series.length - 1].date } : null) })
        .catch(() => { if (!stopped) setTs(null) })
      get(`/api/projects/${project}/workplan/state`)
        .then(d => { if (!stopped) setGuidance(d) })
        .catch(() => { if (!stopped) setGuidance(null) })
      get(`/api/devin/missions?project_id=${encodeURIComponent(project)}`)
        .then(d => { if (!stopped) setRuns((d.active || []).filter(r => r.project_id === project && isActiveRun(r))) })
        .catch(() => { if (!stopped) setRuns(null) })
    }
    refresh()
    const timer = setInterval(refresh, 5000)
    window.addEventListener('workplan-changed', refresh)
    return () => { stopped = true; clearInterval(timer); window.removeEventListener('workplan-changed', refresh) }
  }, [project])

  // mise en evidence de l'element concerne apres rendu de l'ecran cible
  useEffect(() => {
    if (!focus || !focus.ids || !focus.ids.length) return
    const timer = setTimeout(() => {
      document.querySelectorAll('.focus-ring').forEach(el => el.classList.remove('focus-ring'))
      for (const id of focus.ids) {
        const el = document.querySelector(`[data-focus-type="${focus.type}"][data-focus-id="${id}"]`)
        if (el) {
          el.classList.add('focus-ring')
          el.scrollIntoView({ behavior: 'smooth', block: 'center' })
          // deplie automatiquement les details fermes de la carte
          el.querySelectorAll('details:not([open])').forEach(d => { d.open = true })
          if (el.tagName === 'DETAILS') el.open = true
          break
        }
      }
    }, 350)
    return () => clearTimeout(timer)
  }, [screen, focus])

  const clearFocus = useCallback(() => {
    setFocus(null)
    document.querySelectorAll('.focus-ring').forEach(el => el.classList.remove('focus-ring'))
  }, [])

  if (error) return <div className="fatal">
    <h2>Backend inaccessible</h2><p>{error}</p>
    <p>Lancer : <code>.venv/Scripts/python.exe -m uvicorn dashboard.backend.app:app --port 8765</code></p>
  </div>

  const go = key => { setScreen(key); clearFocus() }
  const mission = guidance?.active_mission
  const nextScreen = mission?.next_step?.action?.screen
  const needsPermission = runs?.some(r => r.status === 'awaiting_permission')
  const target = mission?.status === 'bloquee' && mission?.links?.implementation_id ? 'validations'
    : ['en_cours', 'attente_donnees', 'terminee', 'ignoree', 'echouee'].includes(mission?.status) ? null : nextScreen
  const alertFor = keys => {
    if ((target && keys.includes(target)) || (needsPermission && keys.includes('pilotage')))
      return <span className="studio-nav-indicator attention" title="Votre intervention est attendue" aria-label="Votre intervention est attendue">!</span>
    if (keys.includes('pilotage') && runs?.length)
      return <span className="studio-nav-indicator running" title="Devin travaille" aria-label="Devin travaille">●</span>
    return null
  }
  const props = { project, focus, clearFocus }
  const selectedProject = projects.find(p => p.project_id === project)
  const screens = {
    overview: <Overview {...props} />,
    plan: <PlanTravail {...props} />,
    keywords: <Keywords {...props} />,
    pages: <Pages {...props} />,
    opportunities: <Opportunities {...props} />,
    validations: <Validations {...props} />,
    missions: <Missions {...props} />,
    articles: <Articles {...props} />,
    ads: <AdsDashboard key={project} project={project} projectName={selectedProject?.name} siteUrl={selectedProject?.site_url} />,
    influencers: <Influencers {...props} />,
    'influencer-mail': <InfluencerMail {...props} />,
    pilotage: <Pilotage {...props} />,
    guide: <Guide />,
    settings: <Settings {...props} />,
  }

  return (
    <div className="shell">
      <aside className="app-sidebar">
        <h1>Marketing Studio</h1>
        <div className="project-picker">
          <label>Projet</label>
          <select value={project || ''} onChange={e => { setGuidance(null); setRuns(null); setTs(null); clearFocus(); setProject(e.target.value) }}>
            {projects.map(p => <option key={p.project_id} value={p.project_id}>{p.name}</option>)}
          </select>
        </div>
        <nav>
          {NAV.map(group => {
            const keys = group.pages.map(([key]) => key)
            const active = keys.includes(screen)
            return <div className="studio-nav-group" key={group.home}>
              <button className={`studio-nav-main ${active ? 'active' : ''}`}
                aria-current={active ? 'location' : undefined} onClick={() => go(group.home)}>
                <span>{group.label}</span>{alertFor(keys)}
              </button>
              {active && group.pages.length > 1 && <div className="studio-nav-sub">
                {group.pages.map(([key, label]) => <button key={key} className={screen === key ? 'active' : ''}
                  aria-current={screen === key ? 'page' : undefined} onClick={() => go(key)}>
                  <span>{label}</span>{alertFor([key])}
                </button>)}
              </div>}
            </div>
          })}
          <div className="studio-nav-secondary">
            {SECONDARY.map(([key, label]) => <button key={key} className={screen === key ? 'active' : ''}
              aria-current={screen === key ? 'page' : undefined} onClick={() => go(key)}>{label}</button>)}
          </div>
        </nav>
        <footer>
          données réelles GSC<br />aucune statistique fictive
          {ts?.project === project && <div className="freshness">données jusqu'au {ts.date}</div>}
        </footer>
      </aside>
      <main>
        {project ? (
          <ScreenErrorBoundary key={"screen-" + project} screenKey={screen}>{screens[screen]}</ScreenErrorBoundary>
        ) : <p>chargement…</p>}
      </main>
    </div>
  )
}
