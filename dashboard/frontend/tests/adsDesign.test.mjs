import test from 'node:test'
import assert from 'node:assert/strict'
import { scenario, adCombination } from '../src/pages/adsDesign.mjs'

test('no estimates without user assumptions', () => {
  assert.equal(scenario('30', '', '2', ''), null)
  assert.equal(scenario('30', '0,50', '', '15'), null)
  assert.equal(scenario('', '0,50', '2', '15'), null)
})
test('hypothetical spend and break-even, no invented LTV', () => {
  const s = scenario('30', '0,50', '2', '15')
  assert.equal(s.clicks, 60)
  assert.equal(s.conversions, 1.2)
  assert.equal(s.costPerSubscriber, 25)
  assert.equal(s.breakEvenCpc, 0.3)
  assert.equal(scenario('30', '0,50', '2', '').breakEvenCpc, null)
})
test('zero rate and budget smaller than a click are not successes', () => {
  assert.equal(scenario('30', '0,50', '0', '15').costPerSubscriber, null)
  assert.equal(scenario('0,10', '0,50', '2', '15').clicks, 0)
  assert.equal(scenario('0,10', '0,50', '2', '15').costPerSubscriber, null)
})
test('reject malformed rates and amounts', () => {
  for (const rate of ['101', '-1', '1e2', '2.333', 'NaN']) assert.equal(scenario('30', '0,50', rate, '15'), null)
  assert.equal(scenario('30', '0', '2', '15'), null)
})
test('ad sample reflects input and never invents copy', () => {
  assert.deepEqual(adCombination('', ''), { titles: [], descriptions: [] })
  assert.deepEqual(adCombination('A\nB\nC\nD', 'One\nTwo\nThree'), { titles: ['A', 'B', 'C'], descriptions: ['One', 'Two'] })
})
