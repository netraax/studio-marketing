import { useState, useEffect } from 'react'
import { get } from '../api'

export default function Missions({ project }) {
  const [data, setData] = useState(null)
  const [detail, setDetail] = useState(null)

  useEffect(() => {
    if (project) get(`/api/projects/${project}/missions`).then(setData).catch(() => setData(null))
  }, [project])
  if (!data) return <p>chargement…</p>

  return (
    <div>
      <h2>Missions — historique réel</h2>
      <table>
        <thead><tr><th>Mission</th><th>Début</th><th>Statut</th><th></th></tr></thead>
        <tbody>
          {data.missions.map(m => (
            <tr key={m.mission_id}>
              <td className="mono small">{m.mission_id}</td>
              <td>{m.started_at?.slice(0, 16).replace('T', ' ')}</td>
              <td><span className={`badge ${m.status}`}>{m.status}</span></td>
              <td><button onClick={() => get(`/api/missions/${m.mission_id}`).then(setDetail)}>étapes</button></td>
            </tr>
          ))}
        </tbody>
      </table>
      {detail && (
        <div className="drawer">
          <h3>Étapes — {detail.mission.mission_id}</h3>
          <table>
            <thead><tr><th>Étape</th><th>Statut</th><th>Nature données</th></tr></thead>
            <tbody>
              {detail.steps.map(s => (
                <tr key={s.step}>
                  <td>{s.step}</td>
                  <td><span className={`badge ${s.status}`}>{s.status}</span></td>
                  <td className={s.data_nature === 'fixture' ? 'warn-text' : ''}>{s.data_nature}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <button onClick={() => setDetail(null)}>fermer</button>
        </div>
      )}
    </div>
  )
}
