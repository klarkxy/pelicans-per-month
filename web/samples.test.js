import test from 'node:test'
import assert from 'node:assert/strict'
import {
  weightedCost,
  medianValue,
  pickMedianIndex,
  pickMedianSample,
  groupGalleryWorks,
  groupAuthorsLabel,
  samplePillTitle,
  formatSampleTime,
} from './samples.js'

const makeSample = (sample, usage, duration_ms, extra = {}) => ({
  sample,
  model: 'claude-sonnet-4-5',
  harness: 'claude-code',
  effort: 'high',
  author: 'alice',
  usage,
  duration_ms,
  ...extra,
})

test('weightedCost computes linear combination and rejects missing or non-finite usage', () => {
  const w = [3, 0.3, 3.75, 15]
  const s = makeSample('a_20261227T010000Z', {
    input: 100,
    cache_read: 1000,
    cache_write: 200,
    output: 50,
  })
  assert.equal(weightedCost(s, w), 300 + 300 + 750 + 750)
  assert.equal(
    weightedCost(makeSample('b', { input: 1, cache_read: null, cache_write: 0, output: 1 }), w),
    null,
  )
  assert.equal(weightedCost(makeSample('c', null), w), null)
  assert.equal(weightedCost(s, [1, 2, 3]), null)
  assert.equal(weightedCost(s, null), null)
})

test('pickMedianSample selects exact median for odd sample count using weighted cost', () => {
  const weights = [1, 0, 0, 10]
  const low = makeSample('a_20261227T010000Z', { input: 100, cache_read: 0, cache_write: 0, output: 10 }, 40000) // cost 200
  const mid = makeSample('b_20261227T020000Z', { input: 100, cache_read: 0, cache_write: 0, output: 40 }, 90000) // cost 500
  const high = makeSample('c_20261227T030000Z', { input: 100, cache_read: 0, cache_write: 0, output: 190 }, 20000) // cost 2000
  const list = [high, low, mid]
  assert.equal(pickMedianIndex(list, weights), 2)
  assert.equal(pickMedianSample(list, weights), mid)
})

test('pickMedianSample handles even sample count and deterministic tie-breaks', () => {
  const weights = [1, 0, 0, 0]
  // Costs: 100, 200, 220, 900 -> median = 210 -> |200-210|=10, |220-210|=10 (exact tie!)
  // Durations: 50s, 30s, 40s, 10s -> median duration = 35s -> |30-35|=5, |40-35|=5 -> smaller duration 30s wins!
  const s1 = makeSample('a_20261227T010000Z', { input: 100, cache_read: 0, cache_write: 0, output: 0 }, 50000)
  const s2 = makeSample('z_20261227T020000Z', { input: 200, cache_read: 0, cache_write: 0, output: 0 }, 30000)
  const s3 = makeSample('b_20261227T030000Z', { input: 220, cache_read: 0, cache_write: 0, output: 0 }, 40000)
  const s4 = makeSample('c_20261227T040000Z', { input: 900, cache_read: 0, cache_write: 0, output: 0 }, 10000)
  assert.equal(pickMedianSample([s1, s3, s2, s4], weights), s2)

  // Equal cost distance AND closer to median duration wins over extreme duration
  const d1 = makeSample('a_20261227T010000Z', { input: 100, cache_read: 0, cache_write: 0, output: 0 }, 10000)
  const d2 = makeSample('b_20261227T020000Z', { input: 100, cache_read: 0, cache_write: 0, output: 0 }, 20000)
  const d3 = makeSample('c_20261227T030000Z', { input: 200, cache_read: 0, cache_write: 0, output: 0 }, 21000)
  const d4 = makeSample('d_20261227T040000Z', { input: 200, cache_read: 0, cache_write: 0, output: 0 }, 90000)
  // medianCost = 150 (all |cost - 150| = 50), medianDur = 20500 -> d2 (20000) and d3 (21000) tie at dist 500 -> smaller dur d2 wins
  assert.equal(pickMedianSample([d4, d3, d2, d1], weights), d2)

  // Equal cost AND equal duration -> lexical sample ID tie-break
  const t1 = makeSample('bob_20261227T010000Z', { input: 100, cache_read: 0, cache_write: 0, output: 0 }, 25000)
  const t2 = makeSample('alice_20261227T020000Z', { input: 200, cache_read: 0, cache_write: 0, output: 0 }, 25000)
  assert.equal(pickMedianSample([t1, t2], weights), t2)
})

test('pickMedianSample preserves exact decimal precision for large costs and tiny weight diffs', () => {
  const weights = [0.1, 0.2, 0, 0]
  // 1.1 and 1.3 around median 1.2 have tiny float drift in |x - 1.2|
  const a = makeSample('z_20261227T010000Z', { input: 11, cache_read: 0, cache_write: 0, output: 0 }, 40000)
  const b = makeSample('a_20261227T020000Z', { input: 13, cache_read: 0, cache_write: 0, output: 0 }, 20000)
  assert.equal(pickMedianSample([a, b], weights), b)

  // Large cost where 1e-9 relative tolerance would wrongly swallow a real 0.001 difference
  const fineWeights = [1, 0.001, 0, 5.12]
  const c0 = makeSample('a_20261227T010000Z', { input: 1000000, cache_read: 0, cache_write: 0, output: 1000 }, 20000)
  const c1 = makeSample('b_20261227T020000Z', { input: 1000000, cache_read: 1, cache_write: 0, output: 1000 }, 10000)
  const c2 = makeSample('c_20261227T030000Z', { input: 1000000, cache_read: 2, cache_write: 0, output: 1000 }, 30000)
  assert.equal(pickMedianSample([c0, c1, c2], fineWeights), c1)
})

test('pickMedianSample falls back to duration when weights or usage are missing, and latest ID when duration is null', () => {
  const weights = [1, 1, 1, 1]
  // Partial missing usage: only valid-cost samples participate
  const noUsage = makeSample('a_20261227T010000Z', null, 15000)
  const valid1 = makeSample('b_20261227T020000Z', { input: 10, cache_read: 0, cache_write: 0, output: 0 }, 10000)
  const valid2 = makeSample('c_20261227T030000Z', { input: 30, cache_read: 0, cache_write: 0, output: 0 }, 20000)
  const valid3 = makeSample('d_20261227T040000Z', { input: 100, cache_read: 0, cache_write: 0, output: 0 }, 30000)
  assert.equal(pickMedianSample([noUsage, valid1, valid2, valid3], weights), valid2)

  // All usage missing with weights -> fall back to median duration
  const m1 = makeSample('a_20261227T010000Z', null, 10000)
  const m2 = makeSample('b_20261227T020000Z', null, 35000)
  const m3 = makeSample('c_20261227T030000Z', null, 90000)
  assert.equal(pickMedianSample([m3, m1, m2], weights), m2)

  // Unranked gallery group (no weights): picks median duration
  assert.equal(pickMedianSample([m3, m1, m2]), m2)

  // All durations null -> picks latest sample ID by timestamp (even if author sorts earlier)
  const n1 = makeSample('zoe_20261227T010000Z', null, null)
  const n2 = makeSample('alice_20261227T030000Z', null, null)
  const n3 = makeSample('bob_20261227T020000Z', null, null)
  assert.equal(pickMedianSample([n1, n2, n3]), n2)

  // Empty & single edge cases
  assert.equal(pickMedianSample([]), null)
  assert.equal(pickMedianIndex([]), -1)
  assert.equal(medianValue([]), null)
  assert.equal(pickMedianSample([n1]), n1)
})

test('groupGalleryWorks collapses (model, harness, effort) and selects median representative', () => {
  const w1 = makeSample('alice_20261227T010000Z', null, 10000, {
    model: 'gpt-5',
    harness: 'codex',
    effort: 'high',
    author: 'alice',
  })
  const w2 = makeSample('bob_20261227T020000Z', null, 45000, {
    model: 'gpt-5',
    harness: 'codex',
    effort: 'high',
    author: 'bob',
  })
  const w3 = makeSample('carol_20261227T030000Z', null, 90000, {
    model: 'gpt-5',
    harness: 'codex',
    effort: 'high',
    author: '匿名',
  })
  const wOtherEffort = makeSample('dave_20261227T040000Z', null, 20000, {
    model: 'gpt-5',
    harness: 'codex',
    effort: 'medium',
    author: 'dave',
  })
  const wOtherHarness = makeSample('erin_20261227T005000Z', null, 30000, {
    model: 'gpt-5',
    harness: 'cursor',
    effort: 'high',
    author: 'erin',
  })

  // Pass in newest-first gallery order
  const groups = groupGalleryWorks([wOtherEffort, w3, w2, w1, wOtherHarness])
  assert.equal(groups.length, 3)

  // Preserves newest-activity group order
  assert.equal(groups[0].effort, 'medium')
  assert.equal(groups[0].count, 1)
  assert.equal(groups[0].representative, wOtherEffort)

  // Combined group has 3 samples sorted chronologically, median is w2 (45000ms) at index 1
  assert.equal(groups[1].model, 'gpt-5')
  assert.equal(groups[1].harness, 'codex')
  assert.equal(groups[1].effort, 'high')
  assert.equal(groups[1].count, 3)
  assert.deepEqual(
    groups[1].samples.map((s) => s.sample),
    [w1.sample, w2.sample, w3.sample],
  )
  assert.equal(groups[1].medianIndex, 1)
  assert.equal(groups[1].representative, w2)
  assert.equal(groupAuthorsLabel(groups[1].samples), '2 位作者 + 匿名')

  // Third group is separate harness
  assert.equal(groups[2].harness, 'cursor')
  assert.equal(groups[2].count, 1)
  assert.equal(groupAuthorsLabel([w1]), '@alice')
  assert.equal(groupAuthorsLabel([w3]), '匿名')
  assert.equal(groupAuthorsLabel([w1, w2]), '2 位作者')
})

test('placeholder models stay independent while identical tagged models group', () => {
  const works = ['unknown', 'anonymous', 'unknown', 'anonymous', 'local:7b', 'local:7b', 'local:8b']
    .map((model, i) => makeSample(`work${i}`, null, 1000, { model, author: '匿名' }))
  const groups = groupGalleryWorks(works)
  assert.deepEqual(groups.map((g) => g.count), [1, 1, 1, 1, 2, 1])
  assert.deepEqual(groups.slice(0, 4).map((g) => g.representative), works.slice(0, 4))
  assert.equal(groups[4].model, 'local:7b')
  assert.equal(groups[5].model, 'local:8b')
})

test('formatSampleTime and samplePillTitle format concise metadata', () => {
  assert.equal(formatSampleTime('alice_20261227T123313Z'), '2026-12-27 12:33 UTC')
  assert.equal(formatSampleTime('no-ts'), '')
  const s = makeSample('alice_20261227T123313Z', null, 42500, { author: 'alice' })
  assert.equal(
    samplePillTitle(s, true),
    '42.5 秒 · 2026-12-27 12:33 UTC · @alice · 中位数代表',
  )
  assert.equal(
    samplePillTitle(makeSample('x', null, null, { author: '匿名' }), false),
    '耗时未知 · 匿名',
  )
  // Handles with underscores still extract timestamp cleanly
  assert.equal(
    formatSampleTime('foo_bar_20261228T091500Z'),
    '2026-12-28 09:15 UTC',
  )
})
