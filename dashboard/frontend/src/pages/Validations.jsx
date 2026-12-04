import { useState, useEffect, useCallback } from 'react'
import { get, post } from '../api'

const LC_COLORS = {
  en_attente: 'pending', approuvee: 'approved', rejetee: 'rejected', en_cours: 'running',
  modifications_pretes: 'running', tests_valides: 'completed', correction_demandee: 'pending',
  commit_effectue: 'running', push_effectue: 'running', production_confirmee: 'approved',
  mesure_en_cours: 'running', terminee: 'completed', bloquee: 'error', fusionnee: 'cancelled',
  sans_modification: 'cancelled',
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


/* panneau Pull Request visuel — remplace les alertes : statut, controles, conflits,
   fusion avec confirmation en ligne, verification production typee */
function BranchIdentity({ impl }) {
  const repo = impl.target_repo || ''
  const base = impl.base_branch || '—'
  return (
    <div className="branch-identity" title="projet · dépôt · branche de travail → branche principale">
      <span className="bi-chip bi-project">{impl.project_id}</span>
      {repo && <span className="bi-chip bi-repo">{repo}</span>}
      <span className="bi-chip bi-branch">{impl.branch}</span>
      <span className="bi-arrow">→</span>
      <span className="bi-chip bi-base">{base}</span>
    </div>
  )
}

function MergeAnimation({ impl }) {
  const base = impl.base_branch || 'main'
  const seo = impl.branch || 'seo'
  return (
    <div className="merge-anim" role="img" aria-label={`fusion de ${seo} dans ${base}`}>
      <svg viewBox="0 0 640 120" className="merge-svg">
        <path d="M20 40 H620" className="merge-line merge-main-line" />
        <path d="M20 95 H300 C360 95 360 40 420 40 H620" className="merge-line merge-seo-line" />
        <circle r="7" className="merge-dot merge-dot-main">
          <animateMotion dur="2.6s" repeatCount="indefinite" path="M20 40 H620" />
        </circle>
        <circle r="6" className="merge-dot merge-dot-seo">
          <animateMotion dur="2.6s" repeatCount="indefinite" path="M20 95 H300 C360 95 360 40 420 40 H620" />
        </circle>
        <circle cx="420" cy="40" r="9" className="merge-node" />
      </svg>
      <div className="merge-labels">
        <span className="merge-done-text">✓ {seo} fusionnée dans {base}</span>
      </div>
    </div>
  )
}

function PrPanel({ impl, onRefresh }) {
  const [pr, setPr] = useState(null)
  const [prod, setProd] = useState(null)
  const [busy, setBusy] = useState('')
  const [confirmMerge, setConfirmMerge] = useState(false)
  const [msg, setMsg] = useState(null)

  async function repairConflicts() {
    if (!window.confirm("Lancer une mission Devin de reparation des conflits ? Devin fusionnera la branche principale dans la branche de travail et resoudra les conflits. La resolution restera non commitée : vous relirez le diff puis autoriserez le commit.")) return
    setBusy('repair'); setMsg(null)
    const r = await post(`/api/implementations/${impl.id}/repair-conflicts`, {}).catch(e => ({ error: e.message }))
    if (r.ok) setMsg({ ok: true, text: r.note || 'mission de reparation lancee' })
    else setMsg({ ok: false, text: 'reparation impossible : ' + (r.error || 'erreur inconnue') })
    setBusy('')
    onRefresh()
  }

  const refreshStatus = useCallback(async () => {
    setBusy('status')
    const r = await get(`/api/implementations/${impl.id}/pr/status`).catch(e => ({ error: e.message }))
    setPr(r)
    if (!r.error) {
      setMsg(m => {
        if (!m || m.ok || !m.text.startsWith('échec fusion')) return m
        if (r.checks_state === 'success' && r.mergeable === true) {
          return { ok: true, text: 'contrôles confirmés — vous pouvez réessayer la fusion' }
        }
        if (r.checks_state === 'pending') {
          return { ok: false, text: 'contrôles encore en cours — actualisation automatique toutes les 15 secondes' }
        }
        if (r.checks_state === 'failure') {
          return { ok: false, text: 'un contrôle a échoué — la fusion reste bloquée' }
        }
        return null
      })
    }
    setBusy('')
  }, [impl.id])
  useEffect(() => { if (impl.pr_number) refreshStatus() }, [impl.pr_number, refreshStatus])
  useEffect(() => {
    if (!pr?.exists || pr.merged || pr.state !== 'open' || pr.checks_state !== 'pending') return undefined
    const timer = window.setTimeout(refreshStatus, 15000)
    return () => window.clearTimeout(timer)
  }, [pr, refreshStatus])

  async function createPr() {
    setBusy('create'); setMsg(null)
    const r = await post(`/api/implementations/${impl.id}/pr/create`, {}).catch(e => ({ error: e.message }))
    if (r.ok) {
      let text = `pull request #${r.number} créée — elle propose vos modifications, rien n'est fusionné`
      if (r.warning) text += ' — attention : ' + r.warning
      setMsg({ ok: true, text }); refreshStatus(); onRefresh()
    }
    else setMsg({ ok: false, text: 'échec création : ' + (r.error || 'erreur inconnue') })
    setBusy('')
  }

  async function checkProd() {
    setBusy('prod')
    const r = await get(`/api/implementations/${impl.id}/production-check`).catch(e => ({ error: e.message }))
    setProd(r)
    setBusy('')
  }

  async function doMerge() {
    setBusy('merge')
    const r = await post(`/api/implementations/${impl.id}/pr/merge`, { confirm: true }).catch(e => ({ error: e.message }))
    if (r.ok) { setMsg({ ok: true, text: 'fusion effectuée dans la branche principale — le déploiement démarre, ce n’est PAS encore en ligne' }); setConfirmMerge(false); refreshStatus(); onRefresh() }
    else setMsg({ ok: false, text: 'échec fusion : ' + (r.error || '?') })
    setBusy('')
  }

  const merged = pr && pr.merged
  return (
    <div className="pr-panel">
      {merged && !['production_confirmee', 'fusionnee', 'terminee'].includes(impl.status) && <MergeAnimation impl={impl} />}
      {msg && <p className={msg.ok ? 'pr-msg ok' : 'pr-msg ko'}>{msg.text}</p>}

      <div className="pr-actions">
        {impl.status === 'push_effectue' && !impl.pr_number && (
          <button className="ok" disabled={busy} onClick={createPr}>
            {busy === 'create' ? 'création…' : 'créer la pull request'}
          </button>
        )}
        {!merged && (impl.pr_number || (pr && pr.exists)) && (
          <button className="wp-mini-btn" disabled={busy} onClick={refreshStatus}>
            {busy === 'status' ? 'vérification…' : 'actualiser le statut PR'}
          </button>
        )}
        <button className="wp-mini-btn" disabled={busy} onClick={checkProd}>
          {busy === 'prod' ? 'vérification…' : 'vérifier en production'}
        </button>
      </div>

      {pr && pr.exists && (
        <div className="pr-status">
          <div className="pr-line">
            <span className={`badge ${merged ? 'completed' : pr.state === 'open' ? 'running' : 'cancelled'}`}>
              PR #{pr.number} — {merged ? 'fusionnée dans la branche principale' : pr.state}
            </span>
            {pr.mergeable === false && !merged && <span className="badge error">conflits détectés</span>}
            {pr.mergeable === true && !merged && <span className="badge completed">aucun conflit</span>}
            <a href={pr.url} target="_blank" rel="noreferrer" className="link small">voir sur GitHub</a>
          </div>
          {pr.mergeable === false && !merged && pr.state === 'open' && (
            <div className="conflict-repair-box">
              <strong>la branche principale a divergé — la PR ne peut pas fusionner.</strong>
              <span className="small dim">Devin peut fusionner la branche principale dans la branche de travail et résoudre les conflits en préservant les deux côtés. Vous relirez le diff avant tout commit.</span>
              <button className="ok" disabled={busy} onClick={repairConflicts}>
                {busy === 'repair' ? 'lancement…' : '🔧 réparer les conflits avec Devin'}
              </button>
            </div>
          )}
          {!merged && pr.checks && pr.checks.length > 0 && (
            <div className="pr-checks">
              {pr.checks.map((c, i) => (
                <span key={i} className={`wp-tag ${c.dormant ? 'dormant-tag' : c.conclusion === 'success' ? 'manual' : c.conclusion === 'failure' ? 'error-tag' : 'auto'}`} title={c.dormant ? 'intégration inactive — exclue du blocage de fusion' : ''}>
                  {c.name} : {c.dormant ? 'inactif — ignoré' : (c.conclusion || c.status)}
                </span>
              ))}
              {pr.checks_state === 'failure' && <span className="wp-tag error-tag">⛔ la fusion sera bloquée — un contrôle a échoué</span>}
              {pr.checks_state === 'pending' && <span className="wp-tag auto">⏳ build en cours — la fusion sera bloquée jusqu'à la fin</span>}
            </div>
          )}
          {!merged && pr.preview_url && (
            <div className="pr-preview">
              <span className="small">preview du build : </span>
              <a href={pr.preview_url} target="_blank" rel="noreferrer" className="link small">{pr.preview_url}</a>
              <span className="small dim"> — vérifiez-y vos modifications avant de fusionner</span>
            </div>
          )}
          {!merged && pr.state === 'open' && (
            <div className="pr-merge-zone">
              {!confirmMerge ? (
                <button className="ko" onClick={() => setConfirmMerge(true)}>autoriser la fusion dans la branche principale</button>
              ) : (
                <div className="pr-confirm">
                  <strong>fusion réelle et irréversible dans la branche principale.</strong>
                  <span className="small dim">le déploiement démarrera ensuite — la correction ne sera en ligne qu'après vérification.</span>
                  <div className="actions">
                    <button className="ko" disabled={busy} onClick={doMerge}>{busy === 'merge' ? 'fusion…' : 'oui, fusionner dans la branche principale'}</button>
                    <button className="link" onClick={() => setConfirmMerge(false)}>annuler</button>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {prod && prod.results && (
        <div className="prod-checks">
          {prod.results.map((r, i) => (
            <div key={i} className={`prod-line ${r.fix_verified === true ? 'ok' : r.fix_verified === false ? 'ko' : ''}`}>
              <span>{r.fix_verified === true ? '✓' : r.fix_verified === false ? '✗' : '?'}</span>
              <span className="small">{r.explanation}</span>
            </div>
          ))}
          <span className="small dim">vérifié le {(prod.checked_at || '').slice(0, 16).replace('T', ' ')} — preuve réelle du site en ligne</span>
        </div>
      )}
    </div>
  )
}

function CorrectionModal({ impl, caps, onClose, onLaunched }) {
  const [feedback, setFeedback] = useState('')
  const [extra, setExtra] = useState('')
  const [model, setModel] = useState('')
  const [thought, setThought] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)

  async function launch() {
    setBusy(true); setErr(null)
    try {
      const r = await post(`/api/implementations/${impl.id}/correct`, {
        feedback, extra_prompt: extra || null, model: model || null, thought: thought || null })
      onLaunched(r)
    } catch (e) {
      setErr(e.detail || e.message)
      setBusy(false)
    }
  }

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal correction-modal" onClick={e => e.stopPropagation()}>
        <h3>Demander une correction à Devin — implémentation #{impl.id}</h3>
        <p className="note">
          Devin reprendra son travail <strong>dans le même worktree et la même branche</strong> —
          il corrige, il ne recommence pas. Votre validation précédente du diff sera invalidée :
          vous devrez relire le nouveau diff avant toute publication.
        </p>
        <label className="modal-label">vos observations — qu'est-ce qui ne va pas ?</label>
        <textarea rows={5} value={feedback} onChange={e => setFeedback(e.target.value)}
          placeholder="Ex : le prix 14,90 € dans le schema ne correspond pas au tarif actuel. La page X ne devrait pas être modifiée. Le sitemap devrait inclure…"
          autoFocus />
        <label className="modal-label">instructions complémentaires (optionnel — prompt complet si vous souhaitez)</label>
        <textarea rows={3} value={extra} onChange={e => setExtra(e.target.value)}
          placeholder="Ex : utilise la constante de prix existante plutôt qu'une valeur en dur…" />
        <div className="modal-row">
          {caps?.models?.length > 0 && (
            <select value={model} onChange={e => setModel(e.target.value)}>
              <option value="">modèle par défaut</option>
              {caps.models.map(m => <option key={m} value={m}>{m}</option>)}
            </select>
          )}
          {caps?.thought_levels?.length > 0 && (
            <select value={thought} onChange={e => setThought(e.target.value)}>
              <option value="">réflexion par défaut</option>
              {caps.thought_levels.map(t => <option key={t} value={t}>{t}</option>)}
            </select>
          )}
        </div>
        {err && <p className="flash error-flash">{err}</p>}
        <div className="actions">
          <button className="ok" disabled={busy || feedback.trim().length < 10} onClick={launch}>
            {busy ? 'lancement…' : 'lancer la correction'}
          </button>
          <button className="link" onClick={onClose}>annuler</button>
        </div>
      </div>
    </div>
  )
}


function DiffSummary({ impl }) {
  const [summary, setSummary] = useState(null)
  useEffect(() => {
    get(`/api/implementations/${impl.id}/diff-summary`).then(setSummary).catch(() => setSummary({ error: true }))
  }, [impl.id, impl.status])
  if (!summary) return <p className="small dim">analyse des modifications…</p>
  if (summary.error) return null
  if (!summary.file_count) return <p className="small dim">aucune modification détectée dans le worktree pour l'instant</p>
  return (
    <div className="diff-summary">
      <div className="diff-stats">
        <span><strong>{summary.file_count}</strong> fichier{summary.file_count > 1 ? 's' : ''} modifié{summary.file_count > 1 ? 's' : ''}</span>
        <span className="diff-add">+{summary.total_added} lignes ajoutées</span>
        {summary.total_removed > 0 && <span className="diff-del">-{summary.total_removed} lignes supprimées</span>}
      </div>
      <p className="small dim">objectifs détectés automatiquement dans le contenu réel du diff :</p>
      <div className="diff-files">
        {summary.files.map(f => (
          <div key={f.file} className="diff-file-row">
            <span className="diff-file-name mono">{f.file}{f.new_file && <em className="new-file-tag">nouveau</em>}</span>
            <span className="diff-file-changes">+{f.added}{f.removed > 0 ? ` -${f.removed}` : ''}</span>
            <span className="diff-file-hints">{f.hints.join(' · ') || '—'}</span>
          </div>
        ))}
      </div>
    </div>
  )
}


function ImplementationCard({ impl, onRefresh, caps }) {
  const [diff, setDiff] = useState(null)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)
  const [showCorrection, setShowCorrection] = useState(false)
  const [showDiff, setShowDiff] = useState(false)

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

  async function loadDiff() {
    if (showDiff) { setShowDiff(false); return }
    if (!diff) {
      const d = await get(`/api/implementations/${impl.id}/diff`).catch(() => null)
      setDiff(d || { diff: '', error: true })
    }
    setShowDiff(true)
  }

  async function resume() {
    if (busy) return
    setBusy(true); setMsg(null)
    try {
      const r = await post(`/api/implementations/${impl.id}/resume`, {})
      setMsg(`Mission relancée (${r.run_id}) dans la même copie de travail. Suivez-la dans Pilotage Devin.`)
      setDiff(null); setShowDiff(false); onRefresh()
    } catch (e) { setMsg(`Reprise impossible : ${e.detail || e.message}`) }
    finally { setBusy(false) }
  }

  async function revalidate() {
    if (busy) return
    setBusy(true); setMsg(null)
    try {
      const r = await post(`/api/implementations/${impl.id}/revalidate-target`, {})
      setMsg(`Cible attestée : ${r.target_repo} @ ${r.base_branch}, base ${r.base_commit.slice(0, 8)} — vérifiée dans le worktree réel.`)
      onRefresh()
    } catch (e) { setMsg(`Revalidation impossible : ${e.detail || e.message}`) }
    finally { setBusy(false) }
  }

  const st = impl.status
  const correctable = ['modifications_pretes', 'en_cours', 'commit_effectue', 'correction_echouee'].includes(st)
  const inMission = ['en_cours', 'correction_en_cours'].includes(st)
  const needsRevalidation = !impl.target_repo && !['production_confirmee', 'fusionnee'].includes(st)
  const revisions = impl.revisions || []
  return (
    <div className="rec impl-card" data-focus-type="implementation" data-focus-id={impl.id}>
      <div className="rec-head">
        <span className={`badge ${LC_COLORS[st] || 'running'}`}>{st.replace(/_/g, ' ')}</span>
        <strong>implémentation #{impl.id}</strong>
        <BranchIdentity impl={impl} />
      </div>
      <p className="small dim">
        créée le {(impl.created_at || '').slice(0, 16).replace('T', ' ')} · recommandations : {impl.rec_ids || '—'}
        {(impl.base_commit || impl.base_sha) && <> · base <span title={impl.base_commit || impl.base_sha}>{(impl.base_commit || impl.base_sha).slice(0, 8)}</span></>}
        {impl.commit_hash && <> · commit {impl.commit_hash.slice(0, 8)}</>}
        {impl.pr_url && <> · <a href={impl.pr_url} target="_blank" rel="noreferrer" className="pr-link">{impl.pr_url}</a></>}
      </p>
      {["bloquee", "correction_echouee"].includes(st) && (
        <p className="warn-text">La tentative précédente a échoué ou a été interrompue. Les modifications sur disque sont conservées. Reprenez la mission pour vérifier et terminer le travail restant.</p>
      )}
      {st === 'sans_modification' && (
        <p className="warn-text">La mission s'est terminée sans produire aucune modification — le travail demandé était probablement déjà en place ou hors de portée de l'agent. La recommandation est redevenue implémentable : relancez-la avec des consignes plus précises, ou rejetez-la si elle est déjà satisfaite.</p>
      )}
      {st === 'correction_en_cours' && (
        <p className="correction-banner">🔧 Devin corrige son travail en ce moment — les opérations git sont bloquées pendant la correction.
          Vous devrez relire le nouveau diff ensuite.</p>
      )}
      {revisions.length > 0 && (
        <div className="revision-history">
          <span className="small dim">corrections : </span>
          {revisions.map(r => (
            <span key={r.id} className={`rev-badge rev-${r.status}`} title={r.feedback}>
              #{r.id} {r.status === 'en_cours' ? 'en cours' : r.status === 'terminee' ? 'terminée' : r.status}
            </span>
          ))}
        </div>
      )}
      {msg && <p className="flash">{msg}</p>}

      {!inMission && st !== 'production_confirmee' && <DiffSummary impl={impl} />}

      <div className="actions">
        {needsRevalidation && (
          <button className="ok" disabled={busy}
            title="atteste le dépôt, la branche et le commit de base réels de cette ancienne implémentation — vérification factuelle dans le worktree, rien n'est inventé"
            onClick={revalidate}>attester la cible git</button>
        )}
        {["bloquee", "correction_echouee"].includes(st) && impl.worktree_path && (
          <button className="ok" disabled={busy} onClick={resume}>Reprendre la mission</button>
        )}
        <button disabled={busy} onClick={loadDiff}>{showDiff ? 'masquer le diff' : 'voir le diff git'}</button>

        {correctable && !inMission && st !== 'commit_effectue' && (
          <button className="correction-btn" disabled={busy}
            title="Devin reprend son travail dans le MEME worktree — il corrige, il ne recommence pas"
            onClick={() => setShowCorrection(true)}>demander une correction à Devin</button>
        )}

        {st === 'modifications_pretes' && (
          <button className="ok" disabled={busy}
            title="commit UNIQUEMENT dans la branche seo du worktree — votre copie personnelle n'est pas concernée"
            onClick={() => {
              const m = window.prompt('message de commit :', `seo: implémentation #${impl.id}`)
              if (m !== null) op('commit', { message: m })
            }}>autoriser le commit</button>
        )}
        {st === 'commit_effectue' && (
          <>
            <button className="ok" disabled={busy}
              title="pousse la branche seo vers GitHub — ne déclenche normalement aucun déploiement (branche non principale)"
              onClick={() => op('push')}>autoriser le push</button>
            <button className="correction-btn" disabled={busy}
              title="correction possible meme apres commit — un nouveau commit sera necessaire"
              onClick={() => setShowCorrection(true)}>demander une correction à Devin</button>
          </>
        )}
        {st === 'push_effectue' && (
          <button className="correction-btn" disabled={busy}
            title="uniquement si le deploiement est deja fait par un autre canal — le parcours normal est : pull request, fusion, verification automatique"
            onClick={() => {
              if (window.confirm('Confirmez-vous que ces modifications sont réellement déployées en production ?')) {
                post(`/api/implementations/${impl.id}/confirm-production`, {}).then(() => onRefresh())
              }
            }}>confirmer la mise en production (déjà déployé ?)</button>
        )}
      </div>

      <PrPanel impl={impl} onRefresh={onRefresh} />

      {showDiff && diff && (
        <pre className="diff-view">{diff.diff || '(aucune modification non commitée dans le worktree)'}</pre>
      )}

      {showCorrection && (
        <CorrectionModal impl={impl} caps={caps}
          onClose={() => setShowCorrection(false)}
          onLaunched={(r) => {
            setShowCorrection(false)
            setMsg(`correction #${r.revision_id} lancée — Devin reprend son travail dans le même worktree. Suivez-la dans Pilotage Devin.`)
            setDiff(null); setShowDiff(false)
            onRefresh()
          }} />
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
  const implActiveIds = new Set(impls.filter(i => !['production_confirmee', 'bloquee', 'sans_modification'].includes(i.status))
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

      {focusIds && focusIds.size > 1 && (() => {
        const groupRecs = data.recommendations.filter(r => focusIds.has(r.id))
        const approved = groupRecs.filter(r => r.validation_status === 'approved')
        const allApproved = groupRecs.length > 0 && approved.length === groupRecs.length
        const selectedInGroup = selected.filter(id => focusIds.has(id))
        const launchableIds = approved.filter(r => !implActiveIds.has(r.id)).map(r => r.id)
        return (
          <div className="group-mission-panel">
            <strong>mission groupée — {groupRecs.length} corrections à lancer ensemble</strong>
            <p className="small">
              Cette mission a été conçue comme un bloc : une seule session Devin corrigera les {groupRecs.length} éléments
              en même temps (une seule branche, une seule pull request, un seul déploiement).
              Ne lancez pas les éléments un par un.
            </p>
            <p className="small">
              progression : <strong>{approved.length}/{groupRecs.length} approuvées</strong>
              {!allApproved && <> — approuvez chaque carte ci-dessous avant de lancer</>}
              {allApproved && selectedInGroup.length < groupRecs.length && <> — cochez maintenant toutes les cases pour les lancer ensemble</>}
            </p>
            {allApproved && launchableIds.length > 0 && selectedInGroup.length < groupRecs.length && (
              <button className="ok" onClick={() => setSelected([...new Set([...selected, ...launchableIds])])}>
                tout sélectionner en un clic ({launchableIds.length} éléments)
              </button>
            )}
            {allApproved && selectedInGroup.length === groupRecs.length && (
              <p className="small ok-text">✓ tout est sélectionné — cliquez « mettre en œuvre en une seule mission » dans la barre verte ci-dessus</p>
            )}
          </div>
        )
      })()}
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
          {impls.map(i => <ImplementationCard key={i.id} impl={i} onRefresh={load} caps={caps} />)}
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
