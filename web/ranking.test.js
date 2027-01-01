import test from 'node:test'
import assert from 'node:assert/strict'
import {
  basePlanId,
  basePlanName,
  dedupKey,
  entryId,
  filterOptions,
  metrics,
  mergeRankUrlRole,
  orderedEfforts,
  parseTabHash,
  planVariantLabel,
  planVariantsFor,
  rankingFilters,
  rankRows,
  stateForRole,
  variantSwitcherLabel,
} from './ranking.js'
import {
  boardRoleOptions,
  coverage,
  modelRole,
  resolveBoardRole,
  resolveRole,
  roleOptions,
} from './tiers.js'

const base = Object.freeze({
  plan: 'pro_20',
  plan_name: 'Pro 20x',
  group: ['gpt-5.6-luna', 'codex-cli', 'high'],
  usd: 200,
  ppm: 1200,
  pph: 4.625,
  per_usd: 6.002,
})
const fast = {
  ...base,
  group: ['gpt-5.6-luna', 'codex-cli', 'low'],
  ppm: 1000,
  pph: 8.325,
  per_usd: 5.001,
}
const mini = {
  ...base,
  plan: 'mini',
  plan_name: 'Mini',
  usd: 19.99,
  ppm: 440,
  per_usd: 22.014,
}
const rows = Object.freeze([mini, fast, base])
const rank = (options) => rankRows(rows, rankingFilters(rows, options))

test('sort each published metric with dedup off or on without mutating the report', () => {
  assert.deepEqual(
    metrics.map(([id, , , , abbr]) => [id, abbr]),
    [
      ['ppm', 'PPM'],
      ['per_usd', 'PPU'],
      ['pph', 'PPH'],
    ],
  )
  // Default dedup=true collapses (pro_20, gpt-5.6-luna, codex-cli) to its best effort
  assert.deepEqual(
    rank().map((e) => e.row),
    [base, mini],
  )
  assert.deepEqual(
    rank({ metric: 'pph' }).map((e) => e.row),
    [fast, mini],
  )
  // dedup=false exposes every effort row
  assert.deepEqual(
    rank({ dedup: false }).map((e) => e.row),
    [base, fast, mini],
  )
  assert.deepEqual(
    rank({ metric: 'per_usd', dedup: false }).map((e) => e.row),
    [mini, base, fast],
  )
  assert.deepEqual(
    rank({ metric: 'pph', dedup: false }).map((e) => e.row),
    [fast, mini, base],
  )
  assert.notEqual(entryId(fast), entryId(base))
  assert.equal(dedupKey(fast), dedupKey(base))
  assert.equal(rank({ dedup: false })[1].share, 1000 / 1200)
  assert.equal(rank({ effort: 'low' })[0].share, 1)
})

test('dedup keeps every distinct (plan, model, client) while collapsing effort spam', () => {
  const goGlmHigh = {
    plan: 'opencode_go',
    plan_name: 'OpenCode Go',
    group: ['glm-5.3', 'opencode', 'high'],
    usd: 10,
    ppm: 180,
    pph: 3.1,
    per_usd: 18,
  }
  const goGlmLow = {
    ...goGlmHigh,
    group: ['glm-5.3', 'opencode', 'low'],
    ppm: 320,
    pph: 6.4,
    per_usd: 32,
  }
  const goHy4 = {
    ...goGlmHigh,
    group: ['hy4', 'opencode', 'high'],
    ppm: 260,
    pph: 5.2,
    per_usd: 26,
  }
  const goKimi = {
    ...goGlmHigh,
    group: ['kimi-k3.1-pro', 'opencode', 'high'],
    ppm: 210,
    pph: 4.1,
    per_usd: 21,
  }
  const goDsFlash = {
    ...goGlmHigh,
    group: ['deepseek-v4.1-flash', 'opencode', 'high'],
    ppm: 900,
    pph: 9.5,
    per_usd: 90,
  }
  const goGlmFlash = {
    ...goGlmHigh,
    group: ['glm-5.3-flash', 'opencode', 'high'],
    ppm: 750,
    pph: 8.8,
    per_usd: 75,
  }
  const pool = [goGlmHigh, goGlmLow, goHy4, goKimi, goDsFlash, goGlmFlash]

  // Default role is flagship (主力榜): keeps 3 flagship models under OpenCode Go and collapses glm-5.3 to its winning low effort
  const flagshipDeduped = rankRows(pool, rankingFilters(pool))
  assert.deepEqual(
    flagshipDeduped.map((e) => e.row),
    [goGlmLow, goHy4, goKimi],
  )

  // role='all' (全榜) with dedup=true keeps all 5 models under OpenCode Go and collapses glm-5.3 to low
  const deduped = rankRows(pool, rankingFilters(pool, { role: 'all' }))
  assert.deepEqual(
    deduped.map((e) => e.row),
    [goDsFlash, goGlmFlash, goGlmLow, goHy4, goKimi],
  )

  // dedup=false under role='all' returns all 6 rows
  const allEfforts = rankRows(
    pool,
    rankingFilters(pool, { role: 'all', dedup: false }),
  )
  assert.equal(allEfforts.length, 6)

  // Picking a specific effort returns that effort cleanly even with dedup=true
  const highOnly = rankRows(
    pool,
    rankingFilters(pool, { role: 'all', effort: 'high' }),
  )
  assert.deepEqual(
    highOnly.map((e) => e.row),
    [goDsFlash, goGlmFlash, goHy4, goKimi, goGlmHigh],
  )
})

test('search applies all terms, ignores punctuation and case, and combines exact filters', () => {
  assert.deepEqual(
    rank({ query: '  GPT5.6   codex cli  pro', dedup: false }).map(
      (e) => e.row,
    ),
    [base, fast],
  )
  assert.deepEqual(
    rank({ query: 'gpt-5.6-luna', effort: 'high', ceiling: 19.99 }).map(
      (e) => e.row,
    ),
    [mini],
  )
  assert.deepEqual(rank({ ceiling: 19.98 }), [])
  assert.deepEqual(rank({ effort: 'low', query: 'Mini' }), [])
  assert.equal(rank({ best: true, effort: 'low' })[0].row, fast)
  assert.deepEqual(
    rank({ best: true }).map((e) => e.row),
    [base, mini],
  )
  // Legacy shared link with best: false preserves expanded effort rows
  assert.equal(rankingFilters(rows, { best: false }).dedup, false)
  assert.deepEqual(
    rank({ best: false }).map((e) => e.row),
    [base, fast, mini],
  )
  // Explicit dedup takes precedence over legacy best
  assert.equal(rankingFilters(rows, { best: false, dedup: true }).dedup, true)
})

test('retain tied places across distinct groups and pick one winner per group', () => {
  const tieEffort = { ...base, group: ['gpt-5.6-luna', 'codex-cli', 'medium'] }
  const otherModel = { ...base, group: ['b', 'cli', 'high'] }
  const shared = [mini, otherModel, tieEffort, fast, base]
  const deduped = rankRows(shared, rankingFilters(shared, { dedup: true }))
  assert.deepEqual(
    deduped.map((e) => e.row),
    [otherModel, tieEffort, mini],
  )
  assert.deepEqual(
    deduped.map((e) => e.place),
    [1, 1, 3],
  )
  assert.deepEqual(
    deduped.map((e) => e.share),
    [1, 1, 440 / 1200],
  )
  const zero = [{ ...mini, ppm: 0 }]
  assert.equal(rankRows(zero, rankingFilters(zero))[0].share, 0)
})

test('plan variant helpers strip annual/peak/offpeak suffixes and format labels cleanly', () => {
  assert.equal(
    basePlanId('minimax_m_plan_explore_cn_annual_offpeak'),
    'minimax_m_plan_explore_cn',
  )
  assert.equal(
    basePlanId('minimax_m_plan_explore_cn_annual_peak'),
    'minimax_m_plan_explore_cn',
  )
  assert.equal(
    basePlanId('minimax_m_plan_explore_cn_offpeak'),
    'minimax_m_plan_explore_cn',
  )
  assert.equal(
    basePlanId('minimax_m_plan_explore_cn_peak'),
    'minimax_m_plan_explore_cn',
  )
  assert.equal(basePlanId('stepfun_pro_cn_offpeak'), 'stepfun_pro_cn')
  assert.equal(basePlanId('minimax_m_plan_build_cn_annual_day'), 'minimax_m_plan_build_cn')
  assert.equal(basePlanId('minimax_m_plan_build_cn_annual_night'), 'minimax_m_plan_build_cn')
  assert.equal(basePlanId('minimax_m_plan_build_cn_day'), 'minimax_m_plan_build_cn')
  assert.equal(basePlanId('minimax_m_plan_build_cn_night'), 'minimax_m_plan_build_cn')
  assert.equal(basePlanId('chatgpt_pro_20x'), 'chatgpt_pro_20x')

  const annualOffpeak = {
    plan: 'minimax_m_plan_explore_cn_annual_offpeak',
    plan_name: 'MiniMax M Plan Explore (CN Annual) 闲时',
  }
  const monthlyPeak = {
    plan: 'minimax_m_plan_explore_cn_peak',
    plan_name: 'MiniMax M Plan Explore (CN) 忙时',
  }
  const annualNight = {
    plan: 'minimax_m_plan_build_cn_annual_night',
    plan_name: 'MiniMax M Plan Build (CN Annual) 夜间',
  }
  const monthlyDay = {
    plan: 'minimax_m_plan_build_cn_day',
    plan_name: 'MiniMax M Plan Build (CN) 日间',
  }
  assert.equal(basePlanName(annualOffpeak), 'MiniMax M Plan Explore (CN)')
  assert.equal(basePlanName(monthlyPeak), 'MiniMax M Plan Explore (CN)')
  assert.equal(basePlanName(annualNight), 'MiniMax M Plan Build (CN)')
  assert.equal(basePlanName(monthlyDay), 'MiniMax M Plan Build (CN)')
  assert.equal(planVariantLabel(annualOffpeak), '年付 闲时')
  assert.equal(planVariantLabel(monthlyPeak), '忙时')
  assert.equal(planVariantLabel(monthlyPeak, { includeMonthly: true }), '月付 忙时')
  assert.equal(planVariantLabel(annualNight), '年付 夜间')
  assert.equal(planVariantLabel(monthlyDay), '日间')
  assert.equal(planVariantLabel(monthlyDay, { includeMonthly: true }), '月付 日间')

  const dayNightPool = [
    { ...annualNight, group: ['minimax-m4', 'mcode', 'high'], usd: 57.66, ppm: 200, pph: 5.0, per_usd: 3.469 },
    { plan: 'minimax_m_plan_build_cn_night', plan_name: 'MiniMax M Plan Build (CN) 夜间', group: ['minimax-m4', 'mcode', 'high'], usd: 69.19, ppm: 200, pph: 5.0, per_usd: 2.891 },
    { plan: 'minimax_m_plan_build_cn_annual_day', plan_name: 'MiniMax M Plan Build (CN Annual) 日间', group: ['minimax-m4', 'mcode', 'high'], usd: 57.66, ppm: 100, pph: 5.0, per_usd: 1.734 },
    { ...monthlyDay, group: ['minimax-m4', 'mcode', 'high'], usd: 69.19, ppm: 100, pph: 5.0, per_usd: 1.445 },
  ]
  const dnPpm = rankRows(dayNightPool, rankingFilters(dayNightPool, { metric: 'ppm' }))
  assert.equal(dnPpm.length, 1)
  assert.equal(dnPpm[0].row.plan, 'minimax_m_plan_build_cn_day')
  assert.equal(dnPpm[0].variantCount, 4)
  assert.equal(dnPpm[0].variantLabel, '日间')
  const dnPph = rankRows(dayNightPool, rankingFilters(dayNightPool, { metric: 'pph' }))
  assert.equal(dnPph[0].row.plan, 'minimax_m_plan_build_cn_day')
  const dnUsd = rankRows(dayNightPool, rankingFilters(dayNightPool, { metric: 'per_usd' }))
  assert.equal(dnUsd[0].row.plan, 'minimax_m_plan_build_cn_day')
  // Explicit search for 夜间 still surfaces the night variant cleanly.
  const dnNightSearch = rankRows(
    dayNightPool,
    rankingFilters(dayNightPool, { metric: 'per_usd', query: '夜间' }),
  )
  assert.equal(dnNightSearch.length, 1)
  assert.equal(dnNightSearch[0].row.plan, 'minimax_m_plan_build_cn_annual_night')
  assert.deepEqual(
    planVariantsFor(dayNightPool, dnPpm[0].row).map((v, _, arr) => variantSwitcherLabel(v, arr)),
    ['月付 日间', '月付 夜间', '年付 日间', '年付 夜间'],
  )
})

test('MiniMax 4x4=16 billing/period variants stay on monthly regular baseline on leaderboard while drawer keeps all 4 variants', () => {
  const tiers = [
    ['go', 'Go', 40, 80, 5, 4],
    ['explore', 'Explore', 120, 240, 15, 12],
    ['build', 'Build', 300, 600, 35, 28],
    ['scale', 'Scale', 800, 1600, 80, 64],
  ]
  const minimaxRows = []
  for (const [slug, title, peakPpm, offpeakPpm, monthlyUsd, annualUsd] of tiers) {
    // Deliberately put annual & offpeak BEFORE monthly peak in report order
    minimaxRows.push(
      {
        plan: `minimax_m_plan_${slug}_cn_annual_offpeak`,
        plan_name: `MiniMax M Plan ${title} (CN Annual) 闲时`,
        group: ['minimax-m4', 'mcode', 'high'],
        usd: annualUsd,
        ppm: offpeakPpm,
        pph: 5.5,
        per_usd: Number((offpeakPpm / annualUsd).toFixed(3)),
      },
      {
        plan: `minimax_m_plan_${slug}_cn_offpeak`,
        plan_name: `MiniMax M Plan ${title} (CN) 闲时`,
        group: ['minimax-m4', 'mcode', 'high'],
        usd: monthlyUsd,
        ppm: offpeakPpm,
        pph: 5.5,
        per_usd: Number((offpeakPpm / monthlyUsd).toFixed(3)),
      },
      {
        plan: `minimax_m_plan_${slug}_cn_annual_peak`,
        plan_name: `MiniMax M Plan ${title} (CN Annual) 忙时`,
        group: ['minimax-m4', 'mcode', 'high'],
        usd: annualUsd,
        ppm: peakPpm,
        pph: 5.5,
        per_usd: Number((peakPpm / annualUsd).toFixed(3)),
      },
      {
        plan: `minimax_m_plan_${slug}_cn_peak`,
        plan_name: `MiniMax M Plan ${title} (CN) 忙时`,
        group: ['minimax-m4', 'mcode', 'high'],
        usd: monthlyUsd,
        ppm: peakPpm,
        pph: 5.5,
        per_usd: Number((peakPpm / monthlyUsd).toFixed(3)),
      },
    )
  }
  assert.equal(minimaxRows.length, 16)

  // Under all three metrics (ppm, pph, per_usd), default leaderboard uses monthly peak (standard baseline),
  // keeping annual & offpeak variants inside the detail drawer.
  for (const metric of ['ppm', 'pph', 'per_usd']) {
    const ranked = rankRows(minimaxRows, rankingFilters(minimaxRows, { metric }))
    assert.equal(ranked.length, 4)
    assert.ok(
      ranked.every((e) => e.row.plan.endsWith('_cn_peak') && e.variantCount === 4),
      `metric=${metric} should select monthly peak`,
    )
  }
  const byPpm = rankRows(minimaxRows, rankingFilters(minimaxRows, { metric: 'ppm' }))
  assert.deepEqual(
    byPpm.map((e) => [e.row.plan, e.variantCount]),
    [
      ['minimax_m_plan_scale_cn_peak', 4],
      ['minimax_m_plan_build_cn_peak', 4],
      ['minimax_m_plan_explore_cn_peak', 4],
      ['minimax_m_plan_go_cn_peak', 4],
    ],
  )

  // Budget filter options reflect standard monthly prices ($5/$15/$35/$80), NOT discounted annual prices ($64 -> not <= $50, $28 -> not <= $20).
  const budgetOpts = filterOptions(
    minimaxRows,
    rankingFilters(minimaxRows, { metric: 'per_usd' }),
    { extraBudgets: [30] },
  )
  const countAt30 = budgetOpts.budgets.find((b) => b.value === 30)?.count
  assert.equal(countAt30, 2) // Go ($5) and Explore ($15) only; annual Build ($28) is excluded

  // Searching explicitly for Annual or punctuated variants (off-peak, 闲 时) still surfaces matching variants
  const annualSearch = rankRows(
    minimaxRows,
    rankingFilters(minimaxRows, { query: 'Explore Annual' }),
  )
  assert.equal(annualSearch.length, 1)
  assert.equal(annualSearch[0].row.plan, 'minimax_m_plan_explore_cn_annual_offpeak')
  assert.equal(annualSearch[0].variantCount, 4)
  assert.equal(annualSearch[0].variantLabel, '年付 闲时')

  for (const q of ['Explore off-peak', 'Explore off peak', 'Explore 闲 时']) {
    const punctuated = rankRows(
      minimaxRows,
      rankingFilters(minimaxRows, { metric: 'per_usd', query: q }),
    )
    assert.equal(punctuated.length, 1, `query=${q}`)
    assert.equal(
      punctuated[0].row.plan,
      'minimax_m_plan_explore_cn_annual_offpeak',
      `query=${q}`,
    )
  }

  // Cross-effort consistency: an effort with only an annual/offpeak row cannot beat another effort's standard row
  const crossEffortPool = [
    {
      plan: 'minimax_m_plan_build_cn_peak',
      plan_name: 'MiniMax M Plan Build (CN) 忙时',
      group: ['minimax-m4', 'mcode', 'high'],
      usd: 69.19,
      ppm: 200,
      pph: 5.0,
      per_usd: 2.891,
    },
    {
      plan: 'minimax_m_plan_build_cn_annual_offpeak',
      plan_name: 'MiniMax M Plan Build (CN Annual) 闲时',
      group: ['minimax-m4', 'mcode', 'low'],
      usd: 57.66,
      ppm: 500,
      pph: 8.0,
      per_usd: 8.672,
    },
  ]
  const crossRanked = rankRows(
    crossEffortPool,
    rankingFilters(crossEffortPool, { metric: 'per_usd' }),
  )
  assert.equal(crossRanked.length, 1)
  assert.equal(crossRanked[0].row.plan, 'minimax_m_plan_build_cn_peak')

  // dedup=false expands all 16 raw rows with variantCount=1
  const expanded = rankRows(
    minimaxRows,
    rankingFilters(minimaxRows, { dedup: false }),
  )
  assert.equal(expanded.length, 16)
  assert.ok(expanded.every((e) => e.variantCount === 1))

  // planVariantsFor returns all 4 variants in clean 月付 忙时 | 月付 闲时 | 年付 忙时 | 年付 闲时 order
  const exploreVariants = planVariantsFor(minimaxRows, byPpm[2].row)
  assert.deepEqual(
    exploreVariants.map((v) => variantSwitcherLabel(v, exploreVariants)),
    ['月付 忙时', '月付 闲时', '年付 忙时', '年付 闲时'],
  )

  // Period-only plan (no annual variant) stays on standard row under all metrics while drawer keeps both variants
  const stepStandard = {
    plan: 'stepfun_pro_cn',
    plan_name: 'StepFun Pro (CN)',
    group: ['step-5', 'opencode', 'high'],
    usd: 20,
    ppm: 300,
    pph: 5.0,
    per_usd: 15,
  }
  const stepOffpeak = {
    plan: 'stepfun_pro_cn_offpeak',
    plan_name: 'StepFun Pro (CN) 闲时',
    group: ['step-5', 'opencode', 'high'],
    usd: 20,
    ppm: 600,
    pph: 5.0,
    per_usd: 30,
  }
  const stepPool = [stepOffpeak, stepStandard]
  for (const metric of ['pph', 'ppm', 'per_usd']) {
    const stepRanked = rankRows(
      stepPool,
      rankingFilters(stepPool, { metric }),
    )
    assert.equal(stepRanked.length, 1)
    assert.equal(stepRanked[0].row.plan, 'stepfun_pro_cn')
    assert.equal(stepRanked[0].variantCount, 2)
    assert.equal(stepRanked[0].variantLabel, '标准')
  }
  assert.deepEqual(
    planVariantsFor(stepPool, stepStandard).map((v, _, arr) =>
      variantSwitcherLabel(v, arr),
    ),
    ['标准', '闲时'],
  )

  // A plan that ONLY has an offpeak/annual row (no standard sibling) is still kept rather than dropped
  const offpeakOnly = rankRows(
    [stepOffpeak],
    rankingFilters([stepOffpeak], { metric: 'ppm' }),
  )
  assert.equal(offpeakOnly.length, 1)
  assert.equal(offpeakOnly[0].row.plan, 'stepfun_pro_cn_offpeak')
})

test('two-board leaderboard defaults to flagship when present and normalizes legacy role URLs cleanly', () => {
  const flagship = {
    ...base,
    group: ['gpt-6.3-astra', 'codex-cli', 'low'],
    ppm: 70,
  }
  const quick = {
    ...base,
    group: ['gpt-6-luna', 'codex-cli', 'max'],
    ppm: 8000,
  }
  const secondary = {
    ...base,
    group: ['claude-sonnet-5.6', 'claude-code', 'high'],
    ppm: 9999,
  }
  const sample = [quick, flagship, secondary]
  const filtered = (config) =>
    rankRows(sample, rankingFilters(sample, config)).map((e) => e.row)

  // Default role is 'flagship' (主力榜) when flagship rows exist
  assert.equal(rankingFilters(sample).role, 'flagship')
  assert.deepEqual(filtered(), [flagship])
  assert.deepEqual(filtered({ role: 'flagship' }), [flagship])
  assert.deepEqual(filtered({ role: 'main' }), [flagship])
  assert.deepEqual(filtered({ role: 'flagship', effort: 'max' }), [])

  // Explicit 'all' and legacy 'other'/'fast'/'unknown'/invalid all normalize to 'all' (全榜)
  assert.deepEqual(filtered({ role: 'all' }), [secondary, quick, flagship])
  assert.deepEqual(filtered({ role: 'other' }), [secondary, quick, flagship])
  assert.deepEqual(filtered({ role: 'fast' }), [secondary, quick, flagship])
  assert.deepEqual(filtered({ role: 'unknown' }), [secondary, quick, flagship])
  assert.deepEqual(filtered({ role: 'made-up' }), [secondary, quick, flagship])

  // Legacy shared link targeting a model/client moved out of flagship widens to 全榜
  // so the restored rows and active board pill count always match
  const movedModelState = rankingFilters(sample, {
    role: 'flagship',
    model: 'claude-sonnet-5.6',
    client: 'claude-code',
  })
  assert.equal(movedModelState.role, 'all')
  assert.equal(movedModelState.model, 'claude-sonnet-5.6')
  assert.equal(movedModelState.client, 'claude-code')
  const movedRows = rankRows(sample, movedModelState)
  assert.deepEqual(
    movedRows.map((e) => e.row),
    [secondary],
  )
  const movedOpts = filterOptions(sample, movedModelState)
  assert.equal(
    movedOpts.roles.find((r) => r.id === movedModelState.role).count,
    movedRows.length,
  )

  const movedClientState = rankingFilters(sample, {
    role: 'flagship',
    client: 'claude-code',
  })
  assert.equal(movedClientState.role, 'all')
  assert.deepEqual(
    rankRows(sample, movedClientState).map((e) => e.row),
    [secondary],
  )

  // When zero flagship rows exist, default role falls back to 'all' (全榜)
  const otherOnly = [quick, secondary]
  assert.equal(rankingFilters(otherOnly).role, 'all')
  assert.equal(rankingFilters(otherOnly, { role: 'flagship' }).role, 'all')
  assert.deepEqual(
    filterOptions(otherOnly, rankingFilters(otherOnly)).roles.map((r) => [
      r.id,
      r.label,
      r.count,
    ]),
    [['all', '全榜', 2]],
  )

  assert.equal(modelRole('kimi-k3.2-flash'), 'other')
  assert.equal(modelRole('gemini-4-neon'), 'flagship')
  assert.equal(modelRole('minimax-m4'), 'flagship')
  assert.equal(modelRole('future-pro'), 'other')
  assert.equal(modelRole('mystery-v1'), 'other')
  assert.equal(resolveRole(['claude-opus-6']), 'all')
  assert.equal(resolveBoardRole(['claude-opus-6']), 'flagship')
  assert.deepEqual(
    roleOptions(['gpt-6-luna', 'gemini-4-neon', 'mystery-v1']).map((r) => r[0]),
    ['all', 'flagship', 'other'],
  )
  assert.deepEqual(boardRoleOptions(['gpt-6-luna', 'gemini-4-neon']), [
    ['flagship', '主力榜'],
    ['all', '全榜'],
  ])
})

test('filterOptions shows 2 board tabs (主力榜 then 全榜) and cross-links filters with live counts', () => {
  const r1 = {
    plan: 'cc_max',
    plan_name: 'Claude Max',
    group: ['claude-opus-5.6', 'claude-code', 'high'],
    usd: 100,
    ppm: 300,
    pph: 4,
    per_usd: 3,
  }
  const r2 = {
    plan: 'cc_max',
    plan_name: 'Claude Max',
    group: ['claude-opus-5.6', 'claude-code', 'low'],
    usd: 100,
    ppm: 500,
    pph: 7,
    per_usd: 5,
  }
  const r3 = {
    plan: 'go',
    plan_name: 'OpenCode Go',
    group: ['glm-5.3', 'opencode', 'medium'],
    usd: 10,
    ppm: 400,
    pph: 6,
    per_usd: 40,
  }
  const r4 = {
    plan: 'codex_plus',
    plan_name: 'Codex Plus',
    group: ['gpt-6-luna', 'codex-cli', 'high'],
    usd: 20,
    ppm: 1200,
    pph: 10,
    per_usd: 60,
  }
  const pool = [r1, r2, r3, r4]

  // Default state: flagship (主力榜) + dedup=true -> 2 flagship rows, 3 total rows on 全榜
  const baseOpts = filterOptions(pool, rankingFilters(pool))
  assert.deepEqual(
    baseOpts.roles.map((r) => [r.id, r.label, r.count]),
    [
      ['flagship', '主力榜', 2],
      ['all', '全榜', 3],
    ],
  )
  assert.deepEqual(baseOpts.models, ['claude-opus-5.6', 'glm-5.3'])
  assert.deepEqual(baseOpts.clients, ['claude-code', 'opencode'])

  // Switching to 全榜 exposes all models and clients
  const allOpts = filterOptions(pool, rankingFilters(pool, { role: 'all' }))
  assert.deepEqual(allOpts.models, [
    'claude-opus-5.6',
    'glm-5.3',
    'gpt-6-luna',
  ])
  assert.deepEqual(allOpts.clients, ['claude-code', 'codex-cli', 'opencode'])

  // Filtering to flagship + budget <= $20 leaves only glm-5.3 / opencode / medium
  const narrowState = rankingFilters(pool, { role: 'flagship', ceiling: 20 })
  const narrowOpts = filterOptions(pool, narrowState)
  assert.deepEqual(narrowOpts.models, ['glm-5.3'])
  assert.deepEqual(narrowOpts.clients, ['opencode'])
  assert.deepEqual(narrowOpts.efforts, [
    { id: 'low', count: 0 },
    { id: 'medium', count: 1 },
    { id: 'high', count: 0 },
  ])
  // Role counts under ceiling <= $20: flagship=1 (glm-5.3), all=2 (glm-5.3 + gpt-6-luna)
  assert.deepEqual(
    narrowOpts.roles.map((r) => [r.id, r.count]),
    [
      ['flagship', 1],
      ['all', 2],
    ],
  )

  // Selecting an 'other'-only client='codex-cli' on 全榜 clears incompatible client when computing 主力榜 count -> shows 2 (not 0!)
  const byOtherClient = filterOptions(
    pool,
    rankingFilters(pool, { role: 'all', client: 'codex-cli' }),
  )
  assert.deepEqual(byOtherClient.models, ['gpt-6-luna'])
  assert.deepEqual(byOtherClient.clients, [
    'claude-code',
    'codex-cli',
    'opencode',
  ])
  assert.deepEqual(
    byOtherClient.roles.map((r) => [r.id, r.count]),
    [
      ['flagship', 2],
      ['all', 1],
    ],
  )
  const switchedToFlagship = stateForRole(
    pool,
    rankingFilters(pool, {
      role: 'all',
      model: 'gpt-6-luna',
      client: 'codex-cli',
    }),
    'flagship',
  )
  assert.equal(switchedToFlagship.role, 'flagship')
  assert.equal(switchedToFlagship.model, '')
  assert.equal(switchedToFlagship.client, '')
  assert.equal(rankRows(pool, switchedToFlagship).length, 2)

  // Selecting flagship client='claude-code' preserves it when switching to 全榜
  const byFlagshipClient = filterOptions(
    pool,
    rankingFilters(pool, { role: 'flagship', client: 'claude-code' }),
  )
  assert.deepEqual(
    byFlagshipClient.roles.map((r) => [r.id, r.count]),
    [
      ['flagship', 1],
      ['all', 1],
    ],
  )
  assert.deepEqual(
    byFlagshipClient.budgets.map((b) => [b.value, b.count]),
    [
      [20, 0],
      [50, 0],
      [100, 2],
      [200, 2],
    ],
  )

  // Non-preset shared ceiling survives when switching to another budget preset via extraBudgets
  const withCustom = filterOptions(
    pool,
    rankingFilters(pool, { role: 'all', ceiling: 50 }),
    { extraBudgets: [30] },
  )
  assert.ok(withCustom.budgets.some((b) => b.value === 30 && b.count === 2))
})

test('URL hash and query role parsing round-trips 主力榜, 全榜, and legacy role params cleanly', () => {
  assert.deepEqual(parseTabHash('#rank'), {
    id: 'rank',
    payload: '',
    query: '',
  })
  assert.deepEqual(parseTabHash('#rank?role=all'), {
    id: 'rank',
    payload: '',
    query: 'role=all',
  })
  assert.deepEqual(
    parseTabHash('#rank=%7B%22role%22%3A%22flagship%22%7D'),
    {
      id: 'rank',
      payload: '%7B%22role%22%3A%22flagship%22%7D',
      query: '',
    },
  )

  // Initial load reads ?role=... from location.search
  assert.deepEqual(
    mergeRankUrlRole(undefined, { search: '?role=all', initialLoad: true }),
    { role: 'all' },
  )
  // Later tab switches ignore location.search so user choice is preserved
  assert.equal(
    mergeRankUrlRole(undefined, { search: '?role=all', initialLoad: false }),
    undefined,
  )
  // Explicit #rank?role=... always applies
  assert.deepEqual(
    mergeRankUrlRole(undefined, { hashQuery: 'role=main', initialLoad: false }),
    { role: 'main' },
  )
  // Explicit hash JSON config role takes precedence over query string
  assert.deepEqual(
    mergeRankUrlRole(
      { role: 'flagship', metric: 'pph' },
      { search: '?role=all', initialLoad: true },
    ),
    { role: 'flagship', metric: 'pph' },
  )
  // Hash JSON config without role inherits query role on initial load
  assert.deepEqual(
    mergeRankUrlRole(
      { metric: 'pph' },
      { search: '?role=fast', initialLoad: true },
    ),
    { metric: 'pph', role: 'fast' },
  )
})

test('coverage keeps unpriced works available and never counts cross-client estimates as ranked plans', () => {
  const id = 'gpt-6.3-astra'
  const model = base.group[0]
  const works = [
    { model, sample: 'a' },
    { model: id, sample: 'b' },
    { model: 'x', sample: 'c' },
  ]
  const items = coverage({
    galleryWorks: works,
    ranked: [base, fast],
    projections: [{ group: ['x', 'other', 'high'], plan: 'new' }],
    skipped: [{ group: [id, 'codex-cli', 'high'], reason: 'no subscription' }],
  })
  assert.equal(items[0].model, model)
  assert.equal(items[0].plans, 1)
  assert.deepEqual(items[0].works, [works[0]])
  assert.equal(items.find((m) => m.model === id).reason, '暂无匹配的订阅额度')
  assert.equal(items.find((m) => m.model === 'x').plans, 0)
  assert.equal(items.find((m) => m.model === 'x').reason, '仅有跨客户端估算')
})

test('model coverage excludes placeholders and preserves distinct colon tags', () => {
  const galleryWorks = ['unknown', 'anonymous', 'local:7b', 'local:8b'].map(
    (model) => ({ model }),
  )
  const items = coverage({ galleryWorks, ranked: [] })
  assert.deepEqual(items.map((m) => m.model), ['local:7b', 'local:8b'])
})

test('invalid saved filters cannot supply metrics, scores, or unsupported choices', () => {
  const bad = {
    metric: 'speed_ratio',
    query: {},
    effort: 'missing',
    ceiling: -10,
    dedup: 'no',
    best: 'yes',
    ppm: 99999,
  }
  assert.deepEqual(rankingFilters(rows, bad), rankingFilters(rows))
  assert.equal(rank({ query: 'x'.repeat(120) }).length, 0)
  assert.equal(
    rankingFilters(rows, { query: 'x'.repeat(120) }).query.length,
    100,
  )
  assert.deepEqual(
    orderedEfforts([
      'xhigh',
      'low',
      'max',
      'none',
      'high',
      'high',
      'minimal',
      'special',
      'medium',
    ]),
    ['none', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max', 'special'],
  )
  assert.deepEqual(rankRows([], rankingFilters([], null)), [])
})

test('new model roles and missing client coverage stay separate from missing prices', () => {
  assert.equal(modelRole('grok-4.6'), 'flagship')
  assert.equal(modelRole('grok-4.7'), 'flagship')
  for (const id of ['hy4', 'glm-5.3']) {
    assert.equal(modelRole(id), 'flagship')
    assert.equal(modelRole(id + '-flash'), 'other')
  }
  const coverageRows = coverage({
    ranked: [],
    galleryWorks: [{ model: 'minimax-m4', sample: 'test' }],
    skipped: [
      {
        group: ['minimax-m4', 'mcode', 'high'],
        reason: 'missing or ambiguous weights',
        client_matched: false,
      },
    ],
  })
  assert.equal(coverageRows[0].reason, '暂无同客户端套餐')
})

test('ascending display preserves places, ties, bar scale and group winners', () => {
  assert.deepEqual(
    rank({ ascending: true }).map(({ row, place, share }) => [
      row,
      place,
      share,
    ]),
    [
      [mini, 2, 440 / 1200],
      [base, 1, 1],
    ],
  )
  assert.deepEqual(
    rank({ ascending: true, metric: 'pph', dedup: false }).map(
      ({ row, place }) => [row, place],
    ),
    [
      [mini, 2],
      [base, 2],
      [fast, 1],
    ],
  )
})

test('exact model, client, and dedup filters combine and survive sharing', () => {
  const data = [
    ...rows,
    { ...mini, group: ['gpt-5.6-luna', 'codex', 'high'] },
    { ...mini, group: ['gpt-5.6-luna-plus', 'codex-cli', 'high'] },
  ]
  const state = rankingFilters(data, {
    role: 'all',
    model: 'gpt-5.6-luna',
    client: 'codex-cli',
    effort: 'high',
    ascending: true,
    dedup: false,
  })
  const restored = rankingFilters(data, JSON.parse(JSON.stringify(state)))
  assert.equal(restored.dedup, false)
  assert.deepEqual(
    rankRows(data, restored).map((e) => e.row),
    [mini, base],
  )
  assert.deepEqual(
    rankingFilters(data, { model: 'missing', client: 'bad', ascending: 'true' }),
    rankingFilters(data),
  )
})
