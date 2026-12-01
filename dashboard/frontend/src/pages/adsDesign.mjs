import { minorUnits, lines } from './adsPreviewChecks.mjs'

// Hypothèses saisies par l'utilisateur, jamais une prévision Google.
export function scenario(budget, cpc, rate, contribution) {
  const budgetMinor = minorUnits(budget), cpcMinor = minorUnits(cpc)
  const contributionMinor = minorUnits(contribution)
  if (budgetMinor === null || cpcMinor === null || typeof rate !== 'string' || !/^\d{1,3}(?:[.,]\d{1,2})?$/.test(rate.trim())) return null
  const conversionRate = Number(rate.trim().replace(',', '.')) / 100
  if (conversionRate < 0 || conversionRate > 1) return null
  const clicks = Math.floor(budgetMinor / cpcMinor)
  const conversions = clicks * conversionRate
  return { clicks, conversions, costPerSubscriber: conversions > 0 ? (clicks * cpcMinor / 100) / conversions : null,
    breakEvenCpc: contributionMinor === null ? null : contributionMinor / 100 * conversionRate }
}

export function adCombination(headlines, descriptions) {
  return { titles: lines(headlines).slice(0, 3), descriptions: lines(descriptions).slice(0, 2) }
}
