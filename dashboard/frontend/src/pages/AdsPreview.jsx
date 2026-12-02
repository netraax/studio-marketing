import { useEffect, useRef, useState } from 'react'
import { get, post } from '../api'
import { STEPS, emptyDraft, lines, minorUnits, stepError, readGscKeywords } from './adsPreviewChecks.mjs'
import { AdsHome, BudgetScenario, AdSample, DraftContext } from './AdsPreviewPanels'
import { CopilotAdvice } from './AdsCopilot'
import './AdsPreview.css'

const LOCATION_IDS = { FR: '2250', BE: '2056', CH: '2756', CA: '2124', GB: '2826', US: '2840' }
const LOCATION_CODES = Object.fromEntries(Object.entries(LOCATION_IDS).map(([code, id]) => [id, code]))
const LANGUAGE_IDS = { fr: '1002', en: '1000', de: '1001', es: '1003', it: '1004' }
const LANGUAGE_CODES = Object.fromEntries(Object.entries(LANGUAGE_IDS).map(([code, id]) => [id, code]))

function ratioInput(value) {
  if (value === '') return null
  const parsed = Number(String(value).replace(',', '.'))
  if (!Number.isFinite(parsed) || parsed < 0 || parsed > 100) return null
  return Math.round(parsed * 100)
}

function bidMicros(value) {
  const cents = minorUnits(value || '')
  return cents !== null && cents <= 10000 ? cents * 10000 : null
}

function resumeToUi(initial) {
  const payload = initial?.draft
  if (!payload || payload.schema_version !== 2) return null
  const group = payload.ad_groups?.[0] || {}
  return {
    campaignName: payload.campaign_name || '', adGroupName: group.name || 'Groupe principal',
    objective: payload.objective || '', country: LOCATION_CODES[payload.geo_targets?.[0]?.location_id] || '',
    language: LANGUAGE_CODES[payload.language_targets?.[0]?.language_id] || '',
    keywords: (group.keywords || []).map(k => k.text).join('\n'),
    biddingStrategy: payload.bidding_strategy || 'manual_cpc',
    cpcBid: group.cpc_bid_micros ? String(group.cpc_bid_micros / 1000000).replace('.', ',') : '',
    budget: payload.daily_budget_minor ? String(payload.daily_budget_minor / 100).replace('.', ',') : '',
    start: payload.start_date || '', end: payload.end_date || '', landing: group.landing_url || '',
    headlines: (group.headlines || []).join('\n'), descriptions: (group.descriptions || []).join('\n'),
    measurement: payload.measurement_status === 'verified' ? 'planned' : payload.measurement_status || '',
    conversionRate: payload.assumptions?.conversion_rate_bps ? String(payload.assumptions.conversion_rate_bps / 100).replace('.', ',') : '',
    contribution: payload.assumptions?.contribution_minor ? String(payload.assumptions.contribution_minor / 100).replace('.', ',') : '',
  }
}

function buildPayload(draft, project) {
  const keywords = lines(draft.keywords).map(text => ({ text, match_type: 'exact' }))
  const assumptions = {}
  const rate = ratioInput(draft.conversionRate)
  const contribution = minorUnits(draft.contribution)
  if (rate !== null) assumptions.conversion_rate_bps = rate
  if (contribution !== null) assumptions.contribution_minor = contribution
  return {
    schema_version: 2, project_id: project, campaign_name: draft.campaignName.trim(),
    objective: draft.objective, platform: 'google_search', currency: 'EUR',
    geo_targets: [{ location_id: LOCATION_IDS[draft.country], name: draft.country }],
    language_targets: [{ language_id: LANGUAGE_IDS[draft.language], name: draft.language }],
    daily_budget_minor: minorUnits(draft.budget), start_date: draft.start, end_date: draft.end,
    ad_groups: [{
      name: draft.adGroupName.trim() || 'Groupe principal', keywords,
      headlines: lines(draft.headlines), descriptions: lines(draft.descriptions),
      landing_url: draft.landing, cpc_bid_micros: (draft.biddingStrategy || 'manual_cpc') === 'manual_cpc' ? bidMicros(draft.cpcBid) : null,
    }],
    bidding_strategy: draft.biddingStrategy || 'manual_cpc', measurement_status: draft.measurement,
    assumptions,
  }
}

export default function AdsPreview({ project, projectName, siteUrl, initial = null, onSave, onSaved }) {
  const [step, setStep] = useState(-1)
  const [draft, setDraft] = useState(() => resumeToUi(initial) || { ...emptyDraft(), biddingStrategy: 'manual_cpc', cpcBid: '' })
  const [message, setMessage] = useState('')
  const [saveState, setSaveState] = useState('')
  const [saving, setSaving] = useState(false)
  const [estimate, setEstimate] = useState(null)
  const [lessons, setLessons] = useState([])
  const marketKey = `${project}|${draft.country}|${draft.language}`
  const [marketResult, setMarketResult] = useState(null)
  const currentRows = marketResult?.key === marketKey ? marketResult.rows : []
  const [gsc, setGsc] = useState([])
  const [loading, setLoading] = useState(false)
  const [sourceStatus, setSourceStatus] = useState('')
  const requestVersion = useRef(0)
  const update = (name, value) => { setDraft(d => ({ ...d, [name]: value })); setMessage(''); setSaveState('') }
  const field = (name, label, type = 'text', extra = {}) => (
    <label className="ads-field">{label}
      <input type={type} value={draft[name] ?? ''} onChange={e => update(name, e.target.value)} {...extra} />
    </label>
  )
  const area = (name, label) => (
    <label className="ads-field">{label}
      <textarea rows={4} value={draft[name]} onChange={e => update(name, e.target.value)} maxLength={6000} />
    </label>
  )
  const choice = (name, label, choices) => (
    <label className="ads-field">{label}
      <select value={draft[name]} onChange={e => update(name, e.target.value)}>
        <option value="">Choisir…</option>
        {choices.map(([value, title]) => <option key={value} value={value}>{title}</option>)}
      </select>
    </label>
  )
  function next() {
    const error = stepError(step, draft, siteUrl) || (step === 2 && (draft.biddingStrategy || 'manual_cpc') === 'manual_cpc' && bidMicros(draft.cpcBid) === null ? 'Renseignez une enchère CPC manuelle valide.' : '')
    if (error) { setMessage(error); return }
    setMessage('')
    setStep(s => Math.min(s + 1, 5))
  }
  useEffect(() => {
    let cancelled = false
    setLessons([])
    get('/api/projects/' + encodeURIComponent(project) + '/ads/lessons')
      .then(r => { if (!cancelled && r.project_id === project) setLessons(r.lessons || []) })
      .catch(() => {})
    return () => { cancelled = true }
  }, [project])

  useEffect(() => {
    let cancelled = false
    setMarketResult(null)
    if (!draft.country || !draft.language || !project) return
    const query = new URLSearchParams({ location_id: LOCATION_IDS[draft.country], language_id: LANGUAGE_IDS[draft.language] })
    get('/api/projects/' + encodeURIComponent(project) + '/ads/keywords?' + query)
      .then(r => {
        if (!cancelled && r.project_id === project && r.data_nature === 'real')
          setMarketResult({ key: marketKey, rows: r.rows || [] })
      }).catch(() => {})
    return () => { cancelled = true }
  }, [marketKey, project, draft.country, draft.language])

  async function loadKeywords() {
    const request = ++requestVersion.current
    setLoading(true); setSourceStatus('')
    try {
      const [seoResponse, adsResponse] = await Promise.allSettled([
        get('/api/projects/' + encodeURIComponent(project) + '/keywords'),
        get('/api/projects/' + encodeURIComponent(project) + '/ads/keywords?' + new URLSearchParams({ location_id: LOCATION_IDS[draft.country], language_id: LANGUAGE_IDS[draft.language] })),
      ])
      const words = seoResponse.status === 'fulfilled' ? readGscKeywords(seoResponse.value, project) : []
      const planner = adsResponse.status === 'fulfilled' && Array.isArray(adsResponse.value.rows)
        ? adsResponse.value.rows.filter(r => r.planner).slice(0, 100).map(r => ({
            query: r.keyword, impressions: r.seo?.impressions ?? null,
            volume: r.planner.avg_monthly_searches, competition: r.planner.competition,
          })) : []
      const merged = new Map()
      for (const item of [...planner, ...words]) if (!merged.has(item.query.toLowerCase())) merged.set(item.query.toLowerCase(), item)
      const result = [...merged.values()].slice(0, 100)
      if (request !== requestVersion.current) return
      setGsc(result)
      setSourceStatus(result.length ? 'Données Keyword Planner et/ou GSC réelles. Les estimations publicitaires ne sont pas des positions SEO.' : 'Aucun mot-clé réel disponible. Saisie manuelle possible.')
    } catch {
      if (request !== requestVersion.current) return
      setGsc([]); setSourceStatus('Données indisponibles ou non vérifiées. Saisie manuelle possible.')
    } finally { if (request === requestVersion.current) setLoading(false) }
  }
  useEffect(() => { requestVersion.current++; setGsc([]); setSourceStatus(''); setLoading(false) }, [marketKey])
  function addKeyword(word) {
    setDraft(d => {
      const current = lines(d.keywords)
      if (current.length >= 50 || current.some(w => w.normalize('NFC').toLowerCase() === word.normalize('NFC').toLowerCase())) return d
      return { ...d, keywords: [...current, word].join('\n') }
    })
    setMessage('')
  }
  const allErrors = [0, 1, 2, 3, 4].map(i => stepError(i, draft, siteUrl)).filter(Boolean)
  if ((draft.biddingStrategy || 'manual_cpc') === 'manual_cpc' && bidMicros(draft.cpcBid) === null) allErrors.push('Renseignez une enchère CPC manuelle positive (100 € maximum).')

  useEffect(() => {
    setEstimate(null)
    if (![2, 5].includes(step) || !project || stepError(0, draft, siteUrl) || stepError(1, draft, siteUrl) || stepError(2, draft, siteUrl) || (step === 5 && allErrors.length)) return
    let cancelled = false
    post('/api/projects/' + encodeURIComponent(project) + '/ads/estimate', { draft: buildPayload(draft, project) })
      .then(result => { if (!cancelled) setEstimate(result) })
      .catch(() => { if (!cancelled) setEstimate(null) })
    return () => { cancelled = true }
  }, [step, project, draft, allErrors.length, siteUrl])

  async function save() {
    const error = allErrors[0]
    if (error) { setMessage(error); return }
    setSaving(true); setMessage(''); setSaveState('')
    try {
      const payload = buildPayload(draft, project)
      const result = await onSave(payload, initial)
      setSaveState(`Brouillon enregistré — version ${result?.campaign?.version || 'locale'}, statut de relecture humaine en attente.`)
      if (onSaved) onSaved(result)
    } catch (err) {
      setMessage(err.message || 'enregistrement du brouillon impossible')
    } finally { setSaving(false) }
  }

  return <section className="ads-preview">
    <header className="ads-header">
      <div><p className="ads-eyebrow">Marketing Studio / Publicité</p><h2>Assistant campagne — {projectName || project}</h2></div>
      <span className="ads-status">Brouillon contrôlé · écriture Google Ads bloquée</span>
    </header>
    <p className="ads-notice" role="status">Préparation locale versionnée. La validation humaine n’active rien; la création réelle reste bloquée tant que le compte est en lecture seule.</p>
    {step === -1 ? <AdsHome onStart={() => setStep(0)} /> : <div className="ads-workspace">
      <div className="ads-step-column"><div className="ads-progress"><span>Préparation · étape {step + 1} / 6</span><progress value={step} max={6} aria-label="Étapes de préparation parcourues" /></div>
      <ol className="ads-steps" aria-label="Étapes de préparation">
        {STEPS.map((name, i) => <li key={name} aria-current={i === step ? 'step' : undefined}>
          <span className="ads-step-index" aria-hidden="true">{String(i+1).padStart(2,'0')}</span><div><span>{name}</span><small>{i >= 6 ? 'Verrouillé' : i === step ? 'En cours' : i < step ? 'Saisi' : 'À faire'}</small></div>
        </li>)}
      </ol><DraftContext draft={draft} step={step} /></div>
      <div className="ads-panel ads-form">
        <p className="ads-eyebrow">Étape {step + 1} sur 8</p><h3>{STEPS[step]}</h3>
        {step === 0 && <>
          <p>Choisissez ce que la campagne Search devrait apporter à votre activité.</p>
          {field('campaignName', 'Nom de la campagne', 'text', { maxLength: 100 })}
          {choice('objective', 'Objectif', [['signup', 'Inscriptions'], ['paid_subscription', 'Abonnements payants']])}
          {choice('country', 'Pays', [['FR', 'France'], ['BE', 'Belgique'], ['CH', 'Suisse'], ['CA', 'Canada'], ['GB', 'Royaume-Uni'], ['US', 'États-Unis']])}
          {choice('language', 'Langue', [['fr', 'Français'], ['en', 'Anglais'], ['de', 'Allemand'], ['es', 'Espagnol'], ['it', 'Italien']])}
        </>}
        {step === 1 && <>
          <p>Choisissez les recherches pertinentes. Les volumes Keyword Planner et les impressions GSC répondent à des questions différentes.</p>
          {field('adGroupName', 'Nom du groupe d’annonces', 'text', { maxLength: 80 })}
          {area('keywords', 'Mots-clés exacts (un par ligne)')}
          <button type="button" disabled={loading} onClick={loadKeywords}>{loading ? 'Lecture…' : 'Consulter les données SEO et Keyword Planner'}</button>
          <p role="status" className="small">{sourceStatus}</p>
          {gsc.length > 0 && <div className="ads-keywords">{gsc.map((k, i) => <button type="button" key={i} onClick={() => addKeyword(k.query)}>+ {k.query} ({k.volume != null ? `${k.volume} vol. est.` : `${k.impressions ?? '—'} imp. SEO`})</button>)}</div>}
          <p className="small dim">Type de correspondance V1 : exact. Les enchères réelles resteront vérifiées côté backend avant toute création future.</p>
        </>}
        {step === 2 && <>
          <p>Ce montant est le budget journalier moyen envisagé, soumis au plafond du Studio. La dépense réelle d’un jour peut être différente.</p>
          {field('budget', 'Budget quotidien envisagé (€)', 'text', { inputMode: 'decimal', maxLength: 9 })}
          {field('start', 'Date de début envisagée', 'date')}
          {field('end', 'Date de fin envisagée', 'date')}
          {choice('biddingStrategy', 'Stratégie d’enchères', [['manual_cpc', 'CPC manuel'], ['maximize_clicks', 'Maximiser les clics'], ['maximize_conversions', 'Maximiser les conversions']])}
          {(!draft.biddingStrategy || draft.biddingStrategy === 'manual_cpc') && field('cpcBid', 'Enchère CPC maximale du groupe (€)', 'text', { inputMode: 'decimal', maxLength: 8 })}
          <BudgetScenario draft={draft} />
        </>}
        {step === 3 && <>
          <p>Saisissez des textes conformes à une annonce responsive Search : au moins 3 titres et 2 descriptions. Ils restent des propositions à relire.</p>
          {field('landing', 'URL de destination du projet', 'url', { maxLength: 2000 })}
          {area('headlines', 'Titres (un par ligne, 3 minimum)')}
          {area('descriptions', 'Descriptions (une par ligne, 2 minimum)')}
          <AdSample draft={draft} />
        </>}
        {step === 4 && <>
          <p>Une conversion Google Ads n’est pas forcément un abonnement payant. Les hypothèses ci-dessous servent uniquement au calcul et doivent être identifiées comme telles.</p>
          {choice('measurement', 'État envisagé de la mesure', [['planned', 'Mesure prévue, non vérifiée'], ['missing', 'À définir']])}
          {field('conversionRate', 'Hypothèse : taux de conversion clic → abonnement payant (%)', 'text', { inputMode: 'decimal', maxLength: 6 })}
          {field('contribution', 'Hypothèse : contribution nette par abonnement (€)', 'text', { inputMode: 'decimal', maxLength: 9 })}
        </>}
        {step === 5 && <>
          <p>Récapitulatif avant enregistrement local et relecture humaine. Aucun contrôle ne signifie « prêt à diffuser ».</p>
          <dl className="ads-summary">
            <dt>Campagne</dt><dd>{draft.campaignName}</dd>
            <dt>Objectif</dt><dd>{draft.objective === 'paid_subscription' ? 'Abonnements payants' : 'Inscriptions'}</dd>
            <dt>Pays / langue</dt><dd>{draft.country} / {draft.language}</dd>
            <dt>Groupe d’annonces</dt><dd>{draft.adGroupName}</dd>
            <dt>Mots-clés</dt><dd>{lines(draft.keywords).join(' · ')}</dd>
            <dt>Budget quotidien souhaité</dt><dd>{minorUnits(draft.budget) === null ? '—' : (minorUnits(draft.budget) / 100).toLocaleString('fr-FR', { style: 'currency', currency: 'EUR' })}</dd>
            <dt>Enchères</dt><dd>{draft.biddingStrategy || 'manual_cpc'}{(draft.biddingStrategy || 'manual_cpc') === 'manual_cpc' ? ` · ${draft.cpcBid} €` : ''}</dd>
            <dt>Période envisagée</dt><dd>{draft.start} → {draft.end}</dd>
            <dt>Destination</dt><dd>{draft.landing}</dd>
            <dt>Titres</dt><dd>{lines(draft.headlines).join(' · ')}</dd>
            <dt>Descriptions</dt><dd>{lines(draft.descriptions).join(' · ')}</dd>
            <dt>Mesure</dt><dd>{draft.measurement === 'planned' ? 'Prévue, non vérifiée' : 'À définir'}</dd>
          </dl>
          {estimate?.scenarios && <section className="card">
            <h3>Estimations financières hypothétiques</h3>
            <p>Clics/jour estimés : <strong>{estimate.scenarios.clicks_per_day_low} – {estimate.scenarios.clicks_per_day_high}</strong> · CPC proxy {estimate.scenarios.cpc_range_micros.map(v => (v / 1000000).toLocaleString('fr-FR', { style: 'currency', currency: 'EUR' })).join(' – ')}</p>
            {estimate.scenarios.conversions_per_day_low != null && <p>Abonnements/jour hypothétiques : {estimate.scenarios.conversions_per_day_low} – {estimate.scenarios.conversions_per_day_high}; contribution nette après publicité : {(estimate.scenarios.daily_contribution_after_ads_minor_low / 100).toLocaleString('fr-FR', { style: 'currency', currency: 'EUR' })} à {(estimate.scenarios.daily_contribution_after_ads_minor_high / 100).toLocaleString('fr-FR', { style: 'currency', currency: 'EUR' })}/jour.</p>}
            <p className="small dim">{estimate.nature}. {estimate.caveats?.join(' · ')}</p>
          </section>}
          {estimate?.missing_inputs?.length > 0 && <p className="small dim">Estimation incomplète : {estimate.missing_inputs.join(' · ')}</p>}
          {allErrors.length > 0 && <p className="ads-error" role="alert">{allErrors.join(' ')}</p>}
          {saveState && <p className="ads-notice" role="status">{saveState}</p>}
        </>}
        <CopilotAdvice step={step} draft={draft} project={project} siteUrl={siteUrl} rows={currentRows} estimate={estimate} lessons={lessons} onUpdate={update} onKeyword={addKeyword} errors={allErrors} />
        {message && <p role="alert" className="ads-error">{message}</p>}
        <div className="ads-actions">
          <button type="button" onClick={() => { setMessage(''); setStep(s => s - 1) }}>Retour</button>
          {step < 5 && <button type="button" className="ok" onClick={next}>Continuer</button>}
          {step === 5 && <button type="button" className="ok" disabled={saving || allErrors.length > 0} onClick={save}>{saving ? 'Enregistrement…' : initial?.campaign_id ? 'Enregistrer une nouvelle version' : 'Enregistrer le brouillon'}</button>}
          <button type="button" className="link" onClick={() => { requestVersion.current++; setLoading(false); setDraft({ ...emptyDraft(), biddingStrategy: 'manual_cpc', cpcBid: '' }); setStep(-1); setMessage(''); setSaveState(''); setGsc([]); setSourceStatus(''); setEstimate(null) }}>Abandonner les saisies</button>
        </div>
      </div>
    </div>}
  </section>
}
