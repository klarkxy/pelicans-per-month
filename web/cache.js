import { esc, fmt } from './ui.js'
import { usageProfile, quotaProjection } from './model.js'

const percent = (n) => (n == null ? '计量不足' : (n * 100).toFixed(2) + '%')
const tokens = (n) =>
  n >= 1e8 ? (n / 1e8).toFixed(2) + ' 亿' : fmt(Math.round(n))
const types = ['普通输入', '缓存读', '缓存写', '输出']

function projection(row, mix) {
  const q = quotaProjection(row, mix)
  if (!q) return ''
  return `<div class="quota">
  <strong>${esc(row.plan_name)} · 单份</strong>
  <div>标准月额度 <b>${tokens(row.monthly_tokens)} Token</b></div>
  <div>等效月额度 <b>${tokens(q.tokens)} Token</b></div>
  <div>折算倍率 <b>${Number(q.factor.toPrecision(4))}×</b></div>
  <small>标准负载的缓存读占全部 Token 的 ${percent(row.standard_mix[1])}</small>
 </div>`
}

export function cacheInfo(samples, rows) {
  const { hit, mix } = usageProfile(samples)
  const quotas = rows.map((r) => projection(r, mix)).join('')
  const parts = mix
    ? types
        .map(
          (name, i) => `<div><dt>${name}</dt><dd>${percent(mix[i])}</dd></div>`,
        )
        .join('')
    : ''
  return `<section class="cache">
  <div class="line"><strong>实际缓存命中率</strong><b>${percent(hit)}</b></div>
  <small>缓存读 ÷ 全部输入（含缓存写）${samples.length > 1 ? ' · 汇总 ' + samples.length + ' 份入榜样本' : ''}</small>
  <p>画一只鹈鹕是个独立的短任务，复用上下文的机会少，缓存命中率可能偏低，不代表日常工作中的实际水平。</p>
  ${
    parts
      ? `<div class="mix-bar" aria-hidden="true">${mix.map((v) => '<i style="width:' + v * 100 + '%"></i>').join('')}</div>
    <dl aria-label="占全部 Token 的比例">${parts}</dl><small>以上占比以全部 Token 为分母，包含输出。</small>`
      : ''
  }
  ${quotas || '<p>暂无可换算的入榜套餐。</p>'}
  ${
    quotas
      ? `<details><summary>额度为什么会变？</summary>
    <p>总额度按标准负载换算成分值，再除以实际用量下每个 Token 的加权消耗。缓存读、普通输入、缓存写和输出都会影响结果。</p>
    <p>折算倍率 = 标准负载的单位消耗 ÷ 实际负载的单位消耗。分项权重取自 API 标价，实际扣费可能不同。</p>
    ${samples.length > 1 ? '<p>等效月额度按样本合计用量折算。月产量仍按单只加权消耗的中位数计算。</p>' : ''}
  </details>`
      : ''
  }
 </section>`
}
