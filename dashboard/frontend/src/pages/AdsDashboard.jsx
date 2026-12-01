import { useCallback, useEffect, useState } from 'react'
import { get, post } from '../api'

function money(micros, currency = 'EUR') {
  if (micros == null) return '—'
  return (micros / 1000000).toLocaleString('fr-FR', { style: 'currency', currency })
}

function percent(value) {
  if (value == null) return '—'
  return `${(value * 100).toLocaleString('fr-FR', { maximumFractionDigits: 2 })} %`
}

function number(value) {
  return (value ?? 0).toLocaleString('fr-FR')
}

function decimal(value, digits = 2) {
  if (value == null) return '—'
  return value.toLocaleString('fr-FR', { maximumFractionDigits: digits })
}

export default function AdsDashboard({ project }) {
  const [days, setDays] = useState(30)
  const [overview, setOverview] = useState(null)
  const [connection, setConnection] = useState(null)
  const [loading, setLoading] = useState(false)
  const [testing, setTesting] = useState(false)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    if (!project) return
    setLoading(true)
    setError('')
    try {
      const data = await get(`/api/projects/${encodeURIComponent(project)}/ads/overview?days=${days}`)
      setOverview(data)
    } catch (err) {
      setOverview(null)
      setError(err.message || 'lecture Google Ads impossible')
    } finally {
      setLoading(false)
    }
  }, [project, days])

  useEffect(() => { load() }, [load])

  async function testConnection() {
    setTesting(true)
    setError('')
    try {
      const result = await post(`/api/projects/${encodeURIComponent(project)}/ads/test-connection`, {})
      setConnection(result)
    } catch (err) {
      setConnection(null)
      setError(err.message || 'test de connexion impossible')
    } finally {
      setTesting(false)
    }
  }

  const summary = overview?.summary
  const customer = overview?.customer
  const blocked = overview?.status === 'blocked' || overview?.status === 'error'

  return (
    <div>
      <h2>Publicité Google Ads</h2>
      <p className="note">Lecture seule via l’API officielle Google Ads. Aucune campagne n’est créée, activée ou modifiée depuis cet écran.</p>

      <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'center', flexWrap: 'wrap', marginBottom: '1rem' }}>
        <button type="button" disabled={testing} onClick={testConnection}>
          {testing ? 'Test en cours…' : 'Tester la connexion Google Ads'}
        </button>
        <label>Période{' '}
          <select value={days} onChange={event => setDays(Number(event.target.value))}>
            <option value={7}>7 jours</option>
            <option value={30}>30 jours</option>
            <option value={90}>90 jours</option>
          </select>
        </label>
        <button type="button" disabled={loading} onClick={load}>{loading ? 'Chargement…' : 'Actualiser'}</button>
      </div>

      {connection && (
        <section className={connection.status === 'completed' ? 'card' : 'card warn'}>
          <h3>Test de connexion</h3>
          {connection.status === 'completed' ? (
            <p>Connexion réussie en lecture seule — {connection.accessible_count} compte accessible. Compte sélectionné : <strong>{connection.selected_customer_id || 'à configurer'}</strong></p>
          ) : (
            <p>Connexion non établie : {connection.reason || connection.selection_reason || 'cause inconnue'}</p>
          )}
        </section>
      )}

      {error && <p role="alert" className="ads-error">{error}</p>}
      {overview?.reason && <p role="status" className="note">{overview.reason}</p>}

      {customer && (
        <section className="card">
          <h3>Compte Google Ads</h3>
          <p><strong>{customer.name || 'Compte sans nom'}</strong> — {customer.customer_id}<br />
          <span className="dim">{customer.currency_code} · {customer.time_zone}</span></p>
        </section>
      )}

      {summary && (
        <>
          <h3>Performance {overview.period.start} → {overview.period.end}</h3>
          <div className="metrics-grid">
            <div className="metric"><span>Dépenses</span><strong>{money(summary.cost_micros, customer?.currency_code)}</strong></div>
            <div className="metric"><span>Impressions</span><strong>{number(summary.impressions)}</strong></div>
            <div className="metric"><span>Clics</span><strong>{number(summary.clicks)}</strong></div>
            <div className="metric"><span>CTR</span><strong>{percent(summary.ctr)}</strong></div>
            <div className="metric"><span>CPC moyen</span><strong>{money(summary.average_cpc_micros, customer?.currency_code)}</strong></div>
            <div className="metric"><span>Conversions</span><strong>{decimal(summary.conversions)}</strong></div>
            <div className="metric"><span>Coût / conversion</span><strong>{money(summary.cost_per_conversion_micros, customer?.currency_code)}</strong></div>
            <div className="metric"><span>ROAS</span><strong>{decimal(summary.roas)}</strong></div>
          </div>
          {overview.row_count === 0 && (
            <p className="note">La connexion et la requête Google Ads ont réussi, mais aucune ligne de performance n’existe sur cette période. Cela signifie généralement qu’il n’y a pas encore de campagne ou pas encore de diffusion mesurée — aucune donnée fictive n’est affichée.</p>
          )}
        </>
      )}

      {overview?.campaigns?.length > 0 && (
        <>
          <h3>Campagnes</h3>
          <table>
            <thead><tr><th>Campagne</th><th>Statut</th><th>Dépenses</th><th>Imp.</th><th>Clics</th><th>CTR</th><th>Conv.</th><th>ROAS</th></tr></thead>
            <tbody>
              {overview.campaigns.map(campaign => (
                <tr key={campaign.campaign_id}>
                  <td>{campaign.campaign_name}</td>
                  <td>{campaign.campaign_status}</td>
                  <td>{money(campaign.cost_micros, customer?.currency_code)}</td>
                  <td>{number(campaign.impressions)}</td>
                  <td>{number(campaign.clicks)}</td>
                  <td>{percent(campaign.ctr)}</td>
                  <td>{decimal(campaign.conversions)}</td>
                  <td>{decimal(campaign.roas)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      {overview?.daily?.length > 0 && (
        <>
          <h3>Évolution quotidienne</h3>
          <table>
            <thead><tr><th>Date</th><th>Dépenses</th><th>Imp.</th><th>Clics</th><th>CTR</th><th>Conv.</th></tr></thead>
            <tbody>
              {overview.daily.map(day => (
                <tr key={day.date}>
                  <td>{day.date}</td>
                  <td>{money(day.cost_micros, customer?.currency_code)}</td>
                  <td>{number(day.impressions)}</td>
                  <td>{number(day.clicks)}</td>
                  <td>{percent(day.ctr)}</td>
                  <td>{decimal(day.conversions)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      {!loading && !blocked && !overview && !error && <p>chargement…</p>}
    </div>
  )
}
