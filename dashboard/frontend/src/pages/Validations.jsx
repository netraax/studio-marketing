import { useState, useEffect } from 'react'
import { get, post } from '../api'

const LC_COLORS = {
  en_attente: 'pending', approuvee: 'approved', rejetee: 'rejected', en_cours: 'running',
  modifications_pretes: 'running', tests_valides: 'completed', correction_demandee: 'pending',
  commit_effectue: 'running', push_effectue: 'running', production_confirmee: 'approved',
  mesure_en_cours: 'running', terminee: 'completed', bloquee: 'error', fusionnee: 'cancelled',
}

function RecCard({ r, selected, onSelect, onAction, implActive, missionFocused }) {
  const [openRaw, setOpen] = useState(false)
  const open = openRaw || missionFocused
  const [revise, setRevise] = useState(false)
  const [feedback, setFeedback] = useState('')
  const lc = r.lifecycle || 'en_attente'
  const actionable = ['en_attente', 'approuvee', 'correction_demandee'].includes(lc)

  return (
    <div className={`rec ${selected ? 'rec-selected' : ''}`} data-focus-type="recommendation" data-focus-id={r.id}>
      <div className="rec-head">
        {actionable && (
          <input type="checkbox" checked={selected} onChange={onSelect}
            title="sélectionner pour une mise en œuvre groupée" />
        )}
        <span className={`prio ${r.priority}`}>{r.priority}</span>
        <strong>{r.title}</strong>
        <span className={`badge ${LC_COLORS[lc] || 'pending'}`}>{r.lifecycle_label}</span>
      </div>
      <p className="small dim">
        #{r.id} · {r.action_type} · créée le {(r.created_at || '').slice(0, 10)}
        {r.implementations?.length > 0 && <> · implémentation #{r.implementations[0].implementation_id} ({r.implementations[0].branch})</>}
      </p>

      {missionFocused && <p className="focus-mention">élément concerné par votre mission active</p>}
      {open && (
        <div className="rec-detail">
          <h3>preuves et détail</h3>
          <p className="small detail-text">{r.detail || 'pas de détail'}</p>
          {r.events.length > 0 && (
            <>
              <h3>historique</h3>
              <table className="mini-table">
                <tbody>
                  {r.events.map((e, i) => (
                    <tr key={i}>
                      <td className="mono small">{(e.occurred_at || '').slice(0, 16).replace('T', ' ')}</td>
                      <td className="small">{e.event_type} → {e.status_to}</td>
                      <td className="small dim">{e.evidence}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
        </div>
      )}

      <div className="actions">
        <button className="link" onClick={() => setOpen(!open)}>{open ? 'masquer' : 'détails'}</button>
        {lc === 'en_attente' && (
          <>
            <button className="ok" onClick={() => onAction('validate', r, 'approved')}>approuver</button>
            <button className="ko" onClick={() => onAction('validate', r, 'rejected')}>rejeter</button>
          </>
        )}
        {['approuvee', 'correction_demandee'].includes(lc) && !implActive && (
          <button className="ok" title="lance une mission Devin dans un worktree git isolé — votre copie personnelle n'est pas touchée"
            onClick={() => onAction('implement', r)}>mettre en œuvre</button>
        )}
        {['en_attente', 'approuvee'].includes(lc) && (
          <button onClick={() => setRevise(!revise)}>demander une révision</button>
        )}
        {lc !== 'en_attente' && lc !== 'fusionnee' && !['production_confirmee', 'terminee'].includes(lc) && lc !== 'rejetee' && lc !== 'approuvee' && lc !== 'correction_demandee' && (
          <button className="link" onClick={() => onAction('validate', r, 'pending')}>remettre en attente</button>
        )}
      </div>
      {revise && (
        <div className="revise-box">
          <textarea rows={2} placeholder="que doit corriger ou préciser Devin ?" value={feedback}
            onChange={e => setFeedback(e.target.value)} />
          <button className="ok" onClick={() => { onAction('revise', r, null, feedback); setRevise(false); setFeedback('') }}>
            envoyer la demande de révision
          </button>
        </div>
      )}
    </div>
  )
}

function ImplementationCard({ impl, onRefresh }) {
  const [diff, setDiff] = useState(null)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)
  const [gitMsg, setGitMsg] = useState('')

  async function op(operation, body = {}) {
    setBusy(true); setMsg(null)
    try {
      const r = await post(`/api/implementations/${impl.id}/git/${operation}`, body)
      setMsg(r.note || r.pr_url || 'opération effectuée')
      onRefresh()
    } catch (e) {
      setMsg(`erreur : ${e.detail || e.message}`)
    }
    setBusy(false)
  }

  const st = impl.status
  return (
    <div className="rec impl-card" data-focus-type="implementation" data-focus-id={impl.id}>
      <div className="rec-head">
        <span className={`badge ${LC_COLORS[st] || 'running'}`}>{st.replace(/_/g, ' ')}</span>
        <strong>implémentation #{impl.id}</strong>
        <span className="mono small dim">{impl.branch}</span>
      </div>
      <p className="small dim">
        créée le {(impl.created_at || '').slice(0, 16).replace('T', ' ')} · recommandations : {impl.rec_ids || '—'}
        {impl.commit_hash && <> · commit {impl.commit_hash.slice(0, 8)}</>}
        {impl.pr_url && <> · <a href={impl.pr_url} target="_blank" rel="noreferrer" className="pr-link">{impl.pr_url}</a></>}
      </p>
      {msg && <p className="flash">{msg}</p>}
      <div className="actions">
        <button disabled={busy} onClick={async () => {
          if (diff) { setDiff(null); return }
          const d = await get(`/api/implementations/${impl.id}/diff`).catch(() => null)
          setDiff(d || { diff: '', error: true })
        }}>{diff ? 'masquer le diff' : 'voir le diff git'}</button>

        {st === 'en_cours' && (
          <button className="ok" disabled={busy}
            title="commit UNIQUEMENT dans la branche seo du worktree — votre copie personnelle n'est pas concernée"
            onClick={() => {
              const m = window.prompt('message de commit :', `seo: implémentation #${impl.id}`)
              if (m !== null) op('commit', { message: m })
            }}>autoriser le commit</button>
        )}
        {st === 'commit_effectue' && (
          <button className="ok" disabled={busy}
            title="pousse la branche seo vers GitHub — ne déclenche normalement aucun déploiement (branche non principale)"
            onClick={() => op('push')}>autoriser le push</button>
        )}
        {st === 'push_effectue' && (
          <button disabled={busy} title="crée la pull request — la fusion reste votre décision et peut déclencher le déploiement"
            onClick={() => op('create-pr')}>créer la pull request</button>
        )}
        {['push_effectue', 'commit_effectue'].includes(st) && (
          <button className="ok" disabled={busy}
            title="confirme que les modifications sont réellement en production — active la mesure avant/après"
            onClick={() => {
              if (window.confirm('Confirmez-vous que ces modifications sont réellement déployées en production ?')) {
                post(`/api/implementations/${impl.id}/confirm-production`, {}).then(() => onRefresh())
              }
            }}>confirmer la mise en production</button>
        )}
      
        <div className="impl-pr-row">
          {impl.status === 'push_effectue' && (
            <button className="ok" onClick={async () => {
              const r = await post(`/api/implementations/${impl.id}/pr/create`, {})
              if (r.ok) { alert('pull request créée : ' + r.url); onRefresh() } else alert('échec : ' + (r.error || '?'))
            }}>créer la pull request</button>
          )}
          <button className="wp-mini-btn" onClick={async () => {
            const r = await get(`/api/implementations/${impl.id}/pr/status`)
            if (!r.exists) alert('aucune pull request pour cette branche')
            else alert(`PR #${r.number} — ${r.state}${r.merged ? ' (fusionnée)' : ''}
conflits : ${r.mergeable === false ? 'OUI' : 'non'}
contrôles : ${(r.checks || []).map(c => c.name + '=' + (c.conclusion || c.status)).join(', ') || 'aucun'}`)
          }}>statut PR</button>
          <button className="wp-mini-btn" onClick={async () => {
            const r = await get(`/api/implementations/${impl.id}/production-check`)
            const lines = (r.results || []).map(x => x.explanation + (x.fix_verified === true ? ' — VÉRIFIÉ ✓' : x.fix_verified === false ? ' — PAS ENCORE EN LIGNE' : ''))
            alert(lines.join(String.fromCharCode(10)) || 'aucun résultat')
          }}>vérifier en production</button>
          {impl.pr_number && (
            <button className="ko" onClick={async () => {
              if (!window.confirm('FUSION RÉELLE dans master sur GitHub — irréversible. Confirmez-vous ?')) return
              const r = await post(`/api/implementations/${impl.id}/pr/merge`, { confirm: true })
              alert(r.ok ? 'fusion effectuée dans master ✓' : 'échec fusion : ' + (r.error || '?'))
              onRefresh()
            }}>autoriser la fusion dans master</button>
          )}
        </div>
      </div>
      {diff && (
        <pre className="diff-view">{diff.diff || '(aucune modification non commitée dans le worktree)'}</pre>
      )}
    </div>
  )
}

export default function Validations({ project, focus, clearFocus }) {
  const [data, setData] = useState(null)
  const [impls, setImpls] = useState([])
  const [msg, setMsg] = useState(null)
  const [selected, setSelected] = useState([])
  const [filter, setFilter] = useState('tous')
  const [implCfg, setImplCfg] = useState({ model: '', thought: '' })
  const [caps, setCaps] = useState(null)

  const load = () => {
    if (!project) return
    get(`/api/projects/${project}/recommendations`).then(setData).catch(() => setData(null))
    get(`/api/implementations?project_id=${project}`).then(d => setImpls(d.implementations || [])).catch(() => {})
    get(`/api/devin/capabilities`).then(setCaps).catch(() => {})
  }
  useEffect(() => { load() }, [project])
  if (!data) return <p>chargement…</p>

  async function handle(action, r, decision, feedback) {
    if (action === 'validate') {
      await post(`/api/recommendations/${r.id}/validate`, { decision })
      setMsg(`recommandation #${r.id} → ${decision}`)
    } else if (action === 'revise') {
      await post(`/api/recommendations/${r.id}/request-revision`, { feedback })
      setMsg(`révision demandée pour #${r.id} — feedback enregistré`)
    } else if (action === 'implement') {
      const res = await post(`/api/projects/${project}/implementations`, {
        recommendation_ids: [r.id], model: implCfg.model || null, thought: implCfg.thought || null })
      setMsg(`implémentation #${res.implementation_id} lancée — mission Devin en cours dans le worktree isolé (${res.branch}). Suivez-la dans Pilotage Devin.`)
    }
    load()
  }

  async function implementGroup() {
    const res = await post(`/api/projects/${project}/implementations`, {
      recommendation_ids: selected, model: implCfg.model || null, thought: implCfg.thought || null })
    setMsg(`implémentation groupée #${res.implementation_id} lancée (${selected.length} recommandations, branche ${res.branch})`)
    setSelected([])
    load()
  }

  const active = data.recommendations.filter(r => !['fusionnee', 'rejetee', 'terminee'].includes(r.lifecycle || 'en_attente'))
  const archived = data.recommendations.filter(r => ['fusionnee', 'rejetee', 'terminee'].includes(r.lifecycle || 'en_attente'))
  const focusIds = focus && focus.type === 'recommendation' ? new Set((focus.ids || []).map(Number)) : null
  const implFocusIds = focus && focus.type === 'implementation' ? new Set((focus.ids || []).map(Number)) : null
const filteredAll = filter === 'tous' ? active : active.filter(r => (r.lifecycle || 'en_attente') === filter)
  const filtered = focusIds ? filteredAll.filter(r => focusIds.has(r.id)) : filteredAll
  const implActiveIds = new Set(impls.filter(i => !['production_confirmee', 'bloquee'].includes(i.status))
    .flatMap(i => (i.rec_ids || '').split(',').map(Number)))

  return (
    <div className="validations-page">
      <h2>Validations — contrôle humain</h2>
      <p className="note">
        Approuver ne publie rien. « Mettre en œuvre » lance Devin dans un <em>worktree git isolé</em> —
        votre copie personnelle et ses modifications ne sont jamais touchées. Commit, push et publication
        restent des autorisations séparées.
      </p>
      {msg && <p className="flash">{msg}</p>}

      {selected.length > 0 && (
        <div className="group-bar">
          <span>{selected.length} recommandation{selected.length > 1 ? 's' : ''} sélectionnée{selected.length > 1 ? 's' : ''}</span>
          <button className="ok" onClick={implementGroup}>mettre en œuvre en une seule mission</button>
          <button className="link" onClick={() => setSelected([])}>désélectionner</button>
        </div>
      )}

      {caps?.models?.length > 0 && (
        <div className="impl-cfg">
          <span className="small dim" title="les missions simples (correction ciblée, meta, titre) consomment moins avec un modèle rapide ; les tâches d'architecture ou multi-fichiers gardent le modèle par défaut">moteur des mises en œuvre :</span>
          <select value={implCfg.model} onChange={e => setImplCfg({ ...implCfg, model: e.target.value })}>
            <option value="">modèle par défaut (recommandé)</option>
            {caps.models.map(m => <option key={m} value={m}>{m}</option>)}
          </select>
          <select value={implCfg.thought} onChange={e => setImplCfg({ ...implCfg, thought: e.target.value })}>
            <option value="">réflexion par défaut</option>
            {(caps.thought_levels || []).map(t => <option key={t} value={t}>{t}</option>)}
          </select>
          <span className="small dim">économie : modèle rapide + réflexion faible pour les corrections simples uniquement</span>
        </div>
      )}
      <div className="table-tools">
        <div className="filters">
          {[['tous', 'toutes'], ['en_attente', 'en attente'], ['approuvee', 'approuvées'],
            ['en_cours', 'en cours'], ['correction_demandee', 'corrections'], ['production_confirmee', 'en production']].map(([v, l]) => (
            <button key={v} className={`filterbtn ${filter === v ? 'active' : ''}`} onClick={() => setFilter(v)}>{l}</button>
          ))}
        </div>
        <span className="small dim">{filtered.length} affichée{filtered.length > 1 ? 's' : ''} · {active.length} active{active.length > 1 ? 's' : ''}</span>
      </div>

      {(focusIds || implFocusIds) && (
        <div className="focus-mode-bar">
          mode concentration — seuls les éléments de votre mission sont affichés
          <button className="link" onClick={clearFocus}>afficher tous les éléments</button>
        </div>
      )}
      {filtered.map(r => (
        <RecCard key={r.id} missionFocused={focusIds && focusIds.has(r.id)} r={r}
          selected={selected.includes(r.id)}
          implActive={implActiveIds.has(r.id)}
          onSelect={() => setSelected(selected.includes(r.id) ? selected.filter(x => x !== r.id) : [...selected, r.id])}
          onAction={handle} />
      ))}

      {impls.length > 0 && (
        <>
          <h3>Réalisations — suivi des implémentations</h3>
          {impls.map(i => <ImplementationCard key={i.id} impl={i} onRefresh={load} />)}
        </>
      )}

      {archived.length > 0 && (
        <details className="archived">
          <summary className="small dim">archives ({archived.length} rejetées/fusionnées/terminées)</summary>
          {archived.map(r => (
            <div className="rec done" key={r.id}>
              <span className={`badge ${LC_COLORS[r.lifecycle] || 'cancelled'}`}>{r.lifecycle_label}</span> {r.title}
            </div>
          ))}
        </details>
      )}
    </div>
  )
}
