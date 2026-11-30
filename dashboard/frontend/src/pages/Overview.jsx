import { useState, useEffect } from 'react'
import { get } from '../api'
import {
  LineChart, Line, XAxis, YAxis, Tooltip, Legend, ResponsiveContainer, ReferenceLine,
} from 'recharts'

// Delta colore : vert si amelioration, rouge si regression, neutre si nul/inconnu.
function Delta({ m, suffix = '%', invertLabel = false }) {
  if (!m || m.delta_pct === null || m.delta_pct === undefined) {
    return <span className="delta none">—</span>
  }
  if (m.improved === null) return <span className="delta none">0{suffix}</span>
  const cls = m.improved ? 'up' : 'down'
  const sign = m.delta_pct > 0 ? '+' : ''
  return <span className={`delta ${cls}`}>{sign}{m.delta_pct}{suffix}</span>
}

function Kpi({ label, m, unit = '', precisionNote }) {
  if (!m) return null
  const val = m.current ?? '—'
  return (
    <div className="card">
      <h3>{label}</h3>
      <div className="kpi">
        {typeof val === 'number' && unit ? `${val}${unit}` : val}
        <Delta m={m} />
      </div>
      <div className="sub">
        {m.previous !== null && m.previous !== undefined
          ? <>période préc. : {m.previous}{unit}</>
          : 'comparaison indisponible'}
        {precisionNote && <div className="dim small">{precisionNote}</div>}
      </div>
    </div>
  )
}

// Marqueur de mise en production sur le graphique : losange lime + infobulle native.
function DeployDot(props) {
  const { cx, cy, payload, deploys } = props
  if (!deploys || !payload) return null
  const dep = deploys.find(d => d.deployed_at === payload.date)
  if (!dep) return null
  return (
    <g>
      <polygon
        points={`${cx},${cy - 9} ${cx + 7},${cy} ${cx},${cy + 9} ${cx - 7},${cy}`}
        fill="#C2F785" stroke="#0C0E14" strokeWidth={1.5}
      >
        <title>{`${dep.deployed_at} — mise en production\n${dep.title}\n(portée : ${dep.scope_type}${dep.scope_value ? ` ${dep.scope_value}` : ''})`}</title>
      </polygon>
    </g>
  )
}

export default function Overview({ project }) {
  const [days, setDays] = useState('28')
  const [ov, setOv] = useState(null)
  const [ts, setTs] = useState(null)
  const [mv, setMv] = useState(null)
  const [acts, setActs] = useState(null)

  useEffect(() => {
    if (!project) return
    setOv(null)
    get(`/api/projects/${project}/overview?days=${days}`).then(setOv).catch(() => setOv(null))
    get(`/api/projects/${project}/timeseries`).then(setTs).catch(() => setTs(null))
    get(`/api/projects/${project}/seo-actions`).then(setActs).catch(() => setActs(null))
    if (days !== 'start') {
      get(`/api/projects/${project}/movers?days=${days}`).then(setMv).catch(() => setMv(null))
    } else {
      setMv(null)
    }
  }, [project, days])

  if (!ov) return <p>chargement des données réelles…</p>

  const publishedCount = acts?.actions?.length ?? 0
  const awaitingCount = acts?.actions?.filter(a =>
    Object.values(a.horizons).some(h => h.status === 'pending')).length ?? 0
  const engMissions = ov.studio?.engine_missions ?? {}
  const devMissions = ov.studio?.devin_missions ?? {}
  const missionsDone = (engMissions.completed ?? 0) + (devMissions.completed ?? 0)
  const missionsTotal =
    Object.values(engMissions).reduce((a, b) => a + b, 0) +
    Object.values(devMissions).reduce((a, b) => a + b, 0)
  const pendingRecs = ov.studio?.recommendations?.pending ?? 0

  const moversDays = days === 'start' ? null : days

  return (
    <div className="overview-v2">
      <div className="ov-head">
        <h2>Vue d'ensemble — {project}</h2>
        <div className="filters">
          {[['7', '7 jours'], ['28', '28 jours'], ['90', '90 jours'], ['start', 'depuis le début']].map(([v, l]) => (
            <button key={v} className={`filterbtn ${days === v ? 'active' : ''}`} onClick={() => setDays(v)}>{l}</button>
          ))}
        </div>
      </div>

      {ov.insufficient ? (
        <div className="gbox gbox-warning insufficient-box">
          <strong>En attente de résultats</strong>
          <div>
            {ov.message}. Le studio a démarré le {ov.studio_start} ; les données GSC arrivent
            avec ~3 jours de retard. Les filtres 7/28/90 jours restent consultables.
          </div>
        </div>
      ) : (
        <>
          <p className="note">
            {ov.window.start} → {ov.window.end} vs {ov.previous_window.start} → {ov.previous_window.end}.
            {' '}{ov.note}.
          </p>
          {ov.warnings?.map((w, i) => (
            <div className="gbox gbox-warning ov-warn" key={i}><strong>attention</strong><div>{w}</div></div>
          ))}

          {/* ---- statut du studio en un coup d'oeil ---- */}
          <div className="studio-strip">
            <div className="strip-item">
              <span className="strip-num">{missionsDone}<span className="dim small">/{missionsTotal}</span></span>
              <span className="strip-label">missions terminées</span>
            </div>
            <div className="strip-item">
              <span className="strip-num lime">{publishedCount}</span>
              <span className="strip-label">modifications en production</span>
            </div>
            <div className="strip-item">
              <span className="strip-num amber">{awaitingCount}</span>
              <span className="strip-label">en attente de résultats</span>
            </div>
            <div className="strip-item">
              <span className="strip-num">{pendingRecs}</span>
              <span className="strip-label">recommandations à valider</span>
            </div>
          </div>

          {/* ---- KPIs comparatifs ---- */}
          <div className="cards">
            <Kpi label="Clics" m={ov.metrics.clicks} />
            <Kpi label="Impressions" m={ov.metrics.impressions} />
            <Kpi label="CTR" m={ov.metrics.ctr} unit="%" />
            <Kpi label="Position moyenne" m={ov.metrics.position}
              precisionNote="plus bas = mieux" />
          </div>
        </>
      )}

      {/* ---- graphique long terme + marqueurs de production ---- */}
      {ts && ts.series.length > 0 && (
        <div className="chart">
          <h3>
            Performance quotidienne réelle — {ts.series.length} jours
            {publishedCount > 0
              ? ` — losanges lime = mises en production (survoler pour le détail)`
              : ' — aucune mise en production déclarée pour l\'instant'}
          </h3>
          <ResponsiveContainer width="100%" height={330}>
            <LineChart data={ts.series} margin={{ top: 8, right: 8, bottom: 4, left: 0 }}>
              <XAxis dataKey="date" tickFormatter={d => d.slice(5)} fontSize={10}
                interval={Math.max(1, Math.floor(ts.series.length / 14))} stroke="#81899B" />
              <YAxis yAxisId="l" fontSize={11} stroke="#81899B" width={36} />
              <YAxis yAxisId="r" orientation="right" fontSize={11} stroke="#81899B" width={44} />
              <Tooltip
                contentStyle={{ background: '#1C202C', border: '1px solid #3B4050', borderRadius: 8, fontSize: 12 }}
                labelStyle={{ color: '#EEF0F6' }}
              />
              <Legend />
              <Line yAxisId="l" type="monotone" dataKey="clicks" stroke="#C2F785" name="clics"
                dot={publishedCount ? <DeployDot deploys={acts.actions} /> : false}
                activeDot={{ r: 4 }} strokeWidth={2} />
              <Line yAxisId="r" type="monotone" dataKey="impressions" stroke="#8E7BCD" name="impressions"
                dot={false} strokeWidth={1.5} />
              {acts?.actions?.map(a => (
                <ReferenceLine key={a.recommendation_id} x={a.deployed_at} yAxisId="l"
                  stroke="#C2F785" strokeDasharray="3 4" strokeOpacity={0.45} />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* ---- actions en production et mesures avant/apres ---- */}
      <h3>Actions SEO réalisées — mesure avant/après</h3>
      {publishedCount === 0 ? (
        <div className="gbox gbox-info">
          <strong>En attente de résultats</strong>
          <div>
            Aucune modification n'a encore été déclarée « mise en production ». Quand vous déploierez
            une recommandation, marquez-la <em>published</em> depuis l'écran Validations en indiquant
            la date réelle de déploiement : ce tableau mesurera alors l'avant/après à J+7, J+14,
            J+28, J+60 et J+90 sur les données réelles. Rappel : une évolution observée après une
            modification reste une corrélation, pas une preuve de causalité.
          </div>
        </div>
      ) : (
        <table className="actions-table">
          <thead>
            <tr><th>action</th><th>déployée le</th><th>portée</th>
              {[7, 14, 28, 60, 90].map(h => <th key={h}>J+{h}</th>)}
            </tr>
          </thead>
          <tbody>
            {acts.actions.map(a => (
              <tr key={a.recommendation_id}>
                <td>{a.title}</td>
                <td className="mono small">{a.deployed_at}</td>
                <td className="small dim">{a.scope_type}{a.scope_value ? ` · ${a.scope_value.replace('https://vintalyze.fr', '')}` : ''}</td>
                {[7, 14, 28, 60, 90].map(h => {
                  const hz = a.horizons[String(h)]
                  if (hz.status === 'pending') {
                    return <td key={h} className="small dim">en attente<br />({hz.days_available}/{h} j)</td>
                  }
                  const dc = hz.delta_clicks_pct
                  const di = hz.delta_impressions_pct
                  return (
                    <td key={h} className="small">
                      {dc === null ? '—' : (
                        <>
                          <span className={`delta ${dc > 0 ? 'up' : dc < 0 ? 'down' : 'none'}`}>
                            {dc > 0 ? '+' : ''}{dc}% clics
                          </span><br />
                          <span className={`delta ${di > 0 ? 'up' : di < 0 ? 'down' : 'none'}`}>
                            {di > 0 ? '+' : ''}{di}% impr.
                          </span>
                        </>
                      )}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {/* ---- mots-cles en mouvement ---- */}
      {moversDays && mv && (
        <>
          <h3>Mots-clés en mouvement — {moversDays} jours vs période précédente</h3>
          <p className="note">
            seuil anti-bruit : au moins {mv.threshold} impressions sur une des deux périodes. {mv.note}.
          </p>
          <div className="movers-grid">
            <div>
              <h3 className="mv-up">en progression</h3>
              {mv.progression.length === 0
                ? <p className="dim small">aucune progression significative sur la période</p>
                : (
                  <table>
                    <thead><tr><th>requête</th><th>clics</th><th>impr.</th><th>pos.</th></tr></thead>
                    <tbody>
                      {mv.progression.map(m => (
                        <tr key={m.query}>
                          <td>{m.query}</td>
                          <td className="mono small">{m.prev_clicks} → <strong>{m.clicks}</strong></td>
                          <td className="mono small">
                            <span className="delta up">+{m.delta_impressions}</span>
                          </td>
                          <td className="mono small">{m.prev_position ?? '—'} → {m.position ?? '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
            </div>
            <div>
              <h3 className="mv-down">en régression</h3>
              {mv.regression.length === 0
                ? <p className="dim small">aucune régression significative sur la période</p>
                : (
                  <table>
                    <thead><tr><th>requête</th><th>clics</th><th>impr.</th><th>pos.</th></tr></thead>
                    <tbody>
                      {mv.regression.map(m => (
                        <tr key={m.query}>
                          <td>{m.query}</td>
                          <td className="mono small">{m.prev_clicks} → <strong>{m.clicks}</strong></td>
                          <td className="mono small">
                            <span className="delta down">{m.delta_impressions}</span>
                          </td>
                          <td className="mono small">{m.prev_position ?? '—'} → {m.position ?? '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
            </div>
          </div>
        </>
      )}
    </div>
  )
}
