import { lines, minorUnits } from './adsPreviewChecks.mjs'

const euro = n => (n / 1000000).toLocaleString('fr-FR', { style: 'currency', currency: 'EUR' })
const norm = s => s.trim().normalize('NFC').toLowerCase().replace(/\s+/g, ' ')

export function CopilotAdvice({ step, draft, project, siteUrl, rows, estimate, lessons, onUpdate, onKeyword, errors }) {
  const selected = new Set(lines(draft.keywords).map(norm))
  // Volume and SEO impressions are separate evidence, not a conversion forecast.
  const candidates = rows.filter(r => r.planner && !selected.has(norm(r.keyword))
    && r.keyword.length <= 100 && !/[\x00-\x1f]/.test(r.keyword))
    .sort((a, b) => Number(!!b.seo) - Number(!!a.seo)
      || (b.planner.avg_monthly_searches ?? 0) - (a.planner.avg_monthly_searches ?? 0)).slice(0, 3)
  const isVintalyze = project === 'vintalyze' && draft.language === 'fr'
  const dayBudget = minorUnits(draft.budget)
  const duration = draft.start && draft.end ? Math.round((Date.parse(draft.end) - Date.parse(draft.start)) / 86400000) + 1 : 0
  const estimateData = estimate?.scenarios
  const copy = ['Analyse de boutique Vinted', 'Statistiques pour vendeurs', 'Étude de marché Vinted']
  const descriptions = ['Analysez votre boutique et explorez les niches avec Vintalyze.', 'Suivez vos commandes et vos statistiques dans un tableau de bord.']
  return <aside className="card" aria-label="Conseils du copilote">
    <h4>Conseils du copilote</h4>
    {step === 0 && <>
      <p>Choisissez l’objectif que vous pouvez mesurer. Un clic ou une inscription ne prouve pas un abonnement payant.</p>
      {project === 'vintalyze' && <p>Le contexte métier Vintalyze cible principalement les vendeurs Vinted en France.</p>}
      {project === 'vintalyze' && !draft.country && <button type="button" onClick={() => onUpdate('country', 'FR')}>Choisir la France</button>}
    </>}
    {step === 1 && <>
      <p>Privilégiez les recherches liées à un besoin d'achat ou d'utilisation de votre produit. Le volume seul ne prouve pas cette intention.</p>
      {candidates.length ? <ul>{candidates.map(r => <li key={r.keyword_normalized}>
        <strong>{r.keyword}</strong> — {r.planner.avg_monthly_searches ?? '—'} recherches/mois estimées, concurrence {r.planner.competition || 'inconnue'}
        {r.planner.low_top_of_page_bid_micros != null && r.planner.high_top_of_page_bid_micros != null && <> ; enchères haut de page {euro(r.planner.low_top_of_page_bid_micros)}–{euro(r.planner.high_top_of_page_bid_micros)}</>}
        {r.seo && <> ; {r.seo.impressions ?? '—'} impressions SEO (marché GSC non garanti)</>}.
        {' '}<button type="button" disabled={selected.size >= 50} onClick={() => onKeyword(r.keyword)}>Ajouter</button>
      </li>)}</ul> : <p>Aucune nouvelle piste Keyword Planner disponible pour ce pays et cette langue.</p>}
      <p className="small dim">Source : données Keyword Planner et GSC enregistrées. Vérifiez la pertinence commerciale avant d’ajouter.</p>
    </>}
    {step === 2 && <>
      {dayBudget && duration > 0 && <p>Enveloppe indicative sur {duration} jours : {(dayBudget * duration / 100).toLocaleString('fr-FR', { style: 'currency', currency: 'EUR' })}. Ce n’est pas un plafond total garanti.</p>}
      {estimateData ? <p>{estimateData.clicks_per_day_low} à {estimateData.clicks_per_day_high} clics théoriques/jour, si le budget est dépensé. Proxy d’enchères Keyword Planner, pas une prévision.</p> : <p>Pas de fourchette fiable sans budget, dates et enchères disponibles pour les mots-clés sélectionnés.</p>}
      <p>Évitez de disperser un petit budget sur trop de recherches. Ne l’augmentez pas uniquement pour atteindre un volume hypothétique.</p>
    </>}
    {step === 3 && <>
      <p>Reprenez l'intention des mots-clés choisis dans les titres et vérifiez que la page répond au même besoin.</p>
      {isVintalyze && <>
        <p>Exemples tirés du contexte métier Vintalyze, à adapter aux recherches sélectionnées : {copy.join(' · ')}.</p>
        {!lines(draft.headlines).length && <button type="button" onClick={() => onUpdate('headlines', copy.join('\n'))}>Utiliser ces titres</button>}
        {!lines(draft.descriptions).length && <button type="button" onClick={() => onUpdate('descriptions', descriptions.join('\n'))}>Utiliser ces descriptions</button>}
      </>}
      {!draft.landing && siteUrl && <button type="button" onClick={() => onUpdate('landing', siteUrl)}>Utiliser la page du projet</button>}
      {lines(draft.headlines).some(t => t.length > 30) || lines(draft.descriptions).some(t => t.length > 90) ? <p>Vérifiez les longueurs : titres de 30 caractères maximum, descriptions de 90.</p> : null}
    </>}
    {step === 4 && <>
      <p>Vérifiez la mesure avant de diffuser. Le CPC manuel exige une enchère choisie ; maximiser les clics vise le trafic ; maximiser les conversions exige un suivi fiable. Choisissez selon votre objectif et vos données, pas une promesse de performance.</p>
      <p>Ne renseignez pas un taux de conversion inventé : laissez l’hypothèse vide si elle est inconnue.</p>
    </>}
    {step === 5 && <p>{errors.length ? 'Corrigez les champs signalés avant de poursuivre.' : 'Les champs de préparation sont renseignés. Vérifiez les enchères, le suivi des conversions et la cohérence de l’annonce avant validation.'}</p>}
    {(step === 0 || step === 5) && lessons.length > 0 && <>
      <h5>Enseignements des analyses enregistrées</h5>
      <ul>{lessons.slice(0, 3).map((l, i) => <li key={i}>{l.title}{l.reason && ' — ' + l.reason}
        <small> (campagne {l.scope?.campaign_id}, {l.scope?.period?.start} → {l.scope?.period?.end})</small></li>)}</ul>
      <p className="small dim">Historique du même compte et projet ; vérifier la pertinence pour le nouvel objectif et marché.</p>
    </>}
    <p className="small dim">Conseils locaux, sans modification Google Ads.</p>
  </aside>
}
