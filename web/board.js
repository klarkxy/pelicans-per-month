import { init, use } from 'echarts/core'
import { GridComponent } from 'echarts/components'
import { LineChart, ScatterChart } from 'echarts/charts'
import { CanvasRenderer } from 'echarts/renderers'
import {
  $,
  esc,
  icons,
  icon,
  fmt,
  model,
  unique,
  opts,
  drawer,
  reduce,
  share,
  usd,
  label,
} from './ui.js'
import {
  key,
  cents,
  value,
  copiesAt,
  trajectories,
  DAY_MINUTES,
  quota,
} from './model.js'
use([GridComponent, LineChart, ScatterChart, CanvasRenderer])
const colors = [
  '#d7501f',
  '#137867',
  '#365ec1',
  '#a44883',
  '#a06c09',
  '#4e879c',
  '#6136ad',
  '#557229',
]
const positive = (v, max) =>
  Number.isFinite(v) && v > 0 && v <= max ? v : null
export function board(
  data,
  { detail, thumbnail, openGallery },
  compare,
  config,
) {
  const root = $('board')
  if (!data.length) {
    root.textContent = '还没有可换算的组合，先去展览馆看看吧。'
    return
  }
  const efforts = unique(['high', ...data.map((r) => r.group[2])])
  const ids = unique(data.map(key))
  const defaults = {
    axis: 'price',
    effort: 'high',
    multi: true,
    budget: null,
    minutes: null,
    selection: null,
  }
  let state = { ...defaults }
  if (config) {
    if (config.axis === 'time') state.axis = 'time'
    if (efforts.includes(config.effort)) state.effort = config.effort
    state.multi = config.multi !== false
    state.budget = positive(Math.round(config.budget), 10000000)
    state.minutes = positive(Math.round(config.minutes), 44640)
    if (Array.isArray(config.selection))
      state.selection = ids.filter((k) => config.selection.includes(k))
  }
  root.innerHTML = `<div class="line"><h2>生产力排行榜</h2>
 <div class="row"><button id="reset" title="恢复默认" aria-label="恢复默认">${icon('rotate-ccw')}</button><button id="share" aria-label="分享排行榜">${icon('share-2')}</button>
 <button class="btn" id="edit">${icon('plus')} 比较对象</button></div></div>
 <div class="panel"><div class="line controls"><div class="row"><label>思考档 <select id="effort">${opts(
   efforts.map((v) => [v, v[0].toUpperCase() + v.slice(1)]),
   state.effort,
 )}</select></label>
 <button class="btn" id="limits">${icon('sliders-horizontal')} 条件</button></div>
 <div class="switch"><button id="price">价格 $</button><button id="time">时间 h</button></div></div>
 <p id="conditions"></p>
 <div class="line focusRow"><strong id="summary" aria-live="off"></strong><div id="steps"></div></div>
 <div class="plot"><div><div id="chart" role="img" aria-label="鹈鹕产量曲线"></div>
 <input id="scrub" type="range" aria-label="移动排名游标" min="0" step="1"></div>
 <aside><div class="line"><b id="cursor"></b><small id="measure"></small></div><div id="legend"></div></aside></div>
 <div class="line below"><small id="hint"></small><button id="rankGallery">${icon('images')} 本榜图鉴</button><button id="toTable">在自由比较中打开 ${icon('arrow-up-right')}</button></div></div>
 <details><summary>这些数字怎么算？</summary><p>价格曲线从首份套餐的价格起步，每多买一整份，额度增加一次。按独占额度理论换算，含调试返工，不计限速。多份订阅仅叠加额度，按整数份购买，速度始终按单实例计算。时间轴最多 24 小时，从可用额度完整时开始计算，不模拟刷新。完全重合的曲线合并显示。图例下方的色条在价格榜表示相对最高产量，在时间榜表示已完成只数占可生产总只数的比例。思考档按原名匹配，不代表模型能力相同。不同组合共享的额度不能相加。</p></details>`
  const chart = init($('chart'), null, {
    renderer: 'canvas',
    devicePixelRatio: Math.min(devicePixelRatio, 2),
  })
  let rows = [],
    max,
    x,
    frame,
    stale = false,
    roll,
    lines = [],
    expanded = false
  const displayed = new Map()
  const isPrice = () => state.axis === 'price'
  const unit = (n) =>
    isPrice()
      ? usd(n)
      : n % 60
        ? Math.floor(n / 60) + 'h ' + (n % 60) + 'm'
        : n / 60 + ' h'
  const available = () => data.filter((r) => r.group[2] === state.effort)
  const leader = (r) =>
    lines.find((line) => line.members.includes(r))?.members[0] ?? r
  const color = (r) => colors[ids.indexOf(key(leader(r))) % colors.length]
  const slider = $('scrub')
  const labelAt = (r, n, amount) => (copiesAt(r, n, state) ? fmt(amount) : '—')
  function move(n, tween = false) {
    cancelAnimationFrame(roll)
    x = Math.min(max, Math.max(0, Math.round(n)))
    slider.value = x
    $('cursor').textContent = unit(x)
    slider.setAttribute('aria-valuetext', unit(x))
    $('chart').style.visibility = rows.length ? 'visible' : 'hidden'
    slider.disabled = !rows.length
    if (!rows.length) {
      $('summary').textContent = '暂无匹配的组合'
      return
    }
    for (const button of $('steps').children)
      button.setAttribute('aria-pressed', Number(button.dataset.x) === x)
    // Compute each projection once per frame. Most cursor moves stay
    // on the same price step, so skip unchanged text and layout writes.
    const to = rows.map((r) => value(r, x, state))
    const sorted = to.map((v, i) => ({ i, v })).sort((a, b) => b.v - a.v)
    const best = sorted[0].v
    const tied = to.filter(
      (v, i) => v === best && copiesAt(rows[i], x, state),
    ).length
    const prefix = isPrice() ? '月预算 ' + unit(x) : '连续工作 ' + unit(x)
    $('summary').textContent =
      prefix +
      ' · ' +
      (!tied
        ? '预算不足一份'
        : (tied > 1 ? tied + ' 项并列' : '最高') + ' ' + fmt(best) + ' 只')
    let place = 1
    sorted.forEach(({ i, v }, index) => {
      if (index && v !== sorted[index - 1].v) place = index + 1
      const item = $('legend').children[i]
      const transform = 'translateY(' + index * 100 + '%)'
      if (item.style.transform !== transform) item.style.transform = transform
      const rank = item.querySelector('small')
      const r = rows[i],
        count = copiesAt(r, x, state)
      const position = count ? String(place) : '–'
      if (rank.textContent !== position) rank.textContent = position
      const cap = quota(r, count)
      const scale = isPrice() ? best : cap
      const percent = scale ? (v / scale) * 100 : 0
      const note = !count
        ? '需 ' + usd(cents(r)) + ' 起'
        : isPrice()
          ? usd(cents(r)) + ' × ' + count + ' = ' + usd(cents(r) * count)
          : fmt(r.pph) +
            ' 只/h · ' +
            (v >= cap ? '额度已用完' : '已用 ' + percent.toFixed(1) + '%')
      const extra = item.querySelector('.rowNote')
      if (extra.textContent !== note) extra.textContent = note
      item.style.setProperty('--fill', percent + '%')
      if (!tween || reduce.matches) {
        const amount = item.querySelector('b')
        const next = labelAt(rows[i], x, v)
        if (amount.textContent !== next) amount.textContent = next
      }
    })
    const from = tween ? rows.map((r) => displayed.get(key(r)) ?? 0) : null
    rows.forEach((r, i) => displayed.set(key(r), to[i]))
    if (tween && !reduce.matches) {
      const start = performance.now()
      const tick = (now) => {
        const t = Math.min(1, Math.max(0, (now - start) / 300))
        rows.forEach((r, i) => {
          const target = labelAt(r, x, to[i])
          $('legend').children[i].querySelector('b').textContent =
            t === 1 || target === '—'
              ? target
              : fmt(Math.round(to[i] + (from[i] - to[i]) * (1 - t) ** 3))
        })
        if (t < 1) roll = requestAnimationFrame(tick)
      }
      tick(start)
    }
    const left = chart.convertToPixel({ xAxisIndex: 0 }, x)
    for (const dot of $('markers').children) {
      const i = Number(dot.dataset.index),
        r = rows[i]
      dot.hidden = !copiesAt(r, x, state) || (isPrice() && !state.multi)
      if (!dot.hidden) {
        const y = chart.convertToPixel({ yAxisIndex: 0 }, to[i])
        dot.style.transform = 'translate(' + left + 'px,' + y + 'px)'
      }
    }
    $('chart').style.setProperty('--cursor', left + 'px')
  }
  const markers = document.createElement('div')
  markers.id = 'markers'
  $('chart').append(markers)
  $('steps').onclick = (e) => {
    const btn = e.target.closest('button')
    if (!btn) return
    const target = Number(btn.dataset.x)
    const wider = target > 25000
    cancelAnimationFrame(frame)
    if (isPrice() && expanded !== wider) {
      expanded = wider
      x = target
      draw()
    } else move(target, true)
  }
  function draw(reset = false) {
    cancelAnimationFrame(frame)
    rows = available().filter(
      (r) => !state.selection || state.selection.includes(key(r)),
    )
    const price = isPrice(),
      dots = price && !state.multi
    const largest = Math.max(0, ...rows.map(cents))
    max = price
      ? Math.max(
          expanded ? 50000 : 25000,
          Math.ceil((largest * 1.1) / 5000) * 5000,
        )
      : DAY_MINUTES
    lines = trajectories(rows, max, state)
    const presets = price
      ? [2000, 5000, 10000, 20000, 50000]
      : [60, 240, 480, 720, 1440]
    $('steps').innerHTML = presets
      .map((v) => '<button data-x="' + v + '">' + unit(v) + '</button>')
      .join('')
    $('measure').textContent = price
      ? '相对最高产量 · 只/月'
      : '月额度用量 · 累计只数'
    markers.innerHTML = lines
      .map(
        ({ members: [r] }) =>
          '<i data-index="' +
          rows.indexOf(r) +
          '" style="background:' +
          color(r) +
          '"></i>',
      )
      .join('')
    slider.max = max
    $('price').setAttribute('aria-pressed', price)
    $('time').setAttribute('aria-pressed', !price)
    $('effort').value = state.effort
    $('rankGallery').disabled = !rows.length
    $('toTable').disabled = !rows.length
    const conditions = price
      ? [
          dots ? '单份价格' : '按整份购买',
          state.minutes
            ? fmt(state.minutes / 60) + ' 小时上限'
            : '不限工作时间',
        ]
      : [
          state.budget
            ? usd(state.budget) +
              ' 预算' +
              (state.multi ? ' · 整份叠加' : ' · 单份')
            : '每种套餐各一份',
          '单实例 · 最长 24 小时',
        ]
    if (!price && rows.length > lines.length) {
      conditions.push(
        lines.length === 1 && rows.every((r) => copiesAt(r, 0, state))
          ? '所选套餐的速度相同，24 小时内曲线重合'
          : rows.length + ' 个组合，重合后显示 ' + lines.length + ' 条线',
      )
    }
    $('conditions').textContent = conditions.join(' · ')
    $('hint').textContent =
      '拖动游标看排名，点击图例看作品 · ' +
      (rows.every((r) => r.confidence === 'low')
        ? '当前均为低置信度'
        : '置信度见详情')
    $('legend').innerHTML =
      rows
        .map(
          (r, i) =>
            `<button data-i="${i}" style="--ink:${color(r)}" title="${esc(label(r))}"><small></small>${thumbnail(r)}<span>${esc(r.plan_name)}<em>${esc(model(r.group[0]) + ' · ' + r.group[1])}</em><em class="rowNote"></em></span><b></b></button>`,
        )
        .join('') || '<p>没有匹配组合，请更换思考档或添加比较对象。</p>'
    $('legend').style.height = Math.max(2, rows.length) * 80 + 'px'
    chart.setOption(
      {
        animation: !reduce.matches,
        animationDuration: 650,
        animationDurationUpdate: 360,
        animationEasingUpdate: 'cubicOut',
        grid: { left: 49, right: 20, top: 34, bottom: 32 },
        xAxis: {
          type: 'value',
          min: 0,
          max,
          interval: price ? max / 5 : 360,
          axisLabel: {
            formatter: unit,
            hideOverlap: true,
            showMaxLabel: true,
            color: '#55606b',
          },
          splitLine: { show: false },
          axisLine: { lineStyle: { color: '#696e73' } },
        },
        yAxis: {
          type: 'value',
          min: 0,
          name: price ? '只/月' : '只',
          minInterval: 1,
          nameTextStyle: { align: 'right' },
          axisLabel: { formatter: (n) => (n >= 1000 ? n / 1000 + 'k' : n) },
          splitLine: { lineStyle: { color: '#e6e3d9', type: 'dashed' } },
        },
        series: lines.map(({ path, members: [r] }) => ({
          id: key(r),
          name: label(r),
          type: dots ? 'scatter' : 'line',
          step: price ? 'end' : false,
          data:
            price && !dots
              ? path.slice(1).map((point, i) =>
                  i
                    ? point
                    : {
                        value: point,
                        label: {
                          show: rows.length <= 4,
                          position: 'top',
                          formatter: usd(cents(r)),
                          color: color(r),
                          fontWeight: 700,
                          backgroundColor: '#fffdf8',
                          padding: [2, 3],
                        },
                      },
                )
              : path,
          labelLayout: { hideOverlap: true },
          areaStyle:
            !price && lines.length === 1 ? { opacity: 0.08 } : undefined,
          showSymbol: price && !dots,
          symbol: 'circle',
          symbolSize: dots
            ? 14
            : (_, p) => (p.dataIndex === 0 ? 9 : path.length < 18 ? 5 : 0),
          itemStyle: { color: color(r) },
          lineStyle: { width: 3 },
          emphasis: { focus: 'series' },
          endLabel: { show: false },
        })),
      },
      { replaceMerge: ['series'] },
    )
    move(reset || x == null ? (price ? 20000 : 480) : x, true)
  }
  function schedule(n) {
    cancelAnimationFrame(frame)
    frame = requestAnimationFrame(() => move(n))
  }
  slider.oninput = () => schedule(+slider.value)
  $('chart').onpointermove = (e) => {
    if (e.pointerType === 'touch' && !e.buttons) return
    schedule(
      chart.convertFromPixel(
        { xAxisIndex: 0 },
        e.clientX - $('chart').getBoundingClientRect().left,
      ),
    )
  }
  $('chart').onpointerdown = $('chart').onpointermove
  chart.on('click', (e) => {
    const group = lines.find((l) => key(l.members[0]) === e.seriesId)?.members
    if (!group) return
    if (group.length === 1) return detail(group[0])
    drawer(
      '重合的套餐',
      group
        .map(
          (r, i) =>
            '<button class="choice" data-member="' +
            i +
            '">' +
            thumbnail(r) +
            esc(label(r)) +
            '</button>',
        )
        .join(''),
    )
    for (const b of $('content').querySelectorAll('[data-member]'))
      b.onclick = () => detail(group[b.dataset.member])
  })
  $('legend').onclick = (e) => {
    const b = e.target.closest('button')
    if (b) detail(rows[b.dataset.i])
  }
  $('legend').onpointerover = (e) => {
    const b = e.target.closest('button')
    if (b)
      chart.dispatchAction({
        type: 'highlight',
        seriesId: key(leader(rows[b.dataset.i])),
      })
  }
  $('legend').onpointerout = () => chart.dispatchAction({ type: 'downplay' })
  $('effort').onchange = (e) => {
    state.effort = e.target.value
    draw()
  }
  for (const axis of ['price', 'time'])
    $(axis).onclick = () => {
      state.axis = axis
      draw(true)
    }
  $('reset').onclick = () => {
    expanded = false
    state = { ...defaults }
    draw(true)
  }
  $('share').onclick = () => share('rank', { ...state, x })
  $('rankGallery').onclick = () => openGallery(rows)
  $('toTable').onclick = () =>
    compare(
      rows.map((r) => ({
        r,
        count: copiesAt(r, x, state),
      })),
    )
  $('edit').onclick = () => {
    const list = available()
    drawer(
      '比较对象',
      list
        .map(
          (r, i) =>
            `<label class="choice"><input type="checkbox" value="${i}" ${rows.includes(r) ? 'checked' : ''}> ${esc(label(r))}</label>`,
        )
        .join('') +
        '<button class="btn" id="all">全选</button> <button class="btn primary" id="apply">应用</button>',
    )
    $('all').onclick = () =>
      $('content')
        .querySelectorAll('input')
        .forEach((b) => (b.checked = true))
    $('apply').onclick = () => {
      const chosen = [...$('content').querySelectorAll(':checked')].map((b) =>
        key(list[b.value]),
      )
      state.selection = chosen.length === list.length ? null : chosen
      $('drawer').close()
      draw()
    }
  }
  $('limits').onclick = () => {
    const price = isPrice()
    drawer(
      '比较条件',
      `<label class="choice"><input type="checkbox" id="multi" ${state.multi ? 'checked' : ''}> 允许叠加多份订阅</label>
  <label>${price ? '每月工作时间上限（小时）' : '每月预算（美元）'}<input type="number" min="0.01" step="0.01" id="limit" placeholder="${price ? '不限制' : '每种各一份'}" value="${price ? state.minutes / 60 || '' : state.budget / 100 || ''}"></label>
  <p>留空可取消限制。多份额度按单实例速度消耗。</p><button class="btn primary" id="apply">应用</button>`,
    )
    $('apply').onclick = () => {
      const input = $('limit')
      input.max = price ? 744 : 100000
      if (!input.reportValidity()) return
      state.multi = $('multi').checked
      state[price ? 'minutes' : 'budget'] =
        Math.round(+input.value * (price ? 60 : 100)) || null
      $('drawer').close()
      draw()
    }
  }
  function resize() {
    if (stale || !$('chart').clientWidth) return
    if (
      chart.getWidth() === $('chart').clientWidth &&
      chart.getHeight() === $('chart').clientHeight
    )
      return
    chart.resize()
    move(x)
  }
  const observer = new ResizeObserver(resize)
  observer.observe($('chart'))
  expanded = isPrice() && config?.x > 25000
  draw(true)
  if (Number.isFinite(config?.x)) move(config.x)
  return {
    resize,
    dispose() {
      stale = true
      observer.disconnect()
      cancelAnimationFrame(frame)
      cancelAnimationFrame(roll)
      chart.dispose()
    },
  }
}
