import { useState, useEffect } from 'react'
import { get } from '../api'

export default function Pages({ project }) {
  const [data, setData] = useState(null)
  useEffect(() => {
    if (project) get(`/api/projects/${project}/pages`).then(setData).catch(() => setData(null))
  }, [project])
  if (!data) return <p>chargement…</p>

  return (
    <div>
      <h2>Pages — période {data.period?.start} → {data.period?.end}</h2>
      <table>
        <thead><tr><th>Page</th><th>Imp.</th><th>Clics</th><th>CTR</th><th>Pos.</th></tr></thead>
        <tbody>
          {data.pages.map(p => (
            <tr key={p.page} className={p.impressions > 50 && p.ctr < 2 ? 'warn' : ''}>
              <td className="url">{p.page}</td>
              <td>{p.impressions}</td><td>{p.clicks}</td>
              <td>{p.ctr}%</td><td>{p.position ?? '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="note">Lignes surlignées : fortes impressions + CTR &lt; 2% = gaps de clics mesurés.</p>
    </div>
  )
}
