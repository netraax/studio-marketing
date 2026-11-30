import { useState, useEffect } from 'react'
import { get, post } from '../api'

export default function Articles({ project }) {
  const [recs, setRecs] = useState(null)
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)

  const load = () => {
    if (project) get(`/api/projects/${project}/recommendations`).then(setRecs).catch(() => setRecs(null))
  }
  useEffect(load, [project])
  if (!recs) return <p>chargement…</p>

  const articles = recs.recommendations.filter(r => r.action_type === 'new_article' && r.lifecycle !== 'fusionnee')
  const fusionnes = recs.recommendations.filter(r => r.action_type === 'new_article' && r.lifecycle === 'fusionnee')

  async function rediger(a) {
    setBusy(true)
    try {
      const prompt = [
        `Tu es un redacteur SEO. Redige l'article suivant pour le projet Vintalyze.`,
        ``,
        `Sujet : ${a.title}`,
        `Brief et preuves : ${(a.detail || '').slice(0, 1200)}`,
        ``,
        `Contraintes imperatives :`,
        `- francais correct, ton professionnel et utile`,
        `- JAMAIS de statistiques, temoignages ou chiffres inventes`,
        `- JAMAIS de claims commerciaux non verifies`,
        `- structure Hn propre, paragraphes courts`,
        ``,
        `Ne modifie AUCUN fichier du projet source dans cette mission.`,
        `Produit le contenu dans un rapport structure : titre propose, meta description, plan detaille, corps complet.`,
      ].join('\n')
      const res = await post(`/api/devin/missions`, {
        project_id: project, mission_type: 'custom', custom_prompt: prompt, mode: 'accept-edits',
      })
      setMsg(`mission de redaction lancee (${res.run_id?.slice(0, 8)}) — suivez-la dans Pilotage. Le contenu devra etre relu par vous avant toute publication.`)
    } catch (e) {
      setMsg(`erreur : ${e.message}`)
    }
    setBusy(false)
  }

  async function integrer(a) {
    setBusy(true)
    try {
      const res = await post(`/api/projects/${project}/implementations`, { recommendation_ids: [a.id] })
      setMsg(`integration lancee — implementation #${res.implementation_id} dans le worktree isole (${res.branch}). Devin analysera l'architecture Nuxt et integrera l'article de maniere adaptee.`)
      load()
    } catch (e) {
      const d = await e.json?.().catch(() => null)
      setMsg(`erreur : ${d?.detail || e.message}`)
    }
    setBusy(false)
  }

  return (
    <div className="articles-page">
      <h2>Articles — espace éditorial</h2>
      <p className="note">
        La rédaction est confiée à Devin avec un brief complet ; <strong>la relecture humaine est obligatoire</strong> avant toute publication.
        L'intégration au site passe par la même chaîne isolée que les autres recommandations (worktree, validation, commit/push sous votre contrôle).
        Vintalyze n'a pas de blog aujourd'hui — la première intégration analysera l'architecture Nuxt avant de proposer l'approche.
      </p>
      {msg && <p className="flash">{msg}</p>}
      {articles.length === 0 && <p className="dim">aucun article proposé — lancez un cycle moteur pour détecter les sujets porteurs.</p>}
      {articles.map(a => (
        <div className="rec" key={a.id}>
          <div className="rec-head">
            <span className={`prio ${a.priority}`}>{a.priority}</span>
            <strong>{a.title}</strong>
            <span className={`badge ${a.validation_status}`}>{a.lifecycle_label || a.validation_status}</span>
          </div>
          <p className="small dim">#{a.id} · proposé le {(a.created_at || '').slice(0, 10)}</p>
          {a.detail && <p className="small detail-text">{a.detail.slice(0, 400)}{a.detail.length > 400 ? '…' : ''}</p>}
          <div className="actions">
            <button disabled={busy} title="lance une mission Devin de rédaction avec ce brief — relecture humaine obligatoire ensuite"
              onClick={() => rediger(a)}>rédiger avec Devin</button>
            {['approuvee', 'correction_demandee'].includes(a.lifecycle) && (
              <button className="ok" disabled={busy}
                title="integre l'article au projet source dans un worktree isole — analyse d'architecture incluse"
                onClick={() => integrer(a)}>intégrer au site</button>
            )}
            {!['approuvee', 'correction_demandee'].includes(a.lifecycle) && a.lifecycle !== 'rejetee' && (
              <span className="small dim">approuvez d'abord dans Validations pour intégrer</span>
            )}
          </div>
        </div>
      ))}
      {fusionnes.length > 0 && (
        <details className="archived">
          <summary className="small dim">versions fusionnées par déduplication ({fusionnes.length})</summary>
          {fusionnes.map(a => <div className="rec done" key={a.id}><span className="badge cancelled">fusionnée</span> {a.title}</div>)}
        </details>
      )}
      <div className="rec" style={{ borderStyle: 'dashed' }}>
        <p className="small dim" style={{ margin: 0 }}>
          <strong style={{ color: 'var(--text)' }}>Limites honnêtes de cet espace :</strong> le suivi de versions multiples,
          l'édition en ligne du contenu et le calendrier éditorial visuel ne sont pas encore implémentés —
          le contenu rédigé est relu dans les rapports de mission (écran Missions) avant intégration.
          La mesure des performances des articles publiés s'appuie sur le suivi GSC par page de la vue d'ensemble.
        </p>
      </div>
    </div>
  )
}
