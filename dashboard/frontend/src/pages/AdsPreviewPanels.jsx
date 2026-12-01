import { useState } from 'react'
import { lines, minorUnits } from './adsPreviewChecks.mjs'
import { scenario, adCombination } from './adsDesign.mjs'

const money = value => value == null ? '—' : value.toLocaleString('fr-FR', { style: 'currency', currency: 'EUR', maximumFractionDigits: 4 })
const number = value => value == null ? '—' : value.toLocaleString('fr-FR', { maximumFractionDigits: 2 })

export function AdsHome({ onStart }) {
  const [view, setView] = useState('home')
  return <>
    <div className="ads-view-nav" role="group" aria-label="Vues publicitaires">
      {[['home', 'Vue d’ensemble'], ['campaigns', 'Campagnes'], ['results', 'Résultats']].map(([id, label]) =>
        <button type="button" key={id} aria-pressed={view === id} onClick={() => setView(id)}>{label}</button>)}
    </div>
    {view === 'home' && <>
      <div className="ads-kpis">
        {[['Dépenses constatées', 'Montants du compte publicitaire'], ['Abonnés payants attribués', 'À distinguer des inscriptions'], ['Coût par client', 'Nécessite une mesure fiable']].map(([label, hint]) =>
          <div className="ads-panel ads-metric" key={label}><p className="ads-eyebrow">{label}</p><strong className="ads-kpi">—</strong><p className="small dim">{hint}</p><span className="ads-missing">Non disponible</span></div>)}
      </div>
      <div className="ads-home-grid">
        <div className="ads-panel ads-hero">
          <p className="ads-eyebrow">Votre prochaine action</p>
          <h3>Préparer une première campagne</h3>
          <p>Choisissez votre objectif, vos recherches et votre budget. Découvrez ce que vous pourrez préparer avant toute dépense.</p>
          <div className="ads-journey"><span>01 · Préparer</span><span>02 · Relire</span><span>03 · Mesurer</span></div>
          <button type="button" className="ok big" onClick={onStart}>Commencer l’aperçu →</button>
          <p className="small dim">Aucun accès à Google Ads. Aucune publication.</p>
        </div>
        <div className="ads-panel ads-readiness">
          <p className="ads-eyebrow">Avant le lancement</p><h3>Ce qui reste à vérifier</h3>
          <ul><li><span>01</span><div><strong>Accès publicitaire</strong><small>Non connecté</small></div></li>
            <li><span>02</span><div><strong>Mesure des abonnements</strong><small>Non vérifiée</small></div></li>
            <li><span>03</span><div><strong>Validation humaine</strong><small>Non raccordée</small></div></li></ul>
        </div>
      </div>
    </>}
    {view === 'campaigns' && <div className="ads-panel ads-empty">
      <div className="ads-empty-symbol" aria-hidden="true">＋</div><h3>Préparez votre premier brouillon</h3>
      <p>Aucune campagne n’est chargée ici. Les brouillons de l’aperçu ne sont pas enregistrés.</p>
      <button className="ok" type="button" onClick={onStart}>Préparer une campagne</button>
    </div>}
    {(view === 'results' || view === 'home') && <div className="ads-panel ads-performance">
      <div className="ads-section-header"><div><p className="ads-eyebrow">Suivi des performances</p><h3>Dépenses et conversions</h3></div><span className="ads-missing">Aucune donnée chargée</span></div>
      <div className="ads-chart-empty"><div><strong>Pas encore de données publicitaires</strong><p>Les graphiques apparaîtront après un import ou une connexion vérifiés.</p></div></div>
      <p className="small dim">Aucun graphique simulé. Les clics, inscriptions et abonnements seront distingués.</p>
    </div>}
  </>
}

export function BudgetScenario({ draft }) {
  const [cpc, setCpc] = useState('')
  const [rate, setRate] = useState('')
  const [contribution, setContribution] = useState('')
  const result = scenario(draft.budget, cpc, rate, contribution)
  return <details className="ads-scenario">
    <summary>Explorer une hypothèse de rentabilité</summary>
    <p className="small dim">Facultatif : ce calcul local concerne des abonnés payants, même si votre campagne vise des inscriptions. Ce ne sont pas des prévisions de Google.</p>
    <div className="ads-input-grid">
      <label className="ads-field">Coût par clic supposé (€)<input inputMode="decimal" maxLength={9} value={cpc} onChange={e => setCpc(e.target.value)} placeholder="À renseigner" /></label>
      <label className="ads-field">Clics devenant des abonnés (%)<input inputMode="decimal" maxLength={6} value={rate} onChange={e => setRate(e.target.value)} placeholder="À renseigner" /></label>
      <label className="ads-field">Marge par abonné sur l’horizon choisi (€)<input inputMode="decimal" maxLength={9} value={contribution} onChange={e => setContribution(e.target.value)} placeholder="Facultatif" /></label>
    </div>
    <div className="ads-scenario-results" aria-live="polite">
      {[['Clics théoriques', number(result?.clicks)], ['Abonnés attendus (hypothèse)', number(result?.conversions)], ['Coût par abonné', money(result?.costPerSubscriber)], ['CPC de rentabilité', money(result?.breakEvenCpc)]].map(([label, value]) =>
        <div key={label}><span>{label}</span><strong>{value}</strong></div>)}
    </div>
    <p className="small dim">Sans hypothèses valides, aucun résultat. Une valeur décimale d’abonnés représente une espérance statistique, pas des clients réels. Frais, attribution et variation des enchères non inclus. Les hypothèses ne sont ni enregistrées ni utilisées pour valider la campagne.</p>
  </details>
}

export function AdSample({ draft }) {
  const { titles, descriptions } = adCombination(draft.headlines, draft.descriptions)
  const rawUrl = draft.landing.trim()
  let display = 'Destination non renseignée'
  try { const u = new URL(rawUrl); if (u.protocol === 'https:' && !u.username && !u.password) display = u.host + u.pathname } catch { /* no invented URL */ }
  return <div className="ads-ad-wrap">
    <div className="ads-section-header"><h4>Aperçu de votre annonce</h4><span className="ads-missing">Illustration</span></div>
    <div className="ads-ad-paper">
      <div className="ads-ad-origin"><strong>Annonce sponsorisée</strong><span>{display}</span></div>
      <div className="ads-ad-title">{titles.length ? titles.join(' | ') : 'Vos titres apparaîtront ici'}</div>
      <div className="ads-ad-copy">{descriptions.length ? descriptions.join(' ') : 'Votre description apparaîtra ici.'}</div>
    </div>
    <p className="small dim">Combinaison illustrative non cliquable des premières lignes saisies. Google peut afficher d’autres combinaisons, et aucune diffusion ni conformité n’est garantie.</p>
  </div>
}

export function DraftContext({ draft, step }) {
  const budget = minorUnits(draft.budget)
  return <div className="ads-context">
    <p className="ads-eyebrow">Votre préparation</p>
    <dl><dt>Objectif</dt><dd>{draft.objective === 'paid_subscription' ? 'Abonnements' : draft.objective === 'signup' ? 'Inscriptions' : 'À choisir'}</dd>
      <dt>Mots-clés</dt><dd>{lines(draft.keywords).length}</dd>
      <dt>Plafond envisagé</dt><dd>{money(budget == null ? null : budget / 100)}</dd></dl>
    <p className="small dim">{step + 1} / 6 étapes de préparation · aucun enregistrement</p>
  </div>
}
