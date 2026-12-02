import { useCallback, useEffect, useRef, useState } from 'react'
import { get, post, put } from '../api'
import AdsPreview from './AdsPreview'
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Legend } from 'recharts'

function moneyMicros(micros, currency = 'EUR') {
  if (micros == null) return '—'
  return (micros / 1000000).toLocaleString('fr-FR', { style: 'currency', currency })
}
function moneyMinor(minor, currency = 'EUR') {
  if (minor == null) return '—'
  return (minor / 100).toLocaleString('fr-FR', { style: 'currency', currency })
}
function percent(value) {
  if (value == null) return '—'
  return `${(value * 100).toLocaleString('fr-FR', { maximumFractionDigits: 2 })} %`
}
function number(value) { return (value ?? 0).toLocaleString('fr-FR') }
function decimal(value, digits = 2) { return value == null ? '—' : value.toLocaleString('fr-FR', { maximumFractionDigits: digits }) }

function Metric({ label, value }) {
  return <div className="metric"><span>{label}</span><strong>{value}</strong></div>
}

function PerformanceChart({ rows }) {
  if (!rows?.length) return null
  const data = rows.map(row => ({ ...row, depenses: row.cost_micros / 1000000 }))
  return <div className="chart" style={{ height: 280, marginBottom: '1rem' }}>
    <ResponsiveContainer width="100%" height="100%">
      <LineChart data={data} margin={{ top: 8, right: 12, bottom: 4, left: 0 }}>
        <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
        <XAxis dataKey="date" interval={Math.max(0, Math.floor(data.length / 12))} />
        <YAxis yAxisId="left" />
        <YAxis yAxisId="right" orientation="right" />
        <Tooltip formatter={(value, name) => name === 'Dépenses' ? [`${Number(value).toLocaleString('fr-FR')} €`, name] : [number(value), name]} />
        <Legend />
        <Line yAxisId="left" type="monotone" dataKey="clicks" name="Clics" stroke="#2563eb" dot={false} />
        <Line yAxisId="left" type="monotone" dataKey="impressions" name="Impressions" stroke="#64748b" dot={false} />
        <Line yAxisId="right" type="monotone" dataKey="depenses" name="Dépenses" stroke="#dc2626" dot={false} />
      </LineChart>
    </ResponsiveContainer>
  </div>
}

export default function AdsDashboard({ project, projectName, siteUrl }) {
  const [tab, setTab] = useState('performance')
  const [days, setDays] = useState(30)
  const [campaignId, setCampaignId] = useState('')
  const [overview, setOverview] = useState(null)
  const [keywords, setKeywords] = useState(null)
  const [drafts, setDrafts] = useState(null)
  const [profitability, setProfitability] = useState(null)
  const [analysis, setAnalysis] = useState(null)
  const analysisRequest = useRef(0)
  const analysisKey = `${project}|${days}|${campaignId}`
  const currentAnalysis = analysis?.key === analysisKey ? analysis.result : null
  const [loading, setLoading] = useState(false)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [resumeDraft, setResumeDraft] = useState(null)
  const [creationDraft, setCreationDraft] = useState(null)
  const [ownerToken, setOwnerToken] = useState('')
  const [statusAction, setStatusAction] = useState(null)
  useEffect(() => { setCreationDraft(null); setStatusAction(null); setOwnerToken('') }, [project])

  const encoded = encodeURIComponent(project || '')
  const loadPerformance = useCallback(async () => {
    if (!project) return
    setLoading(true); setError('')
    try {
      const query = new URLSearchParams({ days: String(days) })
      if (campaignId) query.set('campaign_id', campaignId)
      setOverview(await get(`/api/projects/${encoded}/ads/overview?${query}`))
    } catch (err) {
      setOverview(null); setError(err.message || 'lecture des performances impossible')
    } finally { setLoading(false) }
  }, [project, encoded, days, campaignId])

  const loadResearch = useCallback(async () => {
    if (!project) return
    try { setKeywords(await get(`/api/projects/${encoded}/ads/keywords`)) } catch (err) { setError(err.message) }
  }, [project, encoded])

  const loadDrafts = useCallback(async () => {
    if (!project) return
    try { setDrafts(await get(`/api/projects/${encoded}/ads/drafts`)) } catch (err) { setError(err.message) }
  }, [project, encoded])

  const loadProfitability = useCallback(async () => {
    if (!project) return
    try { setProfitability(await get(`/api/projects/${encoded}/ads/profitability?days=${days}`)) } catch (err) { setError(err.message) }
  }, [project, encoded, days])

  const loadAnalysis = useCallback(async () => {
    if (!project) return
    const request = ++analysisRequest.current
    const query = new URLSearchParams({ days: String(days) })
    if (campaignId) query.set('campaign_id', campaignId)
    setAnalysis(null)
    try {
      const result = await get(`/api/projects/${encoded}/ads/analysis?${query}`)
      if (request === analysisRequest.current) setAnalysis({ key: analysisKey, result })
    } catch (err) { if (request === analysisRequest.current) setError(err.message) }
  }, [project, encoded, days, campaignId, analysisKey])

  useEffect(() => { loadPerformance() }, [loadPerformance])
  useEffect(() => { loadResearch(); loadDrafts(); loadProfitability(); loadAnalysis() }, [loadResearch, loadDrafts, loadProfitability, loadAnalysis])

  async function run(action, label, after) {
    setBusy(label); setError(''); setNotice('')
    try {
      const result = await action()
      if (result?.status === 'blocked') setNotice(`Bloqué : ${(result.reasons || [result.reason || result.error]).filter(Boolean).join(' · ')}`)
      else if (result?.status === 'status_change_uncertain') setError('Statut distant incertain : vérifiez Google Ads immédiatement. La campagne peut diffuser.')
      else if (result?.status === 'enabled') setNotice('Campagne activée sur Google Ads. La diffusion dépend de Google et peut entraîner des dépenses.')
      else if (result?.status === 'paused') setNotice('Mise en pause confirmée par Google Ads.')
      else if (result?.status === 'creation_uncertain') setError('Résultat distant incertain : vérifiez Google Ads avant tout nouvel envoi.')
      else if (result?.status === 'created_paused') setNotice('Campagne créée en pause sur Google Ads. Aucune activation effectuée.')
      else if (result?.status === 'validate_only_ok') setNotice('Validation Google Ads réussie, aucune ressource créée.')
      else if (result?.status === 'error') setError(result.error || result.reason || 'opération en erreur')
      else setNotice('Opération terminée — données réelles persistées.')
      if (after) await after(result)
    } catch (err) { setError(err.message || 'opération impossible') }
    finally { setBusy('') }
  }

  const sync = () => run(async () => post(`/api/projects/${encoded}/ads/sync?days=${days}`, {}), 'sync', async () => { await loadPerformance(); await loadAnalysis() })
  const refreshKeywords = () => run(async () => post(`/api/projects/${encoded}/ads/keywords/refresh`, {}), 'keywords', loadResearch)
  const persistAnalysis = () => run(async () => post(`/api/projects/${encoded}/ads/analysis/recommendations?${new URLSearchParams({ days: String(days), ...(campaignId ? { campaign_id: campaignId } : {}) })}`, {}), 'analysis', null)
  const recommendKeyword = keyword => run(async () => post(`/api/projects/${encoded}/ads/keywords/recommendations`, { keywords: [keyword] }), 'reco', null)

  async function saveDraft(payload, campaign) {
    const body = { draft: payload, expected_version: campaign?.version || 0 }
    const result = campaign?.campaign_id
      ? await put(`/api/projects/${encoded}/ads/drafts/${encodeURIComponent(campaign.campaign_id)}`, body)
      : await post(`/api/projects/${encoded}/ads/drafts`, body)
    await loadDrafts()
    return result
  }

  function review(campaign, decision) {
    const reason = window.prompt(decision === 'reviewed_local'
      ? 'Motif de validation locale (aucune campagne ne sera activée) :'
      : 'Motif de rejet ou demande de révision :')
    if (!reason || reason.trim().length < 5) return
    run(async () => post(`/api/projects/${encoded}/ads/drafts/${encodeURIComponent(campaign.campaign_id)}/review`, {
      version: campaign.version, digest: campaign.digest, decision, reason: reason.trim(),
    }), 'review', loadDrafts)
  }

  function submitCreation(event) {
    event.preventDefault()
    const d = creationDraft
    if (!d || !ownerToken || busy || !drafts?.policy?.write_enabled) return
    const token = ownerToken
    setOwnerToken('')
    setCreationDraft(null)
    run(() => post(`/api/projects/${encoded}/ads/drafts/${encodeURIComponent(d.campaign_id)}/create`, {
      validate_only: false, confirm_creation: true,
      version: d.version, digest: d.digest, owner_token: token,
    }), 'create', loadDrafts)
  }

  function openStatus(d, action) {
    setCreationDraft(null)
    setOwnerToken('')
    setStatusAction({ draft: d, action })
  }

  function submitStatus(event) {
    event.preventDefault()
    if (!statusAction || ownerToken.length < 32 || busy || !drafts?.policy?.write_enabled) return
    const { draft: d, action } = statusAction
    const token = ownerToken
    setOwnerToken('')
    setStatusAction(null)
    run(() => post(`/api/projects/${encoded}/ads/drafts/${encodeURIComponent(d.campaign_id)}/status`, {
      action, confirm: true, version: d.version, digest: d.digest, owner_token: token,
    }), 'status', loadDrafts)
  }

  function simulate(d) {
    run(() => post(`/api/projects/${encoded}/ads/drafts/${encodeURIComponent(d.campaign_id)}/create`, {
      validate_only: true, version: d.version, digest: d.digest,
    }), 'simulate', loadDrafts)
  }

  const summary = overview?.summary
  const customer = overview?.customer || {}
  const currency = customer.currency_code || 'EUR'
  const tabs = [['performance', 'Performance'], ['research', 'Recherche'], ['assistant', 'Assistant'], ['drafts', 'Brouillons'], ['profitability', 'Rentabilité']]

  return <div>
    <h2>Publicité Google Ads</h2>
    <p className="note">Les brouillons restent locaux. La création distante exige une autorisation d’écriture et une confirmation du propriétaire ; aucune activation automatique.</p>
    <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap', marginBottom: '1rem' }}>
      {tabs.map(([key, label]) => <button key={key} className={tab === key ? 'active' : ''} onClick={() => setTab(key)}>{label}</button>)}
    </div>
    {error && <p role="alert" className="ads-error">{error}</p>}
    {notice && <p role="status" className="note">{notice}</p>}

    {tab === 'performance' && <>
      <div style={{ display: 'flex', gap: '.75rem', alignItems: 'center', flexWrap: 'wrap', marginBottom: '1rem' }}>
        <label>Période <select value={days} onChange={e => setDays(Number(e.target.value))}><option value={7}>7 jours</option><option value={30}>30 jours</option><option value={90}>90 jours</option></select></label>
        <label>Campagne <select value={campaignId} onChange={e => setCampaignId(e.target.value)}>
          <option value="">Toutes</option>
          {overview?.available_campaigns?.map(c => <option key={c.campaign_id} value={c.campaign_id}>{c.campaign_name || c.campaign_id}</option>)}
        </select></label>
        <button disabled={busy === 'sync'} onClick={sync}>{busy === 'sync' ? 'Synchronisation…' : 'Synchroniser Google Ads'}</button>
        <button disabled={loading} onClick={loadPerformance}>{loading ? 'Lecture…' : 'Actualiser la vue locale'}</button>
      </div>
      <button disabled={!!busy} onClick={loadAnalysis}>{campaignId ? 'Analyser cette campagne' : 'Analyser toutes les campagnes'}</button>
      {currentAnalysis && <section className="card">
        <h3>Bilan {campaignId ? 'de la campagne sélectionnée' : 'du compte'}</h3>
        <p className="small dim">{currentAnalysis.scope?.period?.start} → {currentAnalysis.scope?.period?.end} · Synchronisation : {currentAnalysis.scope?.synced_at || 'non disponible'}</p>
        <h4>Points forts constatés</h4>
        {currentAnalysis.strengths?.length ? <ul>{currentAnalysis.strengths.map((s, i) => <li key={i}>{s}</li>)}</ul> : <p>Aucun point fort établi sur ces données.</p>}
        <h4>Points à vérifier</h4>
        <ul>{currentAnalysis.observations.map((o, i) => <li key={i}>{o.text}</li>)}</ul>
        {currentAnalysis.missing_inputs.map((m, i) => <p className="small dim" key={i}>{m}</p>)}
        <h4>Actions proposées</h4>
        <ul>{currentAnalysis.recommendations.map((r, i) => <li key={i}><strong>{r.title}</strong>{r.reason && ` — ${r.reason}`}</li>)}</ul>
        <button disabled={!!busy || !currentAnalysis.summary} onClick={persistAnalysis}>Conserver les recommandations</button>
      </section>}
      {overview?.sync && <p className="small dim">Dernière synchronisation réussie : {overview.sync.ended_at || overview.sync.started_at} · {overview.sync.row_count ?? 0} ligne(s) reçue(s). Vue strictement lue depuis SQLite.</p>}
      {customer.customer_id && <p><strong>{customer.name || 'Compte Google Ads'}</strong> — {customer.customer_id} <span className="dim">{customer.currency_code} · {customer.time_zone}</span></p>}
      {summary && <>
        <h3>Performance {overview.period.start} → {overview.period.end}</h3>
        <div className="metrics-grid">
          <Metric label="Dépenses" value={moneyMicros(summary.cost_micros, currency)} />
          <Metric label="Impressions" value={number(summary.impressions)} />
          <Metric label="Clics" value={number(summary.clicks)} />
          <Metric label="CTR" value={percent(summary.ctr)} />
          <Metric label="CPC moyen" value={moneyMicros(summary.average_cpc_micros, currency)} />
          <Metric label="Conversions" value={decimal(summary.conversions)} />
          <Metric label="Coût / conversion" value={moneyMicros(summary.cost_per_conversion_micros, currency)} />
          <Metric label="ROAS" value={decimal(summary.roas)} />
        </div>
        <PerformanceChart rows={overview.daily} />
        {overview.row_count === 0 && <p className="note">{overview.empty_reason || 'Aucune ligne de diffusion sur cette fenêtre.'} Aucun résultat fictif n’est affiché.</p>}
      </>}
      {overview?.campaigns?.length > 0 && <>
        <h3>Campagnes persistées</h3>
        <table><thead><tr><th>Campagne</th><th>Statut</th><th>Dépenses</th><th>Imp.</th><th>Clics</th><th>CTR</th><th>Conv.</th><th>ROAS</th></tr></thead><tbody>
          {overview.campaigns.map(c => <tr key={c.campaign_id}><td>{c.campaign_name}</td><td>{c.campaign_status}</td><td>{moneyMicros(c.cost_micros, currency)}</td><td>{number(c.impressions)}</td><td>{number(c.clicks)}</td><td>{percent(c.ctr)}</td><td>{decimal(c.conversions)}</td><td>{decimal(c.roas)}</td></tr>)}
        </tbody></table>
      </>}
    </>}

    {tab === 'research' && <>
      <div style={{ display: 'flex', gap: '.75rem', marginBottom: '1rem' }}>
        <button disabled={busy === 'keywords'} onClick={refreshKeywords}>{busy === 'keywords' ? 'Lecture Keyword Planner…' : 'Actualiser Keyword Planner'}</button>
        <button disabled={busy === 'analysis'} onClick={persistAnalysis}>Créer les recommandations d’analyse</button>
      </div>
      <p className="note">Volumes, concurrence et enchères = estimations Keyword Planner. Impressions/positions = observations GSC réelles. Les deux ne sont jamais additionnés ni assimilés.</p>
      {keywords?.rows?.length ? <table><thead><tr><th>Mot-clé</th><th>Volume estimé</th><th>Concurrence</th><th>Enchères estimées</th><th>SEO 28j</th><th>Relation</th><th></th></tr></thead><tbody>
        {keywords.rows.map(row => <tr key={row.keyword_normalized}>
          <td>{row.keyword}</td>
          <td>{number(row.planner?.avg_monthly_searches)}</td>
          <td>{row.planner?.competition || '—'}{row.planner?.competition_index != null ? ` (${row.planner.competition_index})` : ''}</td>
          <td>{row.planner?.low_top_of_page_bid_micros != null ? `${moneyMicros(row.planner.low_top_of_page_bid_micros)} – ${moneyMicros(row.planner.high_top_of_page_bid_micros)}` : '—'}</td>
          <td>{row.seo ? `${number(row.seo.impressions)} imp. · ${number(row.seo.clicks)} clics · pos. ${decimal(row.seo.position, 1)}` : '—'}</td>
          <td>{row.relation.replaceAll('_', ' ')}</td>
          <td><button onClick={() => recommendKeyword(row.keyword)} disabled={busy === 'reco'}>Recommander</button></td>
        </tr>)}
      </tbody></table> : <p className="note">Aucune donnée Keyword Planner ou SEO disponible. Lancez une actualisation; les erreurs de permission/quota resteront affichées sans substitution fictive.</p>}
      {currentAnalysis && <section className="card"><h3>Analyse intégrée</h3>
        <p className="small dim">{currentAnalysis.methodology}</p>
        <ul>{currentAnalysis.observations.map((o, i) => <li key={i}><strong>{o.severity}</strong> — {o.text}</li>)}</ul>
        {currentAnalysis.missing_inputs.map((m, i) => <p key={i} className="small dim">Entrée manquante : {m}</p>)}
      </section>}
    </>}

    {tab === 'assistant' && <AdsPreview key={project} project={project} projectName={projectName} siteUrl={siteUrl}
      initial={resumeDraft} onSave={saveDraft} onSaved={() => { setResumeDraft(null); loadDrafts(); setTab('drafts') }} />}

    {tab === 'drafts' && <>
      <p className="note">Les validations ci-dessous sont une relecture humaine locale. Elles ne lancent ni n’activent aucune campagne. La politique actuelle est : {drafts?.policy?.write_enabled ? 'écriture autorisée' : 'lecture seule / écriture non validée'}.</p>
      {drafts?.drafts?.length ? <table><thead><tr><th>Campagne</th><th>Version</th><th>Budget/jour</th><th>Groupes</th><th>Mots-clés</th><th>Statut</th><th>Actions</th></tr></thead><tbody>
        {drafts.drafts.map(d => <tr key={d.campaign_id}>
          <td>{d.campaign_name}<br /><span className="small dim">{d.campaign_id}</span></td>
          <td>{d.version}</td><td>{moneyMinor(d.daily_budget_minor)}</td><td>{d.ad_group_count}</td><td>{d.keyword_count}</td>
          <td>{d.status}{d.remote_status && <><br /><span className="small">{({ created_paused: 'Créée sur Google Ads (en pause)', paused: 'En pause — dernier état confirmé', enabled: 'Activée — dernier état confirmé', status_change_uncertain: 'Statut incertain : vérifier Google Ads' }[d.remote_status] || 'Tentative enregistrée : vérifier Google Ads')}</span></>}</td>
          <td style={{ whiteSpace: 'nowrap' }}>
            <button disabled={!!d.remote_status} onClick={() => { setResumeDraft(d); setTab('assistant') }}>Reprendre</button>{' '}
            {d.status === 'reviewed_local' && d.draft?.schema_version === 2 && !d.remote_status && <>
              <button disabled={!!busy || !drafts?.policy?.write_enabled} onClick={() => simulate(d)}>Vérifier avec Google</button>{' '}
              <button disabled={!!busy || !drafts?.policy?.write_enabled} onClick={() => { setStatusAction(null); setOwnerToken(''); setCreationDraft(d) }}>Créer sur Google Ads (en pause)</button>{' '}
            </>}
            {d.remote_resource_name && <>
              {['created_paused', 'paused'].includes(d.remote_status) && d.status === 'reviewed_local' &&
                <button disabled={!!busy || !drafts?.policy?.write_enabled} onClick={() => openStatus(d, 'enable')}>Activer la campagne</button>}{' '}
              <button disabled={!!busy || !drafts?.policy?.write_enabled} onClick={() => openStatus(d, 'pause')}>Mettre en pause</button>{' '}
            </>}
            {d.status === 'pending_local_review' && <>
              <button onClick={() => review(d, 'reviewed_local')}>Valider localement</button>{' '}
              <button onClick={() => review(d, 'revision_requested')}>Révision</button>{' '}
              <button onClick={() => review(d, 'rejected')}>Rejeter</button>
            </>}
          </td>
        </tr>)}
      </tbody></table> : <p className="note">Aucun brouillon persisté. Utilisez l’assistant pour préparer une campagne Search.</p>}
      {creationDraft && <form className="card" onSubmit={submitCreation} autoComplete="off">
        <h3>Confirmer la création sur Google Ads</h3>
        <p>{creationDraft.campaign_name} · version {creationDraft.version} · {moneyMinor(creationDraft.daily_budget_minor)} / jour</p>
        <p>Dates : {creationDraft.draft?.start_date} → {creationDraft.draft?.end_date || 'sans date de fin'}. La campagne restera en pause ; les annonces seront prêtes mais ne pourront pas diffuser.</p>
        <label>Code propriétaire <input type="password" value={ownerToken} onChange={e => setOwnerToken(e.target.value)} autoComplete="off" required minLength={32} maxLength={256} /></label>{' '}
        <button type="submit" disabled={!!busy || ownerToken.length < 32}>Confirmer la création en pause</button>{' '}
        <button type="button" onClick={() => { setOwnerToken(''); setCreationDraft(null) }}>Annuler</button>
      </form>}
      {statusAction && <form className="card" onSubmit={submitStatus} autoComplete="off">
        <h3>{statusAction.action === 'enable' ? 'Confirmer l’activation' : 'Confirmer la mise en pause'}</h3>
        <p>{statusAction.draft.campaign_name} · {moneyMinor(statusAction.draft.daily_budget_minor)} / jour (budget moyen)</p>
        <p>{statusAction.action === 'enable' ? 'La campagne pourra diffuser et générer des dépenses. Vérifiez aussi ses paramètres sur Google Ads avant de confirmer.' : 'La campagne sera mise en pause. Des coûts déjà engagés peuvent encore apparaître.'}</p>
        <label>Code propriétaire <input type="password" value={ownerToken} onChange={e => setOwnerToken(e.target.value)} autoComplete="off" required minLength={32} maxLength={256} /></label>{' '}
        <button type="submit" disabled={!!busy || ownerToken.length < 32}>{statusAction.action === 'enable' ? 'Confirmer et activer' : 'Confirmer la pause'}</button>{' '}
        <button type="button" onClick={() => { setOwnerToken(''); setStatusAction(null) }}>Annuler</button>
      </form>}
    </>}

    {tab === 'profitability' && profitability && <>
      <h3>Rentabilité {profitability.period.start} → {profitability.period.end}</h3>
      <p className="note">{profitability.ads_platform.warning}</p>
      <div className="metrics-grid">
        <Metric label="Clics" value={number(profitability.ads_platform.clicks)} />
        <Metric label="Dépenses" value={moneyMicros(profitability.ads_platform.cost_micros, currency)} />
        <Metric label="Inscriptions gratuites" value={number(profitability.comparison.free_signups)} />
        <Metric label="Abonnements payants" value={number(profitability.comparison.paid_subscriptions)} />
        <Metric label="Revenu net attribué" value={moneyMinor(profitability.comparison.net_revenue_minor, currency)} />
        <Metric label="Coût / abonnement payant" value={moneyMicros(profitability.comparison.cost_per_paid_subscription_micros, currency)} />
        <Metric label="ROAS business net" value={decimal(profitability.comparison.roas_business_net)} />
        <Metric label="Réconcilié" value={profitability.comparison.reconciled ? 'Oui' : 'Non'} />
      </div>
      {profitability.missing.map((m, i) => <p key={i} className="note">{m}</p>)}
      <h3>Configuration de suivi nécessaire</h3>
      <table><thead><tr><th>Contrôle</th><th>Statut</th><th>Pourquoi</th></tr></thead><tbody>
        {profitability.tracking_checklist.map(item => <tr key={item.key}><td>{item.title}</td><td>{item.status}</td><td>{item.why}</td></tr>)}
      </tbody></table>
      <p className="note">Aucune modification du site de production n’a été effectuée. Les preuves de suivi devront être ajoutées manuellement ou via une mission validée.</p>
    </>}
  </div>
}
