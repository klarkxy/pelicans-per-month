export const key = (r) => JSON.stringify([r.plan, ...r.group.slice(0, 2)])
export const cents = (r) => Math.round(r.usd * 100)
export const shares = (r, budget) => Math.floor(budget / cents(r))

// Ratios are decimal integer strings. Round once after scaling, including at
// quota boundaries where multiplying a rounded PPM gives a different answer.
function floorRatio([n, d], amount, unit) {
  return Number((BigInt(n) * BigInt(amount)) / (BigInt(d) * BigInt(unit)))
}
export const quota = (r, count = 1) => floorRatio(r.ppm_ratio, count, 1)
export const equivalent = (r, budget) =>
  floorRatio(r.ppm_ratio, budget, cents(r))
export const production = (r, minutes) => floorRatio(r.speed_ratio, minutes, 60)
export function value(r, x, options) {
  const { axis, multi, budget, minutes } = options
  const money = axis === 'price' ? x : budget
  const time = axis === 'time' ? x : minutes
  const count =
    money == null ? 1 : multi ? shares(r, money) : Number(money >= cents(r))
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
  const cap = value(r, max, options)
  const [n, d] = r.speed_ratio.map(Number)
  const end = Math.min(max, (cap * 60 * d) / n)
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
      index.get(id).add(row.plan_name)
    }
  }
  return index
}
