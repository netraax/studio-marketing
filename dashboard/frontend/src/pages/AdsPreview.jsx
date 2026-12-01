import { useState, useRef } from 'react'
import { get } from '../api'
import { STEPS, emptyDraft, lines, minorUnits, stepError, readGscKeywords } from './adsPreviewChecks.mjs'
import { AdsHome, BudgetScenario, AdSample, DraftContext } from './AdsPreviewPanels'
import './AdsPreview.css'

export default function AdsPreview({ project, projectName, siteUrl }) {
  const [step, setStep] = useState(-1)
  const [draft, setDraft] = useState(emptyDraft)
  const [message, setMessage] = useState('')
  const [gsc, setGsc] = useState([])
  const [loading, setLoading] = useState(false)
  const [sourceStatus, setSourceStatus] = useState('')
  const requestVersion = useRef(0)
  const update = (name, value) => {
    setDraft(d => ({ ...d, [name]: value }))
    setMessage('')
  }
  const field = (name, label, type = 'text', extra = {}) => (
    <label className="ads-field">{label}
      <input type={type} value={draft[name]} onChange={e => update(name, e.target.value)} {...extra} />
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
    const error = stepError(step, draft, siteUrl)
    if (error) { setMessage(error); return }
    setMessage('')
    setStep(s => Math.min(s + 1, 5))
  }
  async function loadKeywords() {
    const request = ++requestVersion.current
    setLoading(true)
    setSourceStatus('')
    try {
      const response = await get('/api/projects/' + encodeURIComponent(project) + '/keywords')
      const words = readGscKeywords(response, project)
      if (request !== requestVersion.current) return
      setGsc(words)
      setSourceStatus(words.length ? 'GSC : données SEO existantes, pas de prévision publicitaire.' : 'Aucun mot-clé disponible.')
    } catch {
      if (request !== requestVersion.current) return
      setGsc([])
      setSourceStatus('Données GSC indisponibles ou non vérifiées. Saisie manuelle possible.')
    } finally { if (request === requestVersion.current) setLoading(false) }
  }
  function addKeyword(word) {
    setDraft(d => {
      const current = lines(d.keywords)
      if (current.length >= 50 || current.some(w => w.normalize('NFC').toLowerCase() === word.normalize('NFC').toLowerCase())) return d
      return { ...d, keywords: [...current, word].join('\n') }
    })
    setMessage('')
  }
  const allErrors = [0, 1, 2, 3, 4].map(i => stepError(i, draft, siteUrl)).filter(Boolean)

  return <section className="ads-preview">
    <header className="ads-header">
      <div><p className="ads-eyebrow">Marketing Studio / Publicité</p><h2>Publicité — {projectName || project}</h2></div>
      <span className="ads-status">Aperçu développeur · hors ligne publicitaire</span>
    </header>
    <p className="ads-notice" role="status">Aucune campagne réelle, aucun compte Ads connecté, aucune dépense. Les saisies restent en mémoire et sont perdues en quittant cet écran ou en changeant de projet.</p>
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
          <p>Choisissez ce que la campagne devrait apporter à votre activité.</p>
          {choice('objective', 'Objectif', [['signup', 'Inscriptions'], ['paid_subscription', 'Abonnements payants']])}
          {choice('country', 'Pays', [['FR', 'France'], ['BE', 'Belgique'], ['CH', 'Suisse'], ['CA', 'Canada'], ['GB', 'Royaume-Uni'], ['US', 'États-Unis']])}
          {choice('language', 'Langue', [['fr', 'Français'], ['en', 'Anglais'], ['de', 'Allemand'], ['es', 'Espagnol'], ['it', 'Italien']])}
        </>}
        {step === 1 && <>
          <p>Choisissez les recherches pertinentes. Les volumes GSC indiquent la visibilité du site, pas le coût ou la demande publicitaire.</p>
          {area('keywords', 'Mots-clés (un par ligne)')}
          <button type="button" disabled={loading} onClick={loadKeywords}>{loading ? 'Lecture…' : 'Consulter les mots-clés SEO existants'}</button>
          <p role="status" className="small">{sourceStatus}</p>
          {gsc.length > 0 && <div className="ads-keywords">{gsc.map((k, i) => <button type="button" key={i} onClick={() => addKeyword(k.query)}>+ {k.query} ({k.impressions ?? '—'} imp. SEO)</button>)}</div>}
          <p className="small dim">Keyword Planner et estimations d’enchères : non raccordés.</p>
        </>}
        {step === 2 && <>
          <p>Ce plafond est un souhait de préparation, pas un plafond appliqué par Google. Aucun montant par défaut.</p>
          {field('budget', 'Plafond total envisagé (€)', 'text', { inputMode: 'decimal', maxLength: 9 })}
          {field('start', 'Date de début envisagée', 'date')}
          {field('end', 'Date de fin envisagée', 'date')}
          <BudgetScenario draft={draft} />
        </>}
        {step === 3 && <>
          <p>Saisissez des idées de texte. Aucun texte n’est approuvé : contrôle complet des annonces et preuves non raccordé.</p>
          {field('landing', 'URL de destination du projet', 'url', { maxLength: 2000 })}
          {area('headlines', 'Titres (un par ligne)')}
          {area('descriptions', 'Descriptions (une par ligne)')}
          <AdSample draft={draft} />
        </>}
        {step === 4 && <>
          <p>Une conversion Google Ads n’est pas forcément un abonnement payant. La mesure doit être vérifiée séparément.</p>
          {choice('measurement', 'État envisagé de la mesure', [['planned', 'Mesure prévue, non vérifiée'], ['missing', 'À définir']])}
        </>}
        {step === 5 && <>
          <p>Récapitulatif non enregistré et non approuvé. Aucun contrôle serveur ou humain réel n’a été effectué.</p>
          <dl className="ads-summary">
            <dt>Objectif</dt><dd>{draft.objective === 'paid_subscription' ? 'Abonnements payants' : 'Inscriptions'}</dd>
            <dt>Pays / langue</dt><dd>{draft.country} / {draft.language}</dd>
            <dt>Mots-clés</dt><dd>{lines(draft.keywords).join(' · ')}</dd>
            <dt>Plafond souhaité</dt><dd>{minorUnits(draft.budget) === null ? '—' : (minorUnits(draft.budget) / 100).toLocaleString('fr-FR', { style: 'currency', currency: 'EUR' })}</dd>
            <dt>Période envisagée</dt><dd>{draft.start} → {draft.end}</dd>
            <dt>Destination</dt><dd>{draft.landing}</dd>
            <dt>Titres</dt><dd>{lines(draft.headlines).join(' · ')}</dd>
            <dt>Descriptions</dt><dd>{lines(draft.descriptions).join(' · ')}</dd>
            <dt>Mesure</dt><dd>{draft.measurement === 'planned' ? 'Prévue, non vérifiée' : 'À définir'}</dd>
          </dl>
          {allErrors.length > 0 && <p className="ads-error" role="alert">{allErrors.join(' ')}</p>}
          <p className="ads-notice">Création externe et suivi verrouillés : isolation Windows, autorité humaine, contrôles serveur et données réelles non validés.</p>
        </>}
        {message && <p role="alert" className="ads-error">{message}</p>}
        <div className="ads-actions">
          <button type="button" onClick={() => { setMessage(''); setStep(s => s - 1) }}>Retour</button>
          {step < 5 && <button type="button" className="ok" onClick={next}>Continuer</button>}
          {step === 5 && <button type="button" disabled title="Aucune validation humaine raccordée">Validation indisponible</button>}
          <button type="button" className="link" onClick={() => { requestVersion.current++; setLoading(false); setDraft(emptyDraft()); setStep(-1); setMessage(''); setGsc([]); setSourceStatus('') }}>Abandonner les saisies</button>
        </div>
      </div>
    </div>}
  </section>
}
