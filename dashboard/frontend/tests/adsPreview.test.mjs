import test from 'node:test'
import assert from 'node:assert/strict'
import { previewEnabled, emptyDraft, minorUnits, stepError, readGscKeywords } from '../src/pages/adsPreviewChecks.mjs'

test('preview is development-only and explicit', () => {
  assert.equal(previewEnabled({ DEV: true, VITE_ADS_PREVIEW: 'true' }), true)
  for (const env of [{}, { DEV: true }, { DEV: false, VITE_ADS_PREVIEW: 'true' }, { DEV: true, VITE_ADS_PREVIEW: 'false' }]) assert.equal(previewEnabled(env), false)
})
test('drafts are independent and incomplete by default', () => {
  const a = emptyDraft(), b = emptyDraft()
  a.keywords = 'test'
  assert.equal(b.keywords, '')
  for (let i = 0; i < 5; i++) assert.ok(stepError(i, b, 'https://example.com'))
})
test('budget cents without implied defaults', () => {
  assert.equal(minorUnits('30,50'), 3050)
  for (const invalid of ['', '0', '-1', '1e3', '1.001', 'NaN']) assert.equal(minorUnits(invalid), null)
})
test('dates and objective', () => {
  const d = { ...emptyDraft(), campaignName: 'Campagne test', objective: 'signup', country: 'FR', language: 'fr', budget: '30', start: '2027-02-28', end: '2027-03-01' }
  assert.equal(stepError(0, d), '')
  assert.equal(stepError(2, d), '')
  assert.ok(stepError(2, { ...d, start: '2027-02-30' }))
  assert.ok(stepError(2, { ...d, end: '2027-01-01' }))
})
test('keywords and destination controls', () => {
  const d = { ...emptyDraft(), keywords: 'CRM\ncrm', landing: 'https://example.com/offer', headlines: 'Titre un\nTitre deux\nTitre trois', descriptions: 'Texte un\nTexte deux' }
  assert.ok(stepError(1, d))
  assert.equal(stepError(1, { ...d, keywords: 'CRM' }), '')
  assert.equal(stepError(3, d, 'https://example.com'), '')
  assert.ok(stepError(3, { ...d, landing: 'https://example.com.evil.test' }, 'https://example.com'))
  assert.ok(stepError(3, { ...d, landing: 'https://user@example.com' }, 'https://example.com'))
})
test('GSC is scoped and fixtures rejected', () => {
  const data = { project_id: 'a', data_nature: 'real', keywords: [{ query: 'CRM', impressions: 10 }, { query: 'bad\nterm' }] }
  assert.deepEqual(readGscKeywords(data, 'a'), [{ query: 'CRM', impressions: 10 }])
  assert.throws(() => readGscKeywords(data, 'b'))
  assert.throws(() => readGscKeywords({ ...data, data_nature: 'fixture' }, 'a'))
})
