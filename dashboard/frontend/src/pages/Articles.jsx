import { useState, useEffect } from 'react'
import { get, post } from '../api'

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
      onSaved()
    } catch (e) {
      const d = await e.json?.().catch(() => null)
      setMsg(`erreur : ${d?.detail || e.message}`)
    }
    setBusy(false)
  }

  async function importDevin() {
    setBusy(true); setMsg(null)
    try {
      const r = await post(`/api/articles/${recId}/import`, {})
      setMsg(`version ${r.version_no} importee depuis le fichier redige par Devin (${r.size} caracteres)`)
      onImported()
    } catch (e) {
      const d = await e.json?.().catch(() => null)
      setMsg(`erreur : ${d?.detail || e.message}`)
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
        {versions.length > 0 && (
          <select className="version-select" value="" onChange={e => e.target.value && loadVersion(Number(e.target.value))}>
            <option value="">charger une version…</option>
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

function ArticleWorkspace({ a, project, onRefresh }) {
  const [detail, setDetail] = useState(null)
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)
  const [revise, setRevise] = useState(false)
  const [feedback, setFeedback] = useState('')

  const load = () => get(`/api/articles/${a.id}`).then(d => setDetail(d.article)).catch(() => {})
  useEffect(() => { load() }, [a.id])
  if (!detail) return <p className="dim small">chargement de l'espace éditorial…</p>

  const versions = detail.versions || []

  async function validate() {
    setBusy(true)
    try {
      await post(`/api/articles/${a.id}/validate-content`, {})
      setMsg('article validé — vous pouvez maintenant lancer l\'intégration au site')
      onRefresh()
    } catch (e) {
      const d = await e.json?.().catch(() => null)
      setMsg(`erreur : ${d?.detail || e.message}`)
    }
    setBusy(false)
  }

  async function rediger(isRevision) {
    setBusy(true); setMsg(null)
    try {
      const lines = [
        `Tu es un redacteur SEO. ${isRevision ? 'Reprends et corrige' : 'Redige'} l'article suivant pour le projet Vintalyze.`,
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
      setMsg(`mission ${isRevision ? 'de correction' : 'de redaction'} lancee (${res.run_id?.slice(0, 8)}) — une fois terminee, cliquez « importer la rédaction Devin »`)
      setRevise(false); setFeedback('')
    } catch (e) {
      setMsg(`erreur : ${e.message}`)
    }
    setBusy(false)
  }

  async function integrer() {
    setBusy(true)
    try {
      const res = await post(`/api/projects/${project}/implementations`, { recommendation_ids: [a.id] })
      setMsg(`intégration lancée — implémentation #${res.implementation_id} (${res.branch}). Devin analysera l'architecture Nuxt avant de proposer l'approche blog.`)
      onRefresh()
    } catch (e) {
      const d = await e.json?.().catch(() => null)
      setMsg(`erreur : ${d?.detail || e.message}`)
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

      <div className="actions">
        <button disabled={busy} onClick={() => rediger(false)}
          title="lance la mission de rédaction — Devin écrira le contenu dans content/…/article-N.md">
          {versions.length ? 'rédiger une nouvelle version avec Devin' : 'rédiger avec Devin'}
        </button>
        {versions.length > 0 && (
          <button disabled={busy} onClick={() => setRevise(!revise)}>demander une correction à Devin</button>
        )}
        {versions.length > 0 && !['approuvee', 'en_cours'].includes(a.lifecycle) && (
          <button className="ok" disabled={busy} onClick={validate}
            title="valide le contenu après votre relecture — débloque l'intégration">
            valider le contenu
          </button>
        )}
        {a.lifecycle === 'approuvee' && (
          <button className="ok" disabled={busy} onClick={integrer}
            title="intègre l'article au site dans un worktree isolé — analyse d'architecture incluse">
            intégrer au site
          </button>
        )}
        <label className="small dim schedule-label">
          publication prévue :
          <input type="date" value={detail.scheduled_date || ''} onChange={e => schedule(e.target.value)} />
        </label>
      </div>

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

export default function Articles({ project }) {
  const [recs, setRecs] = useState(null)
  const [openId, setOpenId] = useState(null)

  const load = () => {
    if (project) get(`/api/projects/${project}/recommendations`).then(setRecs).catch(() => setRecs(null))
  }
  useEffect(load, [project])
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
        <div key={a.id} className="article-card">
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
