import { useState, useEffect } from 'react'
import { get } from '../api'
import { LineChart, Line, XAxis, YAxis, Tooltip, Legend, ResponsiveContainer } from 'recharts'

export default function Overview({ project }) {
  const [ov, setOv] = useState(null)
  const [ts, setTs] = useState(null)

  useEffect(() => {
    if (!project) return
    get(`/api/projects/${project}/overview`).then(setOv).catch(() => setOv(null))
    get(`/api/projects/${project}/timeseries`).then(setTs).catch(() => setTs(null))
  }, [project])

  if (!ov) return <p>chargement des données réelles…</p>

  return (
    <div>
      <h2>Vue d'ensemble — {project}</h2>
      <p className="note">{ov.periods['28']?.note}. Retard naturel GSC ~3 jours.</p>
      <div className="cards">
        {['7', '28', '90'].map(d => ov.periods[d] && (
          <div className="card" key={d}>
            <h3>{d} jours</h3>
            <div className="kpi">{ov.periods[d].clicks}<span>clics</span></div>
            <div className="sub">{ov.periods[d].impressions} impressions · CTR {ov.periods[d].ctr}% · pos. {ov.periods[d].position}</div>
          </div>
        ))}
      </div>
      {ts && ts.series.length > 0 && (
        <div className="chart">
          <h3>Performance quotidienne réelle (90 jours)</h3>
          <ResponsiveContainer width="100%" height={320}>
            <LineChart data={ts.series}>
              <XAxis dataKey="date" tickFormatter={d => d.slice(5)} fontSize={11} />
              <YAxis yAxisId="l" fontSize={11} />
              <YAxis yAxisId="r" orientation="right" fontSize={11} />
              <Tooltip />
              <Legend />
              <Line yAxisId="l" type="monotone" dataKey="clicks" stroke="#2563eb" name="clics" dot={false} />
              <Line yAxisId="r" type="monotone" dataKey="impressions" stroke="#94a3b8" name="impressions" dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  )
}
