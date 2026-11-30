import { useState, useEffect } from 'react'
import { get } from '../api'

function PosBadge({ pos }) {
  if (pos == null) return <>—</>
  const band = pos <= 3 ? 'top3' : pos <= 10 ? 'top10' : pos <= 20 ? 'top20' : 'deep'
  const label = pos <= 3 ? 'Top 3' : pos <= 10 ? 'Top 10' : pos <= 20 ? 'Top 20' : 'loin'
  return <span className={`posbadge ${band}`} title={label}>{pos}</span>
}

export default function Keywords({ project }) {
  const [data, setData] = useState(null)
  useEffect(() => {
    if (project) get(`/api/projects/${project}/keywords`).then(setData).catch(() => setData(null))
  }, [project])
  if (!data) return <p>chargement…</p>
  if (!data.keywords.length) return <p>aucune donnée réelle collectée pour ce projet.</p>

  return (
    <div>
      <h2>Mots-clés — période {data.period?.start} → {data.period?.end}</h2>
      <p className="note">{data.total} requêtes distinctes. Position pondérée par impressions (jamais moyenne de moyennes). ⚠ = cannibalisation (plusieurs pages).</p>
      <table>
        <thead><tr><th>Requête</th><th>Imp.</th><th>Clics</th><th>CTR</th><th>Pos.</th><th>Pages</th></tr></thead>
        <tbody>
          {data.keywords.map(k => (
            <tr key={k.query} className={k.cannibalization ? 'warn' : ''}>
              <td>{k.query}{k.cannibalization && ' ⚠'}</td>
              <td>{k.impressions}</td><td>{k.clicks}</td>
              <td>{k.ctr}%</td><td><PosBadge pos={k.position} /></td>
              <td className="dim">{k.pages.length}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
