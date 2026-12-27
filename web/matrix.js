import {
  $,
  esc,
  icons,
  icon,
  fmt,
  unique,
  opts,
  drawer,
  share,
  toast,
  usd,
  model,
} from './ui.js'
import {
  resolve,
  findRow,
  quota,
  equivalent,
  cents,
  budgetCount,
  visibleIndices,
  comparisonData,
} from './model.js'

const dimensions = ['model', 'client', 'effort']
const metrics = [
  ['ppm', '只 / 月'],
  ['per_usd', '只 / 美元'],
  ['pph', '只 / 小时'],
  ['relative', '相对首行'],
]
const clamp = (v, max = 100000) =>
  Math.max(0, Math.min(max, Math.trunc(Number(v) || 0)))
const storage = 'ppm.matrix.v1'
const action = (f, t, glyph, i = '', j = '') =>
  `<button data-f="${f}" data-i="${i}" data-j="${j}" aria-label="${esc(t)}" title="${esc(t)}">${glyph ? icon(glyph) : esc(t)}</button>`

export function matrix(
  ranked,
  { detail, thumbnail, openGallery },
  transfer,
  config,
  projections = [],
) {
  const root = $('compare')
  let enabled = false
  const all = comparisonData(ranked, projections, true)
  let data = ranked
  if (!all.length) {
    root.textContent = '等待首份可换算的投稿。'
    return
  }
  const plans = unique(all.map((r) => r.plan))
  const plan = (p) => all.find((r) => r.plan === p)
  const fields = (group) =>
    Object.fromEntries(dimensions.map((k, i) => [k, group[i]]))
  const choices = dimensions.map((_, i) => unique(all.map((r) => r.group[i])))
  const validFields = (v) =>
    Object.fromEntries(
      dimensions.map((k, i) => [k, choices[i].includes(v?.[k]) ? v[k] : '']),
    )
  function make(r, count = 1) {
    return {
      plan: r.plan,
      count,
      model: r.group[0],
      client: r.group[1],
      cells: [],
    }
  }
  function preset(source = data) {
    const rows = unique(
      source.map((r) => JSON.stringify([r.plan, ...r.group.slice(0, 2)])),
    )
      .slice(0, 40)
      .map((k) => {
        const [p, m, c] = JSON.parse(k)
        return make(
          source.find(
            (r) => r.plan === p && r.group[0] === m && r.group[1] === c,
          ),
        )
      })
    const efforts = unique([
      'low',
      'medium',
      'high',
      'xhigh',
      ...source.map((r) => r.group[2]),
    ]).filter((e) => choices[2].includes(e))
    return {
      rows,
      cols: efforts.slice(0, 20).map((e) => ({ name: e, effort: e })),
      metric: 'ppm',
      global: {},
      budget: 20000,
      mode: 'manual',
    }
  }
  // Shared URLs describe selections only. Never accept prices or computed results.
  function parse(v) {
    if (
      !Array.isArray(v?.cols) ||
      !Array.isArray(v.rows) ||
      !v.cols.length ||
      !v.rows.length
    )
      return
    const cols = v.cols.slice(0, 20).map((c, i) => ({
      ...validFields(c),
      name: String(c?.name || i + 1).slice(0, 40),
    }))
    const rows = v.rows
      .slice(0, 40)
      .filter((r) => plans.includes(r?.plan))
      .map((r) => ({
        ...validFields(r),
        plan: r.plan,
        count: Math.min(10000000, Math.max(0, Number(r.count) || 0)),
        cells: cols.map((_, j) => validFields(r.cells?.[j])),
      }))
    if (!rows.length) return
    return {
      rows,
      cols,
      global: validFields(v.global),
      budget: clamp(v.budget, 10000000),
      mode: ['whole', 'equal'].includes(v.mode) ? v.mode : 'manual',
      metric: metrics.some(([m]) => m === v.metric) ? v.metric : 'ppm',
    }
  }
  let s = parse(config) || preset()
  // Retain row identities, budgets and cell overrides when switching back.
  const hasNative = (row) =>
    ranked.some(
      (r) =>
        r.plan === row.plan &&
        (!row.model || row.model === r.group[0]) &&
        (!row.client || row.client === r.group[1]),
    )
  const isProjectionRow = (row) =>
    !hasNative(row) &&
    projections.some(
      (r) =>
        r.plan === row.plan &&
        (!row.model || row.model === r.group[0]) &&
        (!row.client || row.client === r.group[1]),
    )
  const available = () =>
    visibleIndices(s.rows).filter((i) => {
      const row = s.rows[i]
      return (
        enabled ||
        (ranked.some((r) => r.plan === row.plan) && !isProjectionRow(row))
      )
    })
  function setScope(on) {
    enabled = on
    data = comparisonData(ranked, projections, on)
    if (on && !s.rows.some(isProjectionRow)) {
      const extra = preset(projections)
      for (const row of extra.rows) {
        if (s.rows.length >= 40) break
        if (
          !s.rows.some(
            (r) =>
              r.plan === row.plan &&
              r.model === row.model &&
              r.client === row.client,
          )
        )
          s.rows.push(row)
      }
      if (!s.cols.length) s.cols = extra.cols
      if (s.mode !== 'manual') applyBudget(s.mode)
    }
  }
  if (s.mode !== 'manual') applyBudget(s.mode)
  if (transfer) {
    s.rows = transfer.map(({ r, count }) => make(r, count))
    s.cols = [{ name: transfer[0].r.group[2], effort: transfer[0].r.group[2] }]
  }
  const group = (r, j) => resolve(s.global, r, s.cols[j], j)
  const record = (r, j) => findRow(data, r.plan, group(r, j))
  const money = (r) =>
    s.mode === 'equal' ? s.budget : Math.round(r.count * cents(plan(r.plan)))
  function applyBudget(mode) {
    s.mode = mode
    for (const r of s.rows) r.count = budgetCount(plan(r.plan), s.budget, mode)
  }
  function number(row, j) {
    const item = record(row, j)
    if (!item || !money(row)) return null
    if (['per_usd', 'pph'].includes(s.metric)) return item[s.metric]
    return s.mode === 'equal'
      ? equivalent(item, s.budget)
      : quota(item, row.count)
  }
  function cell(r, i, j, first) {
    const val = number(r, j),
      base = number(first, j)
    const t =
      val == null
        ? money(r)
          ? '暂无换算'
          : '预算不足'
        : s.metric === 'relative'
          ? base
            ? (val / base).toFixed(2) + '×'
            : '—'
          : fmt(val)
    const text = group(r, j)
      .map((v) => v || '未指定')
      .join(' · ')
    const item = record(r, j)
    const badge = item?.cross_client
      ? '<small class="projection">跨客户端估算 · ' +
        esc(item.group[1]) +
        '</small>'
      : ''
    return `<td><button class="value" data-f="detail" data-i="${i}" data-j="${j}">${thumbnail(item)}<b>${t}</b>${badge}<small>${esc(text)}</small></button>${action('cell', '配置单元格', 'settings-2', i, j)}</td>`
  }
  function tools(axis, i) {
    return [
      ['edit', '设置', 'settings-2'],
      ['copy', '复制', 'copy'],
      ['prev', '前移', axis === 'row' ? 'arrow-up' : 'arrow-left'],
      ['next', '后移', axis === 'row' ? 'arrow-down' : 'arrow-right'],
      ['del', '删除', 'trash-2'],
    ]
      .map(([k, t, g]) => action(axis + k, t, g, i))
      .join('')
  }
  function render(keepControls = false) {
    const visible = available()
    const first = s.rows[visible[0]]
    if (!keepControls)
      root.innerHTML = `<div class="line"><h1>自由比较</h1><div class="row">
  ${action('reset', '恢复默认', 'rotate-ccw')}${action('save', '保存到本地', 'save')}${action('load', '读取本地')}${action('share', '分享', 'share-2')}</div></div>
  <label class="cross-option"><input type="checkbox" id="crossClient" ${enabled ? 'checked' : ''}> 跨客户端估算</label>
  <small>开启后，使用其他客户端的同模型样本估算套餐产量。仅影响自由比较。</small>
  <div class="panel"><div class="row controls"><label>统一预算 $ <input id="budget" type="number" required min="0.01" max="100000" step="0.01" value="${s.budget / 100}"></label>
  ${[20, 50, 100, 200, 500].map((v) => action('preset', '$' + v, null, v)).join('')}
  <button data-f="whole" class="btn">整份统一</button>
  <button data-f="equal" class="btn">等价折算</button>${action('single', '全部 ×1')}</div>
  <div id="matrixBody"></div></div>`
    if (!data.length) {
      root.querySelector('.panel').innerHTML =
        '<p>暂无同客户端的可换算样本。</p>'
      icons()
      return
    }
    for (const mode of ['whole', 'equal'])
      root
        .querySelector('[data-f="' + mode + '"]')
        .classList.toggle('primary', s.mode === mode)
    $('matrixBody').innerHTML =
      `<div class="line controls"><select aria-label="指标" id="metric">${opts(metrics, s.metric)}</select>
  <div class="row"><button data-f="gallery">${icon('images')} 本表图鉴</button>${action('global', '全局默认')}${action('addrow', '＋ 套餐')}${action('addcol', '＋ 比较列')}</div></div>
  <div class="scroll" tabindex="0" aria-label="套餐比较矩阵"><table><thead><tr><th>订阅套餐 / 总价</th>${s.cols.map((c, j) => '<th>' + action('sort', c.name + ' ↓', null, j) + '<div>' + tools('col', j) + '</div></th>').join('')}</tr></thead>
  <tbody>${visible
    .map((i) => {
      const r = s.rows[i]
      const p = plan(r.plan)
      return `<tr><th><strong>${esc(p.plan_name)}</strong><div>${usd(cents(p))} × ${s.mode === 'equal' ? fmt(s.budget / cents(p)) : '<input aria-label="数量" data-count="' + i + '" type="number" required min="1" step="any" max="10000000" value="' + r.count + '">'}</div>
   ${action('match', usd(money(r)), null, i)}<div>${tools('row', i)}</div></th>${s.cols.map((_, j) => cell(r, i, j, first)).join('')}</tr>`
    })
    .join('')}</tbody></table></div>
  ${!enabled && s.rows.some(isProjectionRow) ? '<p>已隐藏跨客户端估算行，开启上方开关即可查看。</p>' : ''}
  ${visible.length || (!enabled && s.rows.every(isProjectionRow)) ? '' : '<p role="status">当前没有满 1 份的套餐。请提高预算或选择「全部 ×1」。</p>'}
  <p>点总价统一预算，点列名排序，点数字查看作品。设置优先级为单元格 › 列 › 行 › 全局。暂无换算表示没有匹配的上榜数据。</p>
  <p>只显示至少 1 份的套餐。等价折算保留小数份，整份统一向下取整。每小时按单实例计算，同一套餐的不同用法不能相加。</p>`
    icons()
  }
  function edit(type, i, j) {
    const row = s.rows[i],
      col = s.cols[type === 'col' ? i : j]
    const v =
      type === 'cell'
        ? row.cells[j]
        : type === 'row'
          ? row
          : type === 'col'
            ? col
            : s.global
    const names = ['模型', '客户端', '思考档']
    const pool =
      type === 'cell' ? data.filter((r) => r.plan === row.plan) : data
    drawer(
      '配置' +
        { cell: '单元格', row: '套餐', col: '比较列', global: '全局默认' }[
          type
        ],
      (type === 'row'
        ? '<label>套餐<select id="plan">' +
          opts(
            unique(data.map((r) => r.plan)).map((k) => [k, plan(k).plan_name]),
            row.plan,
          ) +
          '</select></label>'
        : '') +
        (type === 'col'
          ? '<label>列名<input maxlength="40" id="name" value="' +
            esc(col.name) +
            '"></label>'
          : '') +
        dimensions
          .map(
            (k, n) =>
              '<label>' +
              names[n] +
              '<select id="dim' +
              n +
              '">' +
              opts(
                [
                  ['', '继承'],
                  ...unique(pool.map((r) => r.group[n])).map((x) => [
                    x,
                    n ? x : model(x),
                  ]),
                ],
                v?.[k],
              ) +
              '</select></label>',
          )
          .join('') +
        '<p>逐项继承。没有匹配数据时保留空位。</p><button id="apply" class="btn primary">应用</button>',
    )
    $('apply').onclick = () => {
      const f = fields(dimensions.map((_, n) => $('dim' + n).value))
      if (type === 'cell') row.cells[j] = f
      else Object.assign(v, f)
      if (type === 'row') {
        row.plan = $('plan').value
        if (s.mode !== 'manual') applyBudget(s.mode)
      }
      if (type === 'col') col.name = $('name').value.trim() || '自定义'
      $('drawer').close()
      refresh()
    }
  }
  function refresh(keepBudgetControls = false) {
    // A blur can precede a click on a budget preset. Keep that click target
    // attached while the matrix updates.
    const { scrollLeft = 0, scrollTop = 0 } =
      root.querySelector('.scroll') || {}
    render(keepBudgetControls)
    root.querySelector('.scroll')?.scrollTo(scrollLeft, scrollTop)
  }
  root.onchange = (e) => {
    if (e.target.id === 'crossClient') {
      setScope(e.target.checked)
      refresh()
      return
    }
    if (e.target.id === 'metric') s.metric = e.target.value
    else if (e.target.id === 'budget') {
      if (!e.target.reportValidity()) return
      s.budget = clamp(Math.round(+e.target.value * 100), 10000000)
      applyBudget(s.mode === 'whole' ? 'whole' : 'equal')
    } else if (e.target.hasAttribute('data-count')) {
      if (!e.target.reportValidity()) return
      s.rows[e.target.dataset.count].count = e.target.valueAsNumber
      s.mode = 'manual'
    } else return
    refresh(e.target.id === 'budget')
  }
  root.onclick = (e) => {
    const button = e.target.closest('[data-f]')
    if (!button) return
    const { f, i: a, j: b } = button.dataset,
      i = Number(a),
      j = Number(b),
      r = s.rows[i]
    if (f === 'gallery') {
      const items = available()
        .flatMap((index) => s.cols.map((_, j) => record(s.rows[index], j)))
        .filter(Boolean)
      return items.length ? openGallery(items) : toast('当前没有匹配的上榜作品')
    }
    if (f === 'share') return share('compare', s)
    if (f === 'save' || f === 'load') {
      try {
        if (f === 'save') {
          localStorage.setItem(storage, JSON.stringify(s))
          return toast('已保存在本机')
        }
        const saved = parse(JSON.parse(localStorage.getItem(storage)))
        if (!saved) return toast('没有可用的保存记录')
        s = saved
        if (s.mode !== 'manual') applyBudget(s.mode)
      } catch {
        return toast('本地存储不可用')
      }
    }
    if (f === 'detail') {
      const entry = record(r, j)
      return entry ? detail(entry) : edit('cell', i, j)
    }
    if (f === 'global' || f === 'cell') return edit(f, i, j)
    if (f === 'reset') {
      setScope(false)
      s = preset()
    }
    if (f === 'single') {
      s.mode = 'manual'
      s.rows.forEach((r) => (r.count = 1))
    }
    if (f === 'match' || f === 'preset') {
      s.budget = f === 'match' ? money(r) : i * 100
      applyBudget(s.mode === 'whole' ? 'whole' : 'equal')
    }
    if (f === 'whole' || f === 'equal') applyBudget(f)
    if (f === 'sort')
      s.rows.sort((a, b) => (number(b, i) ?? -1) - (number(a, i) ?? -1))
    if (f === 'addrow' || f === 'addcol') {
      const row = f === 'addrow'
      if (row ? s.rows.length >= 40 : s.cols.length >= 20)
        return toast('已达矩阵上限')
      if (row) s.rows.push(make(data[0]))
      else s.cols.push({ name: '自定义' })
      if (s.mode !== 'manual') applyBudget(s.mode)
      refresh()
      return edit(row ? 'row' : 'col', (row ? s.rows : s.cols).length - 1)
    }
    if (f.startsWith('row') || f.startsWith('col')) {
      const row = f.startsWith('row'),
        op = f.slice(3),
        list = row ? s.rows : s.cols
      if (op === 'edit') return edit(row ? 'row' : 'col', i)
      if (op === 'copy' && list.length >= (row ? 40 : 20))
        return toast('已达矩阵上限')
      if (row && (op === 'prev' || op === 'next')) {
        const visible = available()
        const to = visible[visible.indexOf(i) + (op === 'prev' ? -1 : 1)]
        if (to !== undefined) [list[i], list[to]] = [list[to], list[i]]
        return refresh()
      }
      const n = list.length
      function change(arr) {
        arr.length = n
        if (op === 'del' && n > 1) arr.splice(i, 1)
        if (op === 'copy') arr.splice(i + 1, 0, structuredClone(arr[i]))
        const to = i + (op === 'prev' ? -1 : 1)
        if (['prev', 'next'].includes(op) && to >= 0 && to < n)
          [arr[i], arr[to]] = [arr[to], arr[i]]
      }
      change(list)
      if (!row) s.rows.forEach((r) => change(r.cells))
    }
    refresh()
  }
  render()
}
