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
