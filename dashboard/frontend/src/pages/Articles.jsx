import { useState, useEffect, useCallback, useRef } from 'react'
import { get, post } from '../api'

function refreshWorkplan() {
  window.dispatchEvent(new CustomEvent('workplan-changed'))
}

/* rendu markdown minimal et sur : echappement HTML d'abord, puis motifs simples */
function mdToHtml(md) {
  const esc = md.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  return esc
    .replace(/^###### (.*)$/gm, '<h6>$1</h6>')
    .replace(/^##### (.*)$/gm, '<h5>$1</h5>')
    .replace(/^#### (.*)$/gm, '<h4>$1</h4>')
    .replace(/^### (.*)$/gm, '<h3>$1</h3>')
    .replace(/^## (.*)$/gm, '<h2>$1</h2>')
    .replace(/^# (.*)$/gm, '<h1>$1</h1>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/\*([^*]+)\*/g, '<em>$1</em>')
    .replace(/^- (.*)$/gm, '<li>$1</li>')
    .replace(/(<li>.*<\/li>\n?)+/g, m => `<ul>${m}</ul>`)
    .replace(/^(?!<[hlu]|<li)(.+)$/gm, '<p>$1</p>')
}

function Editor({ recId, versions, onSaved, onImported }) {
  const [content, setContent] = useState('')
  const [preview, setPreview] = useState(false)
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)
  const [loadedV, setLoadedV] = useState(null)
  const contentRef = useRef('')
  const autoLoaded = useRef(false)

  useEffect(() => {
    contentRef.current = content
  }, [content])

  useEffect(() => {
    if (autoLoaded.current || !versions.length) return undefined
    autoLoaded.current = true
    const vno = versions[0].version_no
    let cancelled = false
    get(`/api/articles/${recId}/versions/${vno}`).then(v => {
      if (cancelled || contentRef.current) return
      setContent(v.content)
      setLoadedV(vno)
      setMsg(`derniere version v${vno} chargee automatiquement pour relecture — vos modifications creeront une nouvelle version`)
    }).catch(() => {})
    return () => { cancelled = true }
  }, [recId, versions])

  async function loadVersion(vno) {
    const v = await get(`/api/articles/${recId}/versions/${vno}`)
    setContent(v.content)
    setLoadedV(vno)
    setMsg(`version ${vno} (${v.author}) chargee dans l'editeur — vos modifications creeront une nouvelle version`)
  }

  async function save() {
    setBusy(true); setMsg(null)
    try {
      const r = await post(`/api/articles/${recId}/versions`, { content, note: loadedV ? `basee sur v${loadedV}` : 'redaction manuelle' })
      setMsg(`version ${r.version_no} sauvegardee`)
      refreshWorkplan()
      onSaved()
    } catch (e) {
      setMsg(`erreur : ${e.detail || e.message}`)
    }
    setBusy(false)
  }

  async function importDevin() {
    setBusy(true); setMsg(null)
    try {
      const r = await post(`/api/articles/${recId}/import`, {})
      const v = await get(`/api/articles/${recId}/versions/${r.version_no}`)
      setContent(v.content)
      setLoadedV(r.version_no)
      setMsg(`version ${r.version_no} importee et chargee dans l'editeur (${r.size} caracteres) — relisez-la avant validation`)
      refreshWorkplan()
      onImported()
    } catch (e) {
      setMsg(`erreur : ${e.detail || e.message}`)
    }
    setBusy(false)
  }

  return (
    <div className="editor-block">
      <div className="editor-toolbar">
        <button className={!preview ? 'filterbtn active' : 'filterbtn'} onClick={() => setPreview(false)}>éditer</button>
        <button className={preview ? 'filterbtn active' : 'filterbtn'} onClick={() => setPreview(true)}>aperçu</button>
        <span className="small dim">{content.length} caractères</span>
        <div style={{ flex: 1 }} />
        {versions.length > 1 && (
          <select className="version-select" value="" onChange={e => e.target.value && loadVersion(Number(e.target.value))}
            title="versions de ce meme article uniquement — jamais d'autres articles">
            <option value="">charger une autre version de cet article…</option>
            {versions.map(v => (
              <option key={v.version_no} value={v.version_no}>
                v{v.version_no} — {v.author} — {(v.created_at || '').slice(0, 10)} ({v.size} car.)
              </option>
            ))}
          </select>
        )}
        <button disabled={busy} onClick={importDevin}
          title="importe le fichier content/…/article-N.md redige par la mission Devin comme nouvelle version">
          importer la rédaction Devin
        </button>
        <button className="ok" disabled={busy || content.length < 50} onClick={save}>sauvegarder comme nouvelle version</button>
      </div>
      {msg && <p className="flash small">{msg}</p>}
      {preview ? (
        <div className="article-preview" dangerouslySetInnerHTML={{ __html: mdToHtml(content || '*rien à prévisualiser*') }} />
      ) : (
        <textarea className="article-editor" rows={22} value={content} onChange={e => setContent(e.target.value)}
          placeholder="collez ou rédigez le contenu markdown ici — ou importez la rédaction Devin puis corrigez-la. La relecture humaine est obligatoire avant validation." />
      )}
    </div>
  )
}

function formatArchValue(value) {
  if (Array.isArray(value)) return value.length ? value.join(' ; ') : null
  if (value && typeof value === 'object') return JSON.stringify(value)
  return value || null
}

function ArchitecturePanel({ project, recId, arch, onChanged }) {
  const proposal = arch?.proposal || {}
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)
  const [routeBase, setRouteBase] = useState(arch?.route_base || proposal.route_index || '/blog')
  const [notes, setNotes] = useState(arch?.user_notes || '')
  const status = arch?.status || 'absente'

  async function prepare(force) {
    setBusy(true); setMsg(null)
    try {
      const r = await post(`/api/projects/${project}/editorial-architecture/prepare`, {
        recommendation_id: recId, force,
      })
      setMsg(`inspection lancée (${r.run_id?.slice(0, 8)}) — Devin ne modifie aucun fichier, il analyse seulement le site`)
      refreshWorkplan()
      onChanged()
    } catch (e) {
      setMsg(`erreur : ${e.detail || e.message}`)
    }
    setBusy(false)
  }

  async function validateArchitecture() {
    setBusy(true); setMsg(null)
    try {
      await post(`/api/projects/${project}/editorial-architecture/validate`, {
        route_base: routeBase, notes,
      })
      setMsg('architecture validée — elle sera réutilisée pour les prochains articles de ce site')
      refreshWorkplan()
      onChanged()
    } catch (e) {
      setMsg(`erreur : ${e.detail || e.message}`)
    }
    setBusy(false)
  }

  const rows = [
    ['blog existant', proposal.blog_existant === true ? 'oui' : proposal.blog_existant === false ? 'non' : proposal.blog_existant],
    ['confiance', proposal.niveau_confiance],
    ['résumé', proposal.resume],
    ['preuves', formatArchValue(proposal.preuves)],
    ['route index', proposal.route_index],
    ['route article', proposal.route_article],
    ['slug proposé', proposal.slug_propose],
    ['layout à réutiliser', formatArchValue(proposal.layout_a_reutiliser)],
    ['styles à réutiliser', formatArchValue(proposal.styles_a_reutiliser)],
    ['navigation', formatArchValue(proposal.navigation)],
    ['sitemap', formatArchValue(proposal.sitemap)],
    ['dépendances', formatArchValue(proposal.dependances)],
  ].filter(([, value]) => value)

  return (
    <div className="architecture-panel">
      <div className="architecture-head">
        <div>
          <strong>Architecture éditoriale du site</strong>
          <p className="small dim">
            {status === 'approuvee'
              ? `validée — base ${arch.route_base || '/blog'} ; elle sera réutilisée pour les prochains articles`
              : 'une inspection sans modification vérifie si un blog existe déjà et comment respecter le thème du site'}
          </p>
        </div>
        {['absente', 'erreur'].includes(status) && (
          <button disabled={busy} onClick={() => prepare(false)}>analyser l’architecture du site</button>
        )}
      </div>

      {msg && <p className="flash small">{msg}</p>}
      {status === 'preparation_en_cours' && (
        <p className="small dim">inspection en cours dans Devin — aucune modification du site n’est autorisée pendant cette étape. Si Devin demande une permission de lecture, répondez dans Pilotage. Actualisation automatique de cette fiche.</p>
      )}
      {status === 'erreur' && (
        <p className="small dim">dernière inspection en échec : {arch.parse_error || 'erreur inconnue'}. Vous pouvez la relancer.</p>
      )}

      {['a_valider', 'approuvee'].includes(status) && (
        <>
          {arch.parse_error && <p className="small dim">analyse structurée incomplète : {arch.parse_error} — relisez le rapport brut ci-dessous.</p>}
          {rows.length > 0 && (
            <dl className="architecture-facts">
              {rows.map(([label, value]) => (
                <div key={label}><dt>{label}</dt><dd>{String(value)}</dd></div>
              ))}
            </dl>
          )}
          {formatArchValue(proposal.risques) && <p className="small dim">risques : {formatArchValue(proposal.risques)}</p>}
          {arch.proposal_text && (
            <details className="architecture-raw">
              <summary className="small dim">voir le rapport d’inspection brut</summary>
              <pre>{arch.proposal_text}</pre>
            </details>
          )}
          <div className="architecture-form">
            <label className="small dim">base éditoriale validée
              <input value={routeBase} onChange={e => setRouteBase(e.target.value)} placeholder="/blog" />
            </label>
            <label className="small dim">consignes visuelles/architecture pour Devin
              <textarea rows={2} value={notes} onChange={e => setNotes(e.target.value)}
                placeholder="ex. réutilise exactement le layout et les couleurs du site, ne touche pas au menu principal…" />
            </label>
            <div className="actions">
              <button className="ok" disabled={busy} onClick={validateArchitecture}>
                {status === 'approuvee' ? 'mettre à jour ces consignes' : 'valider cette architecture'}
              </button>
              <button disabled={busy} onClick={() => prepare(true)}
                title="relance une inspection Devin en lecture seule — utile si la proposition semble fausse">
                relancer l’inspection
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  )
}

function ArticleWorkspace({ a, project, onRefresh }) {
  const [detail, setDetail] = useState(null)
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)
  const [revise, setRevise] = useState(false)
  const [feedback, setFeedback] = useState('')
  const [articleSlug, setArticleSlug] = useState('')
  const [articleInstructions, setArticleInstructions] = useState('')

  const load = useCallback(() => get(`/api/articles/${a.id}`).then(d => setDetail(d.article)).catch(() => {}), [a.id])
  useEffect(() => { load() }, [load])
  useEffect(() => {
    const status = detail?.redaction_run?.status
    const architectureActive = detail?.editorial_architecture?.status === 'preparation_en_cours'
    if (!architectureActive && !['starting', 'running', 'queued', 'awaiting_permission'].includes(status)) return undefined
    const timer = setTimeout(load, 5000)
    return () => clearTimeout(timer)
  }, [detail?.redaction_run?.status, detail?.editorial_architecture?.status, load])
  if (!detail) return <p className="dim small">chargement de l'espace éditorial…</p>

  const versions = detail.versions || []
  const draftReady = !!detail.draft_file?.exists
  const runStatus = detail.redaction_run?.status
  const runActive = ['starting', 'running', 'queued', 'awaiting_permission'].includes(runStatus)
  const lifecycle = detail.lifecycle || a.lifecycle
  const contentValidated = ['approuvee', 'en_cours', 'modifications_pretes', 'tests_valides', 'commit_effectue', 'push_effectue', 'production_confirmee', 'mesure_en_cours', 'terminee'].includes(lifecycle)
  const integrationStarted = (a.implementations || []).length > 0 || ['en_cours', 'modifications_pretes', 'tests_valides', 'commit_effectue', 'push_effectue', 'production_confirmee', 'mesure_en_cours', 'terminee'].includes(lifecycle)
  const arch = detail.editorial_architecture || { status: 'absente' }
  const architectureApproved = arch.status === 'approuvee'
  const userVersionExists = versions.some(v => v.author === 'utilisateur')
  let flowTitle = 'lancer la rédaction'
  let flowText = 'Cliquez « rédiger avec Devin ». La mission sera liée à votre plan de travail automatiquement.'
  if (runActive && !versions.length) {
    flowTitle = 'attendre la fin de la rédaction'
    flowText = 'Devin rédige en arrière-plan. Vous pouvez suivre la mission dans Pilotage, puis revenir ici quand elle est terminée.'
  } else if (!versions.length && draftReady) {
    flowTitle = 'importer la rédaction Devin'
    flowText = `Le fichier ${detail.draft_file.path} est prêt. Cliquez « importer la rédaction Devin » dans la barre de l'éditeur : cela ne publie rien, cela charge simplement le brouillon pour relecture.`
  } else if (versions.length && !contentValidated) {
    flowTitle = 'relire puis valider le contenu'
    flowText = 'Lisez tout l’article, corrigez-le si nécessaire, sauvegardez vos modifications puis cliquez « valider le contenu ».'
  } else if (contentValidated && !architectureApproved && !integrationStarted) {
    flowTitle = 'préparer puis valider l’architecture'
    flowText = 'Avant d’écrire le code, lancez l’inspection du site : Devin détecte le blog existant ou propose une structure cohérente, sans modifier aucun fichier. Vous validez ensuite son plan.'
  } else if (contentValidated && architectureApproved && !integrationStarted) {
    flowTitle = 'intégrer au site'
    flowText = 'Le contenu et l’architecture sont validés. Vérifiez le slug puis cliquez « intégrer au site » : Devin préparera les fichiers dans un worktree isolé.'
  } else if (integrationStarted) {
    flowTitle = 'suivre l’intégration dans Validations'
    flowText = 'L’intégration est lancée ou terminée. Quand Devin a fini, la carte d’implémentation dans Validations permet le diff, le commit, le push puis la PR.'
  }

  async function validate() {
    setBusy(true)
    try {
      await post(`/api/articles/${a.id}/validate-content`, {})
      setMsg('article validé — étape suivante : préparer puis valider l’architecture du site')
      refreshWorkplan()
      await load()
      onRefresh()
    } catch (e) {
      setMsg(`erreur : ${e.detail || e.message}`)
    }
    setBusy(false)
  }

  async function rediger(isRevision) {
    setBusy(true); setMsg(null)
    try {
      const lines = [
        `Tu es un redacteur SEO. ${isRevision ? 'Reprends et corrige' : 'Redige'} l'article suivant pour le projet ${project}.`,
        ``,
        `Sujet : ${a.title}`,
        `Brief et preuves : ${(a.detail || '').slice(0, 1200)}`,
      ]
      if (isRevision && feedback) {
        lines.push(``, `CORRECTIONS DEMANDEES PAR L'UTILISATEUR : ${feedback}`)
        const lastContent = versions.length ? await get(`/api/articles/${a.id}/versions/${versions[0].version_no}`).catch(() => null) : null
        if (lastContent) lines.push(``, `VERSION ACTUELLE A CORRIGER :`, lastContent.content.slice(0, 6000))
      }
      lines.push(
        ``,
        `Contraintes imperatives :`,
        `- francais correct, ton professionnel et utile`,
        `- JAMAIS de statistiques, temoignages ou chiffres inventes`,
        `- structure Hn propre, paragraphes courts`,
        ``,
        `IMPORTANT : ecris le contenu final au format markdown dans le fichier :`,
        `content/${project}/article-${a.id}.md`,
        `(cree le dossier si necessaire). Ne modifie AUCUN fichier du projet source.`,
      )
      const res = await post(`/api/devin/missions`, {
        project_id: project, mission_type: 'custom', custom_prompt: lines.join('\n'), mode: 'accept-edits',
      })
      let linkWarning = ''
      if (res.run_id) {
        try {
          await post(`/api/articles/${a.id}/redaction-run`, { run_id: res.run_id })
        } catch (linkError) {
          linkWarning = ` — attention : liaison au plan non enregistrée (${linkError.detail || linkError.message})`
        }
      }
      setMsg(`mission ${isRevision ? 'de correction' : 'de redaction'} lancee (${res.run_id?.slice(0, 8)}) — quand elle sera terminée, revenez ici et cliquez « importer la rédaction Devin »${linkWarning}`)
      setRevise(false); setFeedback('')
      refreshWorkplan()
      await load()
    } catch (e) {
      setMsg(`erreur : ${e.message}`)
    }
    setBusy(false)
  }

  async function integrer() {
    setBusy(true)
    try {
      const res = await post(`/api/projects/${project}/implementations`, {
        recommendation_ids: [a.id],
        article_slug: articleSlug.trim() || null,
        article_instructions: articleInstructions.trim() || null,
      })
      setMsg(`intégration lancée — implémentation #${res.implementation_id} (${res.branch}). Quand Devin aura terminé, retrouvez-la dans Validations pour le diff, le commit, le push et la PR.`)
      refreshWorkplan()
      await load()
      onRefresh()
    } catch (e) {
      setMsg(`erreur : ${e.detail || e.message}`)
    }
    setBusy(false)
  }

  async function schedule(date) {
    await post(`/api/articles/${a.id}/schedule`, { date: date || null })
    setMsg(date ? `publication prévue le ${date}` : 'date de publication retirée')
    onRefresh()
  }

  return (
    <div className="article-workspace">
      <div className="rec-head">
        <span className={`prio ${a.priority}`}>{a.priority}</span>
        <strong>{a.title}</strong>
        <span className={`badge ${a.validation_status}`}>{a.lifecycle_label || a.validation_status}</span>
      </div>
      <p className="small dim">#{a.id} · proposé le {(a.created_at || '').slice(0, 10)} · {versions.length} version{versions.length > 1 ? 's' : ''}</p>
      {msg && <p className="flash">{msg}</p>}

      <div className="article-flow">
        <div className="article-flow-current">
          <span className="small dim">étape actuelle</span>
          <strong>{flowTitle}</strong>
          <p className="small">{flowText}</p>
        </div>
        <ol className="article-flow-steps">
          <li className={draftReady || versions.length ? 'done' : runActive ? 'current' : ''}>rédaction</li>
          <li className={versions.length ? 'done' : draftReady ? 'current' : ''}>import</li>
          <li className={contentValidated || userVersionExists ? 'done' : versions.length ? 'current' : ''}>relecture</li>
          <li className={contentValidated ? 'done' : versions.length ? 'current' : ''}>validation</li>
          <li className={architectureApproved || integrationStarted ? 'done' : contentValidated ? 'current' : ''}>architecture</li>
          <li className={integrationStarted ? 'done' : contentValidated && architectureApproved ? 'current' : ''}>intégration</li>
        </ol>
      </div>

      <div className="actions">
        <button disabled={busy} onClick={() => rediger(false)}
          title="lance la mission de rédaction — Devin écrira le contenu dans content/…/article-N.md">
          {versions.length ? 'rédiger une nouvelle version avec Devin' : 'rédiger avec Devin'}
        </button>
        {versions.length > 0 && (
          <button disabled={busy} onClick={() => setRevise(!revise)}>demander une correction à Devin</button>
        )}
        {versions.length > 0 && !contentValidated && (
          <button className="ok" disabled={busy} onClick={validate}
            title="valide le contenu après votre relecture — débloque l'intégration">
            valider le contenu
          </button>
        )}
        <label className="small dim schedule-label">
          publication prévue :
          <input type="date" value={detail.scheduled_date || ''} onChange={e => schedule(e.target.value)} />
        </label>
      </div>

      <ArchitecturePanel key={`${arch.status}-${arch.updated_at || 'absente'}`} project={project} recId={a.id} arch={arch} onChanged={() => { load(); onRefresh() }} />

      {lifecycle === 'approuvee' && !architectureApproved && !integrationStarted && (
        <p className="small dim">L’intégration reste bloquée tant que l’architecture éditoriale n’est pas validée ci-dessus.</p>
      )}

      {lifecycle === 'approuvee' && architectureApproved && !integrationStarted && (
        <div className="integration-options">
          <label className="small dim">slug public de l’article
            <input value={articleSlug} onChange={e => setArticleSlug(e.target.value)}
              placeholder={arch.proposal?.slug_propose || 'laisser vide pour utiliser le slug proposé'} />
          </label>
          <label className="small dim">consignes ponctuelles pour cet article
            <textarea rows={2} value={articleInstructions} onChange={e => setArticleInstructions(e.target.value)}
              placeholder="optionnel — ex. mets l’accent sur le guide pilier, ajoute un lien vers la page fonctionnalités…" />
          </label>
          <button className="ok" disabled={busy} onClick={integrer}
            title="intègre l'article au site dans un worktree isolé, selon le contenu et l'architecture validés">
            intégrer au site
          </button>
        </div>
      )}

      {revise && (
        <div className="revise-box">
          <textarea rows={2} placeholder="qu'est-ce qui doit être corrigé ? (ton, structure, angles, longueur…)" value={feedback}
            onChange={e => setFeedback(e.target.value)} />
          <button className="ok" disabled={busy || feedback.length < 5} onClick={() => rediger(true)}>envoyer la correction à Devin</button>
        </div>
      )}

      <Editor recId={a.id} versions={versions} onSaved={() => { load(); onRefresh() }} onImported={() => { load(); onRefresh() }} />
    </div>
  )
}

function Calendar({ articles }) {
  const scheduled = articles.filter(a => a.scheduled_date).sort((x, y) => (x.scheduled_date || '').localeCompare(y.scheduled_date || ''))
  const unscheduled = articles.filter(a => !a.scheduled_date)
  const byMonth = {}
  for (const a of scheduled) {
    const m = (a.scheduled_date || '').slice(0, 7)
    byMonth[m] = byMonth[m] || []
    byMonth[m].push(a)
  }
  return (
    <div className="calendar-block">
      <h3>Calendrier éditorial</h3>
      {Object.keys(byMonth).length === 0 && <p className="dim small">aucune date de publication planifiée — utilisez le sélecteur de date dans chaque article.</p>}
      {Object.entries(byMonth).map(([month, items]) => (
        <div key={month} className="cal-month">
          <h4 className="cal-month-title">{month}</h4>
          {items.map(a => (
            <div key={a.id} className="cal-entry">
              <span className="mono small">{a.scheduled_date}</span>
              <span>{a.title}</span>
              <span className={`badge ${a.validation_status}`}>{a.lifecycle_label || a.validation_status}</span>
            </div>
          ))}
        </div>
      ))}
      {unscheduled.length > 0 && (
        <p className="small dim">{unscheduled.length} article{unscheduled.length > 1 ? 's' : ''} sans date planifiée</p>
      )}
    </div>
  )
}

export default function Articles({ project, focus }) {
  const [recs, setRecs] = useState(null)
  const [openId, setOpenId] = useState(null)

  const load = () => {
    if (project) get(`/api/projects/${project}/recommendations`).then(setRecs).catch(() => setRecs(null))
  }
  useEffect(load, [project])
  useEffect(() => {
    if (focus?.type !== 'recommendation' || !focus.ids?.length) return undefined
    const timer = setTimeout(() => setOpenId(Number(focus.ids[0])), 0)
    return () => clearTimeout(timer)
  }, [focus])
  if (!recs) return <p>chargement…</p>

  const articles = recs.recommendations.filter(r => r.action_type === 'new_article' && r.lifecycle !== 'fusionnee')
  const fusionnes = recs.recommendations.filter(r => r.action_type === 'new_article' && r.lifecycle === 'fusionnee')
  const enriched = articles.map(a => ({ ...a, scheduled_date: a.scheduled_date }))

  return (
    <div className="articles-page">
      <h2>Articles — espace éditorial</h2>
      <p className="note">
        Chaîne complète : rédaction par Devin → import → <strong>relecture et édition manuelles</strong> → validation → intégration au site
        dans un worktree isolé. Aucun contenu n'est publié sans votre validation, et Devin n'invente jamais de statistiques ni de témoignages.
      </p>

      <Calendar articles={enriched} />

      {articles.length === 0 && <p className="dim">aucun article proposé — lancez un cycle moteur pour détecter les sujets porteurs.</p>}
      {articles.map(a => (
        <div key={a.id} className="article-card" data-focus-type="recommendation" data-focus-id={a.id}>
          {openId === a.id ? (
            <>
              <ArticleWorkspace a={a} project={project} onRefresh={load} />
              <button className="link" onClick={() => setOpenId(null)}>fermer l'espace éditorial</button>
            </>
          ) : (
            <div className="rec" onClick={() => setOpenId(a.id)} style={{ cursor: 'pointer' }}>
              <div className="rec-head">
                <span className={`prio ${a.priority}`}>{a.priority}</span>
                <strong>{a.title}</strong>
                <span className={`badge ${a.validation_status}`}>{a.lifecycle_label || a.validation_status}</span>
                {a.scheduled_date && <span className="small dim">prévu le {a.scheduled_date}</span>}
              </div>
              <p className="small dim">#{a.id} · cliquer pour ouvrir l'espace éditorial</p>
            </div>
          )}
        </div>
      ))}
      {fusionnes.length > 0 && (
        <details className="archived">
          <summary className="small dim">versions fusionnées par déduplication ({fusionnes.length})</summary>
          {fusionnes.map(a => <div className="rec done" key={a.id}><span className="badge cancelled">fusionnée</span> {a.title}</div>)}
        </details>
      )}
    </div>
  )
}
