import test from 'node:test'
import assert from 'node:assert/strict'
import { usageProfile, quotaProjection } from './model.js'
const work = (input, cache_read, cache_write, output) => ({
  usage: { input, cache_read, cache_write, output },
})
const plan = {
  standard_mix: [0.055, 0.94, 0, 0.005],
  weights: [3, 0.15, 0, 15],
  monthly_tokens: 23995000000,
}
test('Ultra Neon high distinguishes input hits and total-token share', () => {
  const { mix, hit } = usageProfile([work(95254, 676060, 0, 54936)])
  assert.equal(hit, 676060 / 771314)
  assert.equal(mix[1], 676060 / 826250)
  const q = quotaProjection(plan, mix)
  assert.equal(Math.round(q.tokens), 6236449301)
  assert.equal(Math.floor(q.tokens / 826250), 7547)
  assert.equal(quotaProjection(plan, plan.standard_mix).factor, 1)
})
test('pool by token volume, including billed writes in input', () => {
  const { hit, mix } = usageProfile([work(1, 0, 0, 1), work(0, 8, 1, 1)])
  assert.equal(hit, 0.8)
  assert.deepEqual(mix, [1 / 12, 8 / 12, 1 / 12, 2 / 12])
  const r = {
    standard_mix: [0.25, 0.25, 0.25, 0.25],
    weights: [1, 2, 3, 4],
    monthly_tokens: 100,
  }
  assert.ok(Math.abs(quotaProjection(r, mix).factor - 30 / 28) < 1e-12)
})
test('unknown counts are not zero or invented cache hits', () => {
  for (const s of [[], [work(0, 0, 0, 0)], [work(9, 1, null, 5)]]) {
    const profile = usageProfile(s)
    assert.equal(profile.hit, null)
    assert.equal(quotaProjection(plan, profile.mix), null)
  }
  assert.deepEqual(usageProfile([work(1, 0, 0, null)]), { hit: 0, mix: null })
})
