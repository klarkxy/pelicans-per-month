import test from 'node:test'
import assert from 'node:assert/strict'
import { value, points, equivalent, resolve, findRow } from './model.js'
const r = {
  plan: 'pro',
  group: ['a', 'b', 'high'],
  usd: 19.99,
  ppm_ratio: ['201', '2'],
  speed_ratio: ['5', '2'],
}
const price = { axis: 'price', multi: true }
test('integer subscription steps and exact scaling', () => {
  assert.equal(value(r, 1998, price), 0)
  assert.equal(value(r, 1999, price), 100)
  assert.equal(value(r, 3998, price), 201)
  assert.equal(value(r, 20000, price), 1005)
  assert.equal(equivalent(r, 999), 50)
  assert.deepEqual(points(r, 4000, price), [
    [0, 0],
    [1999, 100],
    [3998, 201],
    [4000, 201],
  ])
  assert.deepEqual(points(r, 4000, { ...price, multi: false }), [[1999, 100]])
})
test('one worker and quota ceiling', () => {
  const opts = { axis: 'time', budget: 3998, multi: true }
  assert.equal(value(r, 60, opts), 2)
  assert.equal(value(r, 6000, opts), 201)
  assert.equal(value(r, 3998, { ...price, minutes: 60 }), 2)
  assert.equal(value(r, 6000, { axis: 'time' }), 100)
})
test('field overrides never substitute another model or effort', () => {
  const group = resolve(
    { client: 'b' },
    { model: 'a', cells: [{ effort: 'high' }] },
    { effort: 'low' },
    0,
  )
  assert.equal(findRow([r], 'pro', group), r)
  assert.equal(findRow([r], 'pro', ['a', 'b', 'low']), undefined)
})

import { sampleIndex } from './model.js'
test('linked gallery keeps only counted samples and groups shared projections', () => {
  const a = { plan_name: 'A', samples: ['one', 'two'] }
  const b = { plan_name: 'B', samples: ['two'] }
  const index = sampleIndex([a, b, undefined, a])
  assert.deepEqual([...index.keys()], ['one', 'two'])
  assert.deepEqual([...index.get('two')], ['A', 'B'])
  assert.deepEqual([...index.get('one')], ['A'])
  assert.equal(sampleIndex([]).size, 0)
})

import { budgetCount, visibleIndices, quota } from './model.js'
test('budget cutoff includes exactly one, keeps decimals and restores hidden rows', () => {
  const plans = [{ usd: 200 }, { usd: 20 }, { usd: 30 }]
  const rows = (budget, mode) =>
    plans.map((p) => ({ count: budgetCount(p, budget, mode) }))
  for (const mode of ['whole', 'equal']) {
    assert.deepEqual(visibleIndices(rows(1999, mode)), [])
    assert.deepEqual(visibleIndices(rows(2000, mode)), [1])
    assert.deepEqual(visibleIndices(rows(19999, mode)), [1, 2])
    assert.deepEqual(visibleIndices(rows(20000, mode)), [0, 1, 2])
  }
  assert.equal(rows(5000, 'equal')[1].count, 2.5)
  assert.equal(rows(5000, 'whole')[1].count, 2)
  assert.equal(quota(r, 2.5), 251)
  assert.equal(quota({ ...r, ppm_ratio: ['100', '1'] }, 1.15), 115)
})

import { comparisonData } from './model.js'
test('cross-client estimates require explicit opt-in and never credit target plans in the gallery', () => {
  const native = {
    plan: 'google_ai_pro_us',
    plan_name: 'Google AI Pro',
    group: ['neon', 'agy-cli', 'high'],
    samples: ['one'],
  }
  const cross = {
    ...native,
    plan: 'devin_pro',
    plan_name: 'Devin Pro',
    cross_client: true,
  }
  const ranked = [native]
  assert.deepEqual(comparisonData(ranked, [cross]), [native])
  assert.deepEqual(comparisonData(ranked, [cross], { enabled: true }), [native])
  const matrix = comparisonData(ranked, [cross], true)
  assert.equal(findRow(matrix, 'devin_pro', native.group), cross)
  assert.equal(findRow(ranked, 'devin_pro', native.group), undefined)
  assert.deepEqual(
    [...sampleIndex(matrix).get('one')],
    ['Google AI Pro', '来源客户端 · agy-cli'],
  )
  assert.deepEqual(comparisonData([], [cross], false), [])
})

import { DAY_MINUTES, copiesAt, trajectories } from './model.js'
test('24h view combines only identical paths and keeps quota-specific stops', () => {
  assert.equal(DAY_MINUTES, 1440)
  const time = { axis: 'time', multi: true }
  const bigger = { ...r, plan: 'max', ppm_ratio: ['400', '1'] }
  const small = { ...r, plan: 'small', ppm_ratio: ['20', '1'] }
  assert.equal(trajectories([r, bigger], DAY_MINUTES, time).length, 1)
  assert.equal(trajectories([r, small], DAY_MINUTES, time).length, 2)
  assert.deepEqual(points(small, DAY_MINUTES, time), [
    [0, 0],
    [480, 20],
    [1440, 20],
  ])
  assert.equal(value(r, DAY_MINUTES, time), 60)
  assert.equal(value(small, DAY_MINUTES, time), 20)
  assert.equal(trajectories([r, bigger], 25000, price).length, 2)
  assert.equal(copiesAt(r, 20000, price), 10)
  assert.equal(copiesAt(r, 20000, { ...price, multi: false }), 1)
  assert.equal(copiesAt(r, 480, { ...time, budget: 1998 }), 0)
})
