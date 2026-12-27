export const key = (r) => JSON.stringify([r.plan, ...r.group.slice(0, 2)])
export const cents = (r) => Math.round(r.usd * 100)
export const shares = (r, budget) => Math.floor(budget / cents(r))

// Ratios are decimal integer strings. Round once after scaling, including at
// quota boundaries where multiplying a rounded PPM gives a different answer.
function floorRatio([n, d], amount, unit) {
  return Number((BigInt(n) * BigInt(amount)) / (BigInt(d) * BigInt(unit)))
}
export function quota(r, count = 1) {
  if (Number.isInteger(count)) return floorRatio(r.ppm_ratio, count, 1)
  // Manual quantities >= 1 are decimal; never round projected output per copy.
  const [whole, fraction] = String(count).split('.')
  return floorRatio(
    r.ppm_ratio,
    whole + fraction,
    10n ** BigInt(fraction.length),
  )
}

export function budgetCount(r, budget, mode) {
  return mode === 'equal' ? budget / cents(r) : shares(r, budget)
}

// Keep original indices so controls edit the right configuration even when
// unaffordable rows are temporarily omitted.
export function visibleIndices(rows) {
  return rows.flatMap((r, i) => (r.count >= 1 ? [i] : []))
}
export const equivalent = (r, budget) =>
  floorRatio(r.ppm_ratio, budget, cents(r))
export const production = (r, minutes) => floorRatio(r.speed_ratio, minutes, 60)
export function value(r, x, options) {
  const { axis, minutes } = options
  const time = axis === 'time' ? x : minutes
  const count = copiesAt(r, x, options)
  const limit = quota(r, count)
  return time == null ? limit : Math.min(limit, production(r, time))
}
export function points(r, max, options) {
  if (options.axis === 'price') {
    if (!options.multi) return [[cents(r), value(r, cents(r), options)]]
    const n = shares(r, max),
      points = []
    // Keep the path bounded even with fractional-dollar plans.
    for (let i = 0; i <= n; i += Math.max(1, Math.ceil(n / 1500))) {
      const x = i * cents(r)
      points.push([x, value(r, x, options)])
    }
    if (points.at(-1)[0] !== max) points.push([max, value(r, max, options)])
    return points
  }
  const cap = quota(r, copiesAt(r, max, options))
  const [n, d] = r.speed_ratio.map(Number)
  const end = (cap * 60 * d) / n
  if (end >= max)
    return [
      [0, 0],
      [max, (max * n) / (60 * d)],
    ]
  if (!cap)
    return [
      [0, 0],
      [max, 0],
    ]
  return [
    [0, 0],
    [end, cap],
    [max, cap],
  ]
}

export function resolve(global, row, col, i) {
  const fields = ['model', 'client', 'effort']
  return fields.map(
    (f) => [row.cells[i], col, row, global].find((v) => v?.[f])?.[f] || '',
  )
}
export function findRow(data, plan, group) {
  return data.find(
    (r) => r.plan === plan && r.group.every((v, i) => v === group[i]),
  )
}

// A work can fund several plan projections. Match only the report's actual
// samples, never every submission with a similar model name.
export function sampleIndex(rows) {
  const index = new Map()
  for (const row of new Set(rows)) {
    if (!row) continue
    for (const id of row.samples) {
      if (!index.has(id)) index.set(id, new Set())
      index
        .get(id)
        .add(row.cross_client ? '来源客户端 · ' + row.group[1] : row.plan_name)
    }
  }
  return index
}

// Disjoint input categories. Pool token counts before computing shares.
export function usageProfile(samples) {
  const fields = ['input', 'cache_read', 'cache_write', 'output']
  const counts = fields.map((k) => {
    if (!samples.length || samples.some((s) => !Number.isFinite(s.usage[k])))
      return null
    return samples.reduce((sum, s) => sum + s.usage[k], 0)
  })
  const inputs = counts.slice(0, 3)
  const totalInput = inputs.includes(null)
    ? 0
    : inputs.reduce((a, b) => a + b, 0)
  const total = counts.includes(null) ? 0 : totalInput + counts[3]
  return {
    hit: totalInput ? counts[1] / totalInput : null,
    mix: total ? counts.map((n) => n / total) : null,
  }
}

// Explanatory scenario only. The published PPM still uses median cost per work.
export function quotaProjection(row, mix) {
  if (!mix || !row.standard_mix) return null
  const cost = (shares) =>
    shares.reduce((sum, v, i) => sum + v * row.weights[i], 0)
  const factor = cost(row.standard_mix) / cost(mix)
  if (!Number.isFinite(factor) || factor <= 0) return null
  return { factor, tokens: row.monthly_tokens * factor }
}

// Only a live user action in the matrix may enable projections. Configs and
// saved links are inputs for row selection, never for this permission.
export function comparisonData(ranked, projections, enabled = false) {
  return enabled === true ? [...ranked, ...projections] : ranked
}

export const DAY_MINUTES = 24 * 60
export function copiesAt(row, x, { axis, multi, budget }) {
  const money = axis === 'price' ? x : budget
  if (money == null) return 1
  return multi ? shares(row, money) : Number(money >= cents(row))
}

// Group identical trajectories, not just equal totals at the current cursor.
// The member rows remain independent for quota details and the matrix.
export function trajectories(rows, max, state) {
  const lines = new Map()
  for (const r of rows) {
    const path = points(r, max, state)
    const id = state.axis === 'time' ? JSON.stringify(path) : key(r)
    if (!lines.has(id)) lines.set(id, { path, members: [] })
    lines.get(id).members.push(r)
  }
  return [...lines.values()]
}
