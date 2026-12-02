import { useState, useEffect } from 'react'
import { get, post } from '../api'
import {
  LineChart, Line, XAxis, YAxis, Tooltip, Legend, ResponsiveContainer, ReferenceLine, ReferenceDot,
} from 'recharts'

// Delta colore : vert si amelioration, rouge si regression, neutre si nul/inconnu.
function Delta({ m, suffix = '%' }) {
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

// Verdict d'une action : mesure en cours / positif / neutre / negatif,
// base sur l'horizon complet le plus long disponible — jamais au-dela des donnees.
function actionVerdict(action) {
  const hs = action.horizons || {}
  let best = null
  for (const h of [90, 60, 28, 14, 7]) {
    const hz = hs[String(h)]
    if (hz && hz.status === 'complete') { best = { h, ...hz }; break }
  }
  if (!best) {
    const h7 = hs['7']
    const progress = h7 ? `${h7.days_available}/7 j` : null
    return { state: 'mesure', label: 'mesure en cours', progress }
  }
  const d = best.delta_clicks_pct !== null ? best.delta_clicks_pct : best.delta_impressions_pct
  if (d === null || d === undefined) return { state: 'neutre', label: `J+${best.h} mesuré — indéterminé`, horizon: best.h }
  const state = d > 5 ? 'positif' : d < -5 ? 'negatif' : 'neutre'
  return { state, label: `J+${best.h} : ${d > 0 ? '+' : ''}${d}%`, horizon: best.h, delta: d }
}

const VERDICT_COLORS = { positif: '#C2F785', neutre: '#E3B341', negatif: '#F77', mesure: '#5A6274' }

// losange flottant rendu par ReferenceDot — positionne par recharts meme sans
// donnees sur la date, contrairement aux dots de la ligne qui exigent une valeur
function VerdictDiamond(props) {
  const { cx, cy, dep, offsetIndex = 0 } = props
  if (cx === undefined || cy === undefined) return null
  const v = actionVerdict(dep)
  const color = VERDICT_COLORS[v.state]
  const y = cy + offsetIndex * 10
  return (
    <polygon
      points={`${cx},${y - 7} ${cx + 6},${y} ${cx},${y + 7} ${cx - 6},${y}`}
      fill={v.state === 'mesure' ? 'rgba(12,14,20,.85)' : color} stroke={color} strokeWidth={1.8}
      style={{ cursor: 'pointer' }}
    >
      <title>{`${dep.deployed_at} — ${dep.title}
${v.state === 'mesure' ? 'mesure en cours' + (v.progress ? ` (${v.progress} vers J+7)` : '') : `verdict ${v.label} clics`}
portée : ${dep.scope_type}`}</title>
    </polygon>
  )
}

// moyenne mobile sur les clics/impressions — calculee sur la serie COMPLETE
// avant decoupage, pour que les premieres valeurs de la fenetre soient correctes.
function withMovingAverage(series, n) {
  return series.map((r, i) => {
    const out = { ...r }
    for (const key of ['clicks', 'impressions']) {
      const chunk = series.slice(Math.max(0, i - n + 1), i + 1)
      const vals = chunk.map(c => c[key]).filter(v => v !== null && v !== undefined)
      out[`ma${n}_${key}`] = vals.length ? Math.round(10 * vals.reduce((a, b) => a + b, 0) / vals.length) / 10 : null
    }
    return out
  })
}

function addDays(iso, n) {
  const d = new Date(iso + 'T00:00:00Z')
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}

// Detail d'une action : mission liee, modifications, preuves chiffrees.
function ActionDrawer({ action, onClose }) {
  const [mission, setMission] = useState(null)
  useEffect(() => {
    setMission(null)
    if (action.mission_id) {
      get(`/api/missions/${action.mission_id}`).then(setMission).catch(() => setMission(null))
    }
  }, [action.recommendation_id])
  return (
    <div className="drawer action-drawer">
      <div className="drawer-head">
        <strong>{action.title}</strong>
        <button className="link" onClick={onClose}>fermer</button>
      </div>
      <div className="drawer-grid">
        <div>
          <h3>Action</h3>
          <p className="small">{action.detail || 'pas de detail enregistre'}</p>
          <p className="small dim">
            type : {action.action_type} · déployée le {action.deployed_at} · portée : {action.scope_type}
            {action.scope_value ? ` (${action.scope_value})` : ''}
          </p>
        </div>
        <div>
          <h3>Mission d'origine</h3>
          {!action.mission_id && <p className="small dim">aucune mission liée — recommandation créée hors mission moteur</p>}
          {action.mission_id && !mission && <p className="small dim">chargement…</p>}
          {mission && (
            <>
              <p className="small mono">{action.mission_id}</p>
              <p className="small dim">statut : {mission.mission.status} · démarrée le {mission.mission.started_at?.slice(0, 10)}</p>
              <table className="mini-table">
                <thead><tr><th>étape</th><th>statut</th></tr></thead>
                <tbody>
                  {mission.steps.map(s => (
                    <tr key={s.step}><td className="small">{s.step}</td>
                      <td><span className={`badge ${s.status}`}>{s.status}</span></td></tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
        </div>
      </div>
      <h3>Preuves chiffrées — avant/après réel</h3>
      <table className="mini-table">
        <thead><tr><th>horizon</th><th>clics avant → après</th><th>impressions avant → après</th><th>état</th></tr></thead>
        <tbody>
          {[7, 14, 28, 60, 90].map(h => {
            const hz = action.horizons[String(h)]
            return (
              <tr key={h}>
                <td className="mono small">J+{h}</td>
                {hz.status === 'complete' ? (
                  <>
                    <td className="mono small">{hz.before.clicks} → {hz.after.clicks}
                      {hz.delta_clicks_pct !== null && <span className={`delta ${hz.delta_clicks_pct > 0 ? 'up' : hz.delta_clicks_pct < 0 ? 'down' : 'none'}`}>{hz.delta_clicks_pct > 0 ? '+' : ''}{hz.delta_clicks_pct}%</span>}
                    </td>
                    <td className="mono small">{hz.before.impressions} → {hz.after.impressions}
                      {hz.delta_impressions_pct !== null && <span className={`delta ${hz.delta_impressions_pct > 0 ? 'up' : hz.delta_impressions_pct < 0 ? 'down' : 'none'}`}>{hz.delta_impressions_pct > 0 ? '+' : ''}{hz.delta_impressions_pct}%</span>}
                    </td>
                    <td className="small dim">mesuré</td>
                  </>
                ) : (
                  <><td className="small dim" colSpan={2}>en attente de résultats ({hz.days_available}/{h} jours couverts)</td>
                    <td className="small dim">en attente</td></>
                )}
              </tr>
            )
          })}
        </tbody>
      </table>
      <p className="small dim">corrélation observée — pas une preuve de causalité (saisonnalité, concurrence, modifications simultanées).</p>
    </div>
  )
}

export default function Overview({ project }) {
  const [days, setDays] = useState('28')
  const [ov, setOv] = useState(null)
  const [ts, setTs] = useState(null)
  const [mv, setMv] = useState(null)
  const [acts, setActs] = useState(null)
  const [trend, setTrend] = useState(0) // 0=off, 7, 28
  const [openAction, setOpenAction] = useState(null)
  const [refreshing, setRefreshing] = useState(false)
  const [refreshMessage, setRefreshMessage] = useState(null)
  const [revision, setRevision] = useState(0)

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
  }, [project, days, revision])

  async function refreshGsc() {
    if (refreshing) return
    setRefreshing(true)
    setRefreshMessage(null)
    try {
      const result = await post(`/api/projects/${encodeURIComponent(project)}/gsc/refresh`, {})
      setRefreshMessage(result.ok
        ? 'Search Console actualisée — ' + Object.values(result.results || {}).reduce((n, x) => n + (x.rows || 0), 0) + ' lignes reçues.'
        : 'Actualisation incomplète : ' + (result.error || 'collecte non confirmée'))
      setRevision(n => n + 1)
      window.dispatchEvent(new CustomEvent('workplan-changed'))
    } catch (e) { setRefreshMessage('Actualisation impossible : ' + e.message) }
    finally { setRefreshing(false) }
  }

  const refreshControl = <div>
    <button className="ok" disabled={refreshing} onClick={refreshGsc}>{refreshing ? 'Actualisation Search Console…' : 'Actualiser Google Search Console'}</button>
    {refreshMessage && <p className="small" role="status">{refreshMessage}</p>}
  </div>

  if (!ov) return <div><h2>Résultats — {project}</h2>{refreshControl}<p className="dim">Données en chargement ou indisponibles. Vous pouvez lancer une collecte réelle.</p></div>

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
  const studioStart = ov.studio?.studio_start ?? null

  // synchronisation filtre <-> graphique : la serie affichee correspond a la fenetre
  // du filtre (completee jusqu'a la date de demarrage du studio si elle la depasse,
  // pour que le marqueur soit visible — les jours sans donnees restent vides, honnetement)
  let chartSeries = []
  if (ts?.series?.length) {
    let enriched = ts.series
    if (trend) enriched = withMovingAverage(enriched, trend)
    if (!ov.insufficient && ov.window) {
      chartSeries = enriched.filter(r => r.date >= ov.window.start && r.date <= ov.window.end)
    } else {
      chartSeries = enriched
    }
    // l'axe s'etend jusqu'au marqueur le plus recent (debut studio OU deploiement)
    // meme sans donnees GSC sur ces jours — sinon les losanges de deploiement
    // restent invisibles en attendant le retard de 2-3 jours de la Search Console
    if (chartSeries.length) {
      const maxDeploy = acts?.actions?.length
        ? acts.actions.map(a => a.deployed_at).sort().reverse()[0]
        : null
      const padTarget = [studioStart, maxDeploy].filter(Boolean).sort().reverse()[0]
      if (padTarget) {
        const last = chartSeries[chartSeries.length - 1].date
        if (padTarget > last) {
          let d = last
          const padded = [...chartSeries]
          while (d < padTarget) {
            d = addDays(d, 1)
            padded.push({ date: d, clicks: null, impressions: null })
          }
          chartSeries = padded
        }
      }
    }
  }

  const moversDays = days === 'start' ? null : days

  return (
    <div className="overview-v2">
      <div className="ov-head">
        <h2>Vue d'ensemble — {project}</h2>
        {refreshControl}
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

          <div className="cards">
            <Kpi label="Clics" m={ov.metrics.clicks} />
            <Kpi label="Impressions" m={ov.metrics.impressions} />
            <Kpi label="CTR" m={ov.metrics.ctr} unit="%" />
            <Kpi label="Position moyenne" m={ov.metrics.position} precisionNote="plus bas = mieux" />
          </div>
        </>
      )}

      {chartSeries.length > 0 && (
        <div className="chart">
          <div className="chart-head">
            <h3>
              Performance quotidienne réelle
              {!ov.insufficient && ov.window ? ` — fenêtre ${ov.window.start} → ${ov.window.end}` : ` — ${ts.series.length} jours`}
            </h3>
            <div className="trend-toggle">
              <span className="small dim">tendance lissée :</span>
              {[[0, 'off'], [7, '7 j'], [28, '28 j']].map(([v, l]) => (
                <button key={v} className={`filterbtn small-btn ${trend === v ? 'active' : ''}`}
                  onClick={() => setTrend(v)}>{l}</button>
              ))}
            </div>
          </div>
          <ResponsiveContainer width="100%" height={330}>
            <LineChart data={chartSeries} margin={{ top: 8, right: 8, bottom: 4, left: 0 }}>
              <XAxis dataKey="date" tickFormatter={d => d.slice(5)} fontSize={10}
                interval={Math.max(0, Math.floor(chartSeries.length / 16))} stroke="#81899B" />
              <YAxis yAxisId="l" fontSize={11} stroke="#81899B" width={36} />
              <YAxis yAxisId="r" orientation="right" fontSize={11} stroke="#81899B" width={44} />
              <Tooltip
                contentStyle={{ background: '#1C202C', border: '1px solid #3B4050', borderRadius: 8, fontSize: 12 }}
                labelStyle={{ color: '#EEF0F6' }}
              />
              <Legend />
              <Line yAxisId="l" type="monotone" dataKey="clicks" stroke="#C2F785" name="clics"
                dot={false}
                activeDot={{ r: 4 }} strokeWidth={trend ? 1 : 2} strokeOpacity={trend ? 0.45 : 1} connectNulls={false} />
              <Line yAxisId="r" type="monotone" dataKey="impressions" stroke="#8E7BCD" name="impressions"
                dot={false} strokeWidth={1.5} strokeOpacity={trend ? 0.4 : 1} connectNulls={false} />
              {trend > 0 && (
                <>
                  <Line yAxisId="l" type="monotone" dataKey={`ma${trend}_clicks`} stroke="#C2F785"
                    name={`tendance clics (${trend} j)`} dot={false} strokeWidth={2.5} connectNulls />
                  <Line yAxisId="r" type="monotone" dataKey={`ma${trend}_impressions`} stroke="#D6CAFF"
                    name={`tendance impressions (${trend} j)`} dot={false} strokeWidth={2} strokeDasharray="6 3" connectNulls />
                </>
              )}
              {acts?.actions?.map(a => (
                <ReferenceLine key={a.recommendation_id} x={a.deployed_at} yAxisId="l"
                  stroke="#C2F785" strokeDasharray="3 4" strokeOpacity={0.45} />
              ))}
              {(() => {
                const maxClicks = Math.max(1, ...chartSeries.map(r => r.clicks || 0))
                const topY = maxClicks * 1.06
                const byDay = {}
                ;(acts?.actions || []).forEach(a => { (byDay[a.deployed_at] = byDay[a.deployed_at] || []).push(a) })
                return (acts?.actions || []).map(a => {
                  const idx = byDay[a.deployed_at].indexOf(a)
                  return (
                    <ReferenceDot key={'dep' + a.recommendation_id} x={a.deployed_at} y={topY} yAxisId="l"
                      shape={<VerdictDiamond dep={a} offsetIndex={idx} />} />
                  )
                })
              })()}
              {studioStart && chartSeries.some(r => r.date >= studioStart) && (
                <ReferenceLine x={studioStart} yAxisId="l" stroke="#A391FF" strokeWidth={2}
                  label={{ value: 'début studio', fill: '#A391FF', fontSize: 11, position: 'insideTopRight' }} />
              )}
            </LineChart>
          </ResponsiveContainer>
          <p className="small dim chart-legend-note">
            ligne violette verticale = début d'utilisation du studio{studioStart ? ` (${studioStart})` : ''}
            {publishedCount > 0
              ? ' · losanges = mises en production, colorés selon le verdict mesuré (survoler pour le détail)'
              : ' · aucune mise en production déclarée pour l\'instant'}
          </p>
          {publishedCount > 0 && (
            <div className="verdict-strip">
              {(['positif', 'neutre', 'negatif', 'mesure']).map(state => {
                const n = acts.actions.filter(a => actionVerdict(a).state === state).length
                if (!n) return null
                const labels = { positif: 'positive(s)', neutre: 'neutre(s)', negatif: 'en régression', mesure: 'en cours de mesure' }
                return (
                  <span key={state} className="verdict-chip" style={{ borderColor: VERDICT_COLORS[state], color: VERDICT_COLORS[state] }}>
                    {n} {labels[state]}
                  </span>
                )
              })}
              <span className="small dim verdict-note">corrélation observée — pas une preuve de causalité</span>
            </div>
          )}
        </div>
      )}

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
        <>
          <p className="small dim">cliquer sur une action pour voir sa mission, ses modifications et ses preuves</p>
          <table className="actions-table clickable">
            <thead>
              <tr><th>action</th><th>déployée le</th><th>portée</th>
                {[7, 14, 28, 60, 90].map(h => <th key={h}>J+{h}</th>)}
              </tr>
            </thead>
            <tbody>
              {acts.actions.map(a => (
                <tr key={a.recommendation_id}
                  className={openAction === a.recommendation_id ? 'row-open' : ''}
                  onClick={() => setOpenAction(openAction === a.recommendation_id ? null : a.recommendation_id)}>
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
          {openAction !== null && acts.actions.find(a => a.recommendation_id === openAction) && (
            <ActionDrawer action={acts.actions.find(a => a.recommendation_id === openAction)}
              onClose={() => setOpenAction(null)} />
          )}
        </>
      )}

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
                          <td className="mono small"><span className="delta up">+{m.delta_impressions}</span></td>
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
                          <td className="mono small"><span className="delta down">{m.delta_impressions}</span></td>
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
