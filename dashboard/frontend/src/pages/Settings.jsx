import { useState, useEffect } from 'react'
import { get, post } from '../api'

const BASE = 'http://127.0.0.1:8765'

async function put(path, body) {
  const res = await fetch(`${BASE}${path}`, {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  if (!res.ok) throw new Error(`${res.status}`)
  return res.json()
}

function Field({ label, value, onChange, hint, wide }) {
  return (
    <label className={`set-field ${wide ? 'wide' : ''}`}>
      <span>{label}</span>
      <input value={value} onChange={e => onChange(e.target.value)} />
      {hint && <em className="small dim">{hint}</em>}
    </label>
  )
}

export default function Settings({ project }) {
  const [cfg, setCfg] = useState(null)
  const [verif, setVerif] = useState(null)
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)

  const load = () => {
    if (!project) return
    get(`/api/projects/${project}/settings`).then(d => setCfg(d.config)).catch(() => setCfg(null))
  }
  useEffect(() => { load(); setVerif(null) }, [project])

  if (!cfg) return <p>chargement…</p>

  const src = cfg.source || {}
  const biz = cfg.business || {}

  const setSrc = (k, v) => setCfg({ ...cfg, source: { ...src, [k]: v } })
  const setBiz = (k, v) => setCfg({ ...cfg, business: { ...biz, [k]: v } })

  async function save() {
    setBusy(true)
    try {
      await put(`/api/projects/${project}/settings`, {
        name: cfg.name, site_url: cfg.site_url, gsc_property: cfg.gsc_property,
        local_path: src.local_path, github_repo: src.github_repo,
        main_branch: src.main_branch, deploy_system: src.deploy_system,
        competitors: biz.competitors || [], objectives: biz.objectives || [],
        ads_customer_id: cfg.google_ads?.customer_id || '',
        planner_customer_id: cfg.keyword_discovery?.customer_id || '',
      })
      setMsg('paramètres enregistrés')
    } catch (e) { setMsg(`erreur : ${e.message}`) }
    setBusy(false)
  }

  async function verify() {
    setBusy(true); setVerif(null)
    const v = await post(`/api/projects/${project}/settings/verify`, {})
    setVerif(v); setBusy(false)
  }

  return (
    <div className="settings-page">
      <h2>Paramètres du projet — {cfg.name}</h2>
      <p className="note">
        Liaison avec le véritable projet source. Le studio et le projet restent indépendants :
        Devin intervient dans le projet source uniquement lors de missions validées, sur branche dédiée.
      </p>
      {msg && <p className="flash">{msg}</p>}

      <div className="set-grid">
        <div className="set-card">
          <h3>Identité</h3>
          <Field label="Nom du projet" value={cfg.name} onChange={v => setCfg({ ...cfg, name: v })} />
          <Field label="Site en production" value={cfg.site_url} onChange={v => setCfg({ ...cfg, site_url: v })} />
          <Field label="Propriété Google Search Console" value={cfg.gsc_property}
            onChange={v => setCfg({ ...cfg, gsc_property: v })} hint="ex : sc-domain:vintalyze.fr" />
        </div>

        <div className="set-card">
          <h3>Projet source</h3>
          <Field label="Chemin local du projet source" value={src.local_path || ''} wide
            onChange={v => setSrc('local_path', v)} hint="dossier du dépôt git cloné sur cette machine" />
          <Field label="Dépôt GitHub" value={src.github_repo || ''} onChange={v => setSrc('github_repo', v)} />
          <div className="set-row">
            <Field label="Branche principale" value={src.main_branch || ''} onChange={v => setSrc('main_branch', v)} />
            <Field label="Déploiement" value={src.deploy_system || ''} onChange={v => setSrc('deploy_system', v)}
              hint="vercel, railway, autre…" />
          </div>
        </div>

        <div className="set-card">
          <h3>Comptes Google</h3>
          <Field label="Compte Google Ads (Customer ID)" value={cfg.google_ads?.customer_id || ''}
            onChange={v => setCfg({ ...cfg, google_ads: { ...cfg.google_ads, customer_id: v } })}
            hint="10 chiffres, compte dédié au site ; ne change pas les droits de diffusion" />
          <Field label="Compte Keyword Planner (facultatif)" value={cfg.keyword_discovery?.customer_id || ''}
            onChange={v => setCfg({ ...cfg, keyword_discovery: { ...cfg.keyword_discovery, customer_id: v } })}
            hint="Lecture SEO uniquement ; vide = compte Ads explicitement lié à ce site" />
        </div>
        <div className="set-card">
          <h3>SEO & business</h3>
          <Field label="Concurrents principaux" wide value={(biz.competitors || []).join(', ')}
            onChange={v => setBiz('competitors', v.split(',').map(s => s.trim()).filter(Boolean))}
            hint="séparés par des virgules" />
          <Field label="Objectifs SEO et commerciaux" wide value={(biz.objectives || []).join(' | ')}
            onChange={v => setBiz('objectives', v.split('|').map(s => s.trim()).filter(Boolean))}
            hint="séparés par des barres verticales |" />
        </div>
      </div>

      <div className="actions" style={{ marginTop: 16 }}>
        <button className="ok big" onClick={save} disabled={busy}>enregistrer</button>
        <button className="big" onClick={verify} disabled={busy}>vérifier l'accès réel au projet source</button>
      </div>

      {verif && (
        <div className={`gbox ${verif.ok ? 'gbox-action' : 'gbox-manual'} verif-box`}>
          <strong>{verif.ok ? 'accès vérifié réellement' : 'problème d\'accès'}</strong>
          <div>
            <table className="mini-table">
              <tbody>
                {verif.checks && Object.entries({
                  'chemin existe': verif.checks.path_exists,
                  'dépôt git': verif.checks.is_git_repo,
                  'branche principale présente': verif.checks.main_branch_exists,
                  'dépôt distant correspond': verif.checks.remote_matches_config,
                }).map(([k, v]) => (
                  <tr key={k}><td className="small">{k}</td>
                    <td><span className={`badge ${v ? 'completed' : 'error'}`}>{v ? 'ok' : 'échec'}</span></td></tr>
                ))}
                {verif.checks?.remote_url && <tr><td className="small">remote</td><td className="mono small">{verif.checks.remote_url}</td></tr>}
                {verif.checks?.current_branch && <tr><td className="small">branche courante</td><td className="mono small">{verif.checks.current_branch}</td></tr>}
              </tbody>
            </table>
            {verif.warning && <p className="small" style={{ color: 'var(--amber)' }}>⚠ {verif.warning}</p>}
            {verif.error && <p className="small" style={{ color: 'var(--red)' }}>{verif.error}</p>}
          </div>
        </div>
      )}
    </div>
  )
}
