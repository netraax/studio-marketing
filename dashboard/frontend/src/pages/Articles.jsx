import { useState, useEffect } from 'react'
import { get } from '../api'

export default function Articles({ project }) {
  const [recs, setRecs] = useState(null)
  useEffect(() => {
    if (project) get(`/api/projects/${project}/recommendations`).then(setRecs).catch(() => setRecs(null))
  }, [project])
  if (!recs) return <p>chargement…</p>

  const articles = recs.recommendations.filter(r => r.action_type === 'new_article')
  return (
    <div>
      <h2>Articles</h2>
      <p className="note">Aucun article rédigé ou publié à ce jour — état réel honnête.
      Ci-dessous : les articles proposés par les missions (statut de validation inclus).</p>
      {articles.length === 0 && <p>aucun article proposé.</p>}
      {articles.map(a => (
        <div className="rec" key={a.id}>
          <div className="rec-head">
            <span className={`prio ${a.priority}`}>{a.priority}</span>
            <strong>{a.title}</strong>
            <span className={`badge ${a.validation_status}`}>{a.validation_status}</span>
          </div>
          <p>{a.detail}</p>
        </div>
      ))}
    </div>
  )
}
