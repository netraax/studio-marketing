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
import MissionBanner from './components/MissionBanner'
import AdsPreview from './pages/AdsPreview'
import { previewEnabled } from './pages/adsPreviewChecks.mjs'

const ADS_PREVIEW = previewEnabled(import.meta.env)

const NAV = [
  ['overview', 'Vue d\'ensemble'],
  ['plan', 'Mon plan de travail'],
  ['keywords', 'Mots-clés'],
  ['pages', 'Pages'],
  ['opportunities', 'Opportunités'],
  ['validations', 'Validations'],
  ['missions', 'Missions'],
  ['pilotage', 'Pilotage Devin'],
  ['articles', 'Articles'],
  ...(ADS_PREVIEW ? [['ads', 'Publicité (aperçu)']] : []),
  ['guide', 'Guide d\'utilisation'],
  ['settings', 'Paramètres'],
]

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
  const [screen, setScreen] = useState('overview')
  const [focus, setFocus] = useState(null)
  const [projects, setProjects] = useState([])
  const [project, setProject] = useState(null)
  const [error, setError] = useState(null)
  const [ts, setTs] = useState(null)

  useEffect(() => {
    get('/api/projects')
      .then(d => {
        setProjects(d.projects)
        if (d.projects.length) setProject(d.projects[0].project_id)
      })
      .catch(e => setError(`backend inaccessible: ${e.message}`))
    get('/api/projects/vintalyze/timeseries')
      .then(d => d.series.length && setTs(d.series[d.series.length - 1].date))
      .catch(() => {})
    // navigation interne — accepte 'ecran' ou { screen, focus }
    const onNav = e => {
      if (!e.detail) return
      if (typeof e.detail === 'string') {
        if (e.detail === 'ads' && !ADS_PREVIEW) return
        setScreen(e.detail)
        setFocus(null)
      } else {
        if (e.detail.screen === 'ads' && !ADS_PREVIEW) return
        setScreen(e.detail.screen)
        setFocus(e.detail.focus || null)
      }
    }
    window.addEventListener('nav', onNav)
    return () => window.removeEventListener('nav', onNav)
  }, [])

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
    ...(ADS_PREVIEW ? { ads: <AdsPreview key={project} project={project} projectName={selectedProject?.name} siteUrl={selectedProject?.site_url} /> } : {}),
    pilotage: <Pilotage {...props} />,
    guide: <Guide />,
    settings: <Settings {...props} />,
  }

  return (
    <div className="shell">
      <aside>
        <h1>Marketing Studio</h1>
        <div className="project-picker">
          <label>Projet</label>
          <select value={project || ''} onChange={e => setProject(e.target.value)}>
            {projects.map(p => <option key={p.project_id} value={p.project_id}>{p.name}</option>)}
          </select>
        </div>
        <nav>
          {NAV.map(([key, label]) => (
            <button key={key} className={screen === key ? 'active' : ''}
              onClick={() => { setScreen(key); clearFocus() }}>{label}</button>
          ))}
        </nav>
        <footer>
          données réelles GSC<br />aucune statistique fictive
          {ts && <div className="freshness">données jusqu'au {ts}</div>}
        </footer>
      </aside>
      <main>
        {project && <MissionBanner project={project} screen={screen} />}
        {project ? (
          <ScreenErrorBoundary screenKey={screen}>{screens[screen]}</ScreenErrorBoundary>
        ) : <p>chargement…</p>}
      </main>
    </div>
  )
}
