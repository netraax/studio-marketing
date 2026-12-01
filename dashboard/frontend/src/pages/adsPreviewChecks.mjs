// UI-only preview. Never an authority for campaign approval or spending.
export const STEPS = ['Objectif', 'Mots-clés', 'Budget', 'Annonce', 'Mesure', 'Relecture', 'Création externe', 'Résultats']

export function previewEnabled(env) {
  return env?.DEV === true && env.VITE_ADS_PREVIEW === 'true'
}

export function emptyDraft() {
  return { campaignName: '', adGroupName: 'Groupe principal', objective: '', country: '', language: '', keywords: '', budget: '', start: '', end: '',
    landing: '', headlines: '', descriptions: '', measurement: '', conversionRate: '', contribution: '' }
}

export function lines(text) {
  return text.split('\n').map(s => s.trim()).filter(Boolean)
}

export function minorUnits(text) {
  if (typeof text !== 'string' || !/^\d{1,6}(?:[.,]\d{1,2})?$/.test(text.trim())) return null
  const [euros, cents = ''] = text.trim().replace(',', '.').split('.')
  const value = Number(euros) * 100 + Number(cents.padEnd(2, '0'))
  return value > 0 ? value : null
}

function validDay(value) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false
  const day = new Date(value + 'T00:00:00Z')
  return Number.isFinite(day.getTime()) && day.toISOString().slice(0, 10) === value
}

function sameHost(url, site) {
  try {
    const a = new URL(url), b = new URL(site)
    return a.protocol === 'https:' && b.protocol === 'https:' && a.host === b.host &&
      !a.username && !a.password && !a.hash && !/[\x00-\x20]/.test(url)
  } catch { return false }
}

export function stepError(step, draft, site) {
  switch (step) {
    case 0:
      return draft.campaignName.trim().length >= 3 && draft.campaignName.trim().length <= 100 && ['signup', 'paid_subscription'].includes(draft.objective) && /^[A-Z]{2}$/.test(draft.country) && /^[a-z]{2}$/.test(draft.language)
        ? '' : 'Nommez la campagne puis choisissez un objectif, un pays et une langue.'
    case 1: {
      const words = lines(draft.keywords)
      return words.length >= 1 && words.length <= 50 && words.every(w => w.length <= 100) &&
        new Set(words.map(w => w.normalize('NFC').toLowerCase().replace(/\s+/g, ' '))).size === words.length
        ? '' : 'Saisissez 1 à 50 mots-clés distincts (100 caractères maximum).'
    }
    case 2:
      return minorUnits(draft.budget) !== null && validDay(draft.start) && validDay(draft.end) && draft.end >= draft.start
        ? '' : 'Saisissez un budget quotidien positif en euros et des dates valides.'
    case 3:
      return sameHost(draft.landing, site) && lines(draft.headlines).length >= 3 && lines(draft.headlines).length <= 15 && lines(draft.descriptions).length >= 2 && lines(draft.descriptions).length <= 4
        ? '' : 'Indiquez une destination HTTPS du projet, 3 à 15 titres et 2 à 4 descriptions (format responsive search ad).'
    case 4:
      return ['planned', 'missing'].includes(draft.measurement) ? '' : 'Indiquez si une mesure est prévue ou reste à définir.'
    default: return ''
  }
}

export function readGscKeywords(response, project) {
  if (response?.project_id !== project || response.data_nature !== 'real' || !Array.isArray(response.keywords)) {
    throw new Error('Aucune donnée GSC réelle vérifiable pour ce projet.')
  }
  return response.keywords.slice(0, 100).filter(k => typeof k?.query === 'string' && k.query.trim() &&
    k.query.length <= 100 && !/[\x00-\x1f]/.test(k.query))
    .map(k => ({ query: k.query, impressions: Number.isFinite(k.impressions) ? k.impressions : null }))
}
