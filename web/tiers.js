// Editorial grouping for the UI: flagship series per vendor (by series,
// not single generation; Google includes both Neon and Carbon), with
// everything else classified as 'other'.
// Never derive a role from price, effort, observed throughput or motion telemetry.
const roles = new Map([
  // Flagship series (primary lines per vendor; Google includes Neon and Carbon)
  ['claude-opus-5.6', 'flagship'],
  ['claude-opus-5.5', 'flagship'],
  ['claude-opus-5', 'flagship'],
  ['claude-opus-4.8', 'flagship'],
  ['gpt-6.3-astra', 'flagship'],
  ['gemini-4-neon', 'flagship'],
  ['gemini-4-carbon', 'flagship'],
  ['grok-4.7', 'flagship'],
  ['grok-4.6', 'flagship'],
  ['glm-5.3', 'flagship'],
  ['glm-5.4', 'flagship'],
  ['kimi-k3.1-pro', 'flagship'],
  ['minimax-m4', 'flagship'],
  ['hy4', 'flagship'],
  ['deepseek-v4-pro', 'flagship'],
  ['qwen4-max', 'flagship'],
  ['step-5', 'flagship'],
  ['mimo-v2.6-pro', 'flagship'],
  // Other models (sub-flagship, secondary series, lightweight/flash, niche)
  ['claude-sonnet-5.6', 'other'],
  ['claude-sonnet-5.5', 'other'],
  ['claude-sonnet-5', 'other'],
  ['claude-fable-5.2', 'other'],
  ['claude-fable-5.1', 'other'],
  ['claude-fable-5', 'other'],
  ['claude-haiku-5.5', 'other'],
  ['gpt-6.2-sol', 'other'],
  ['gpt-6-luna', 'other'],
  ['gpt-5.6-luna', 'other'],
  ['gemini-4-helium', 'other'],
  ['gemini-4-hydrogen', 'other'],
  ['deepseek-v4.1-flash', 'other'],
  ['glm-5.3-flash', 'other'],
  ['hy4-flash', 'other'],
  ['kimi-k3.2-flash', 'other'],
  ['minimax-m3.1-flash', 'other'],
  ['qwen3.8-flash', 'other'],
  ['mimo-v2.6-flash', 'other'],
  ['subq-savant-1.5', 'other'],
  ['muse-ember-1.1', 'other'],
])

// Other patterns are evaluated before flagship patterns so hybrids like
// "claude-opus-mini" or "glm-5.5-flash" stay in other rather than flagship.
const otherPatterns = [
  /(?:^|-)(?:flash|mini|lite|air|haiku|sonnet|fable|sol|luna|helium|hydrogen|nano|fast)(?:$|-)/,
]
const flagshipPatterns = [
  /^claude-opus(?:$|-)/,
  /^gpt-\d+(?:\.\d+)*-astra(?:$|-)/,
  /^gemini-\d+(?:\.\d+)*-(?:neon|carbon)(?:$|-)/,
  /^grok-\d+(?:\.\d+)*$/,
  /^glm-\d+(?:\.\d+)*$/,
  /^kimi-k\d+(?:\.\d+)*-pro(?:$|-)/,
  /^minimax-m\d+(?:\.\d+)*$/,
  /^hy\d+(?:\.\d+)*$/,
  /^deepseek-v\d+(?:\.\d+)*(?:-pro)?$/,
  /^qwen\d+(?:\.\d+)*-max(?:$|-)/,
  /^step-\d+(?:\.\d+)*$/,
  /^mimo-v\d+(?:\.\d+)*-pro(?:$|-)/,
]

export const roleNames = {
  all: '全部',
  flagship: '主力',
  other: '其他',
}

export const boardRoleNames = {
  flagship: '主力榜',
  all: '全榜',
}

export function normalizeRole(requested) {
  if (requested === 'main') return 'flagship'
  if (requested === 'fast' || requested === 'unknown') return 'other'
  if (requested === 'all' || requested === 'flagship' || requested === 'other')
    return requested
  return null
}

export const isPlaceholderModel = (id) => id === 'unknown' || id === 'anonymous'

export function modelRole(id) {
  const key = String(id ?? '')
    .trim()
    .toLowerCase()
  if (!key) return 'other'
  const explicit = roles.get(key)
  if (explicit) return explicit
  if (otherPatterns.some((re) => re.test(key))) return 'other'
  if (flagshipPatterns.some((re) => re.test(key))) return 'flagship'
  return 'other'
}

export const roleName = (id) => roleNames[modelRole(id)]
export const inRole = (model, role) => {
  const target = normalizeRole(role) ?? 'all'
  return target === 'all' || modelRole(model) === target
}
export const rowInRole = (row, role) => inRole(row.group[0], role)

export function roleOptions(ids, allLabel = roleNames.all) {
  const present = new Set(ids.map(modelRole))
  return [
    ['all', allLabel],
    ...['flagship', 'other']
      .filter((r) => present.has(r))
      .map((r) => [r, roleNames[r]]),
  ]
}

export function boardRoleOptions(ids) {
  const hasFlagship = ids.some((id) => modelRole(id) === 'flagship')
  return hasFlagship
    ? [
        ['flagship', boardRoleNames.flagship],
        ['all', boardRoleNames.all],
      ]
    : [['all', boardRoleNames.all]]
}

export function resolveRole(_ids, requested) {
  return normalizeRole(requested) ?? 'all'
}

export function resolveBoardRole(ids, requested) {
  const hasFlagship = ids.some((id) => modelRole(id) === 'flagship')
  if (requested == null || requested === '') {
    return hasFlagship ? 'flagship' : 'all'
  }
  if (normalizeRole(requested) === 'flagship') {
    return hasFlagship ? 'flagship' : 'all'
  }
  return 'all'
}

const missing = new Map([
  ['no subscription', '暂无匹配的订阅额度'],
  ['missing or ambiguous weights', '缺少明确的分项计费权重'],
  ['unverified plan weights', '套餐权重未通过校验'],
  ['unpriced cache writes', '缺少缓存写入费率'],
  ['no write rate', '缺少缓存写入费率'],
])

// Count distinct gallery works, never projections across plans. The report
// may contain works that passed all gates but lack usable price information.
export function coverage({
  galleryWorks,
  ranked,
  skipped = [],
  projections = [],
}) {
  const groups = new Map()
  for (const w of galleryWorks) {
    if (isPlaceholderModel(w.model)) continue
    if (!groups.has(w.model)) groups.set(w.model, [])
    groups.get(w.model).push(w)
  }
  return [...groups]
    .map(([model, works]) => {
      const rows = ranked.filter((r) => r.group[0] === model)
      const plans = new Set(rows.map((r) => r.plan)).size
      const gaps = skipped.filter((r) => r.group[0] === model)
      const reasons = new Set(
        gaps
          .filter((r) => r.client_matched !== false)
          .map((r) => missing.get(r.reason))
          .filter(Boolean),
      )
      let reason
      if (plans) reason = plans + ' 个套餐可换算'
      else if (projections.some((r) => r.group[0] === model))
        reason = '仅有跨客户端估算'
      else if (reasons.size) reason = [...reasons].join('、')
      else if (gaps.length && gaps.every((r) => r.client_matched === false))
        reason = '暂无同客户端套餐'
      else if (works.every((w) => w.qualified === false))
        reason = '暂缺符合上榜条件的样本'
      else reason = '暂无同客户端的换算依据'
      return { model, works, plans, reason }
    })
    .sort((a, b) => b.plans - a.plans || a.model.localeCompare(b.model))
}
