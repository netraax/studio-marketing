import { useState, useEffect } from 'react'
import { get } from '../api'

export default function Opportunities({ project }) {
  const [data, setData] = useState(null)
  useEffect(() => {
    if (project) get(`/api/projects/${project}/opportunities`).then(setData).catch(() => setData(null))
  }, [project])
  if (!data) return <p>chargement…</p>

  return (
    <div>
      <h2>Opportunités scorées</h2>
      <p className="note">Méthodologie : {data.methodology}</p>
      {data.opportunities.length === 0 && <p>aucune opportunité enregistrée — lancer une mission.</p>}
      <table>
        <thead><tr><th>Score</th><th>Type</th><th>Requête</th><th>Page</th><th>Confiance</th><th>Statut</th></tr></thead>
        <tbody>
          {data.opportunities.map(o => (
            <tr key={o.id}>
              <td><strong>{o.score}</strong></td>
              <td>{o.type}</td>
              <td>{o.query}</td>
              <td className="url small">{o.page_url}</td>
              <td>{o.confidence}</td>
              <td><span className={`badge ${o.status}`}>{o.status}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
