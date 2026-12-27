import {
  $,
  esc,
  icons,
  icon,
  fmt,
  model,
  unique,
  opts,
  enter,
  drawer,
  reduce,
} from './ui.js'
import { sampleIndex } from './model.js'
import { cacheInfo } from './cache.js'
import { board } from './board.js'
import { matrix } from './matrix.js'

const repo = 'https://github.com/klarkxy/pelicans-per-month'
// Editorial picks, independent of rank. Missing samples are skipped.
const featured = [
  'klarkxy_20261226T182455Z',
  'klarkxy_20261227T042104Z',
  'klarkxy_20261226T172915Z',
]
const preview = (s) =>
  '<img loading="lazy" src="previews/' +
  encodeURIComponent(s.sample) +
  '.svg" alt="' +
  esc(model(s.model)) +
  ' 的杂技鹈鹕">'
const caption = (s) =>
  esc(model(s.model) + ' · ' + s.effort + ' · @' + s.author)
function carousel(works, open) {
  const slides = featured
    .map((id) => works.find((w) => w.sample === id))
    .filter(Boolean)
  if (!slides.length && works.length) slides.push(works.at(-1))
  if (!slides.length) return
  $('cover').innerHTML = `<div class="intro"><small>PELICANS PER MONTH</small>
 <h1>你的 AI 订阅，<br>一个月能画<em>几只鹈鹕？</em></h1>
 <p>一辆独轮车，三颗杂技球。用同一道题，看看每份订阅能交出多少幅作品。</p>
 <div class="row"><button id="prev" aria-label="上一幅">${icon('chevron-left')}</button><b id="pageNo"></b>
 <button id="next" aria-label="下一幅">${icon('chevron-right')}</button><button id="pause"></button></div></div>
 <button id="art"></button>`
  let i = 0,
    paused = reduce.matches,
    timer
  const show = (step = 0) => {
    i = (i + step + slides.length) % slides.length
    const s = slides[i]
    $('art').innerHTML = preview(s) + '<span>' + caption(s) + '</span>'
    enter($('art'), step * 12)
    $('pageNo').textContent = '0' + (i + 1) + ' / 0' + slides.length
    $('pause').innerHTML = icon(paused ? 'play' : 'pause')
    $('pause').setAttribute('aria-label', paused ? '播放轮播' : '暂停轮播')
    icons()
    clearInterval(timer)
    if (!paused && slides.length > 1)
      timer = setInterval(() => {
        if (
          !document.hidden &&
          !$('rank').hidden &&
          !$('drawer').open &&
          !$('cover').matches(':hover')
        )
          show(1)
      }, 9000)
  }
  $('prev').onclick = () => show(-1)
  $('next').onclick = () => show(1)
  $('pause').onclick = () => {
    paused = !paused
    show()
  }
  let startX,
    swiped = false
  $('art').onpointerdown = (e) => {
    startX = e.clientX
    swiped = false
  }
  $('art').onpointerup = (e) => {
    const delta = e.clientX - startX
    if (Math.abs(delta) > 48) {
      swiped = true
      show(delta < 0 ? 1 : -1)
    }
  }
  $('art').onclick = (e) => {
    if (!swiped || e.detail === 0) open(slides[i])
  }
  reduce.addEventListener('change', () => {
    paused = reduce.matches
    show()
  })
  show()
}
function start(data) {
  const { works, ranked, projections = [] } = data
  const fallback = $('fallback')
  const cards = [...fallback.querySelectorAll('.entry')]
  const byId = new Map(
    cards.map((c) => [
      c.querySelector('a').getAttribute('href').split('/').at(-2),
      c,
    ]),
  )
  const bySample = new Map(works.map((w) => [w.sample, w]))
  const samplesFor = (r) =>
    r.samples.map((id) => bySample.get(id)).filter(Boolean)
  let linked = null,
    origin,
    returnY
  function thumbnail(r) {
    if (!r) return ''
    const s = bySample.get(r.samples[0])
    return s
      ? '<div class="mini">' +
          preview(s) +
          (r.samples.length > 1 ? '<sup>×' + r.samples.length + '</sup>' : '') +
          '</div>'
      : ''
  }
  function openGallery(rows) {
    linked = sampleIndex(rows)
    origin = $('rank').hidden ? 'compare' : 'rank'
    if ($('drawer').open) $('drawer').close()
    returnY = window.scrollY
    for (const f of $('filters').children) f.value = ''
    location.hash = 'gallery'
  }
  const tabs = ['rank', 'compare', 'gallery']
  $('app').innerHTML =
    `<header><nav class="wrap"><a class="brand" href="#rank"><i></i>PPM<span>鹈鹕榜</span></a>
 <div class="tabs">${tabs.map((t, i) => '<a href="#' + t + '">' + icon(['chart-no-axes-combined', 'grid-2x2', 'images'][i]) + ['排行榜', '自由比较', '展览馆'][i] + '</a>').join('')}</div>
 <a class="btn primary" href="${repo}/blob/main/SUBMISSION_PROMPT.md">投一只 ${icon('arrow-up-right')}</a></nav></header>
 <main class="wrap"><section id="rank"><div id="cover"></div><div id="board"></div></section>
 <section id="compare" hidden></section>
 <section id="gallery" hidden><div class="line"><h1>鹈鹕展览馆</h1><b id="total"></b></div>
 <div id="linked" class="line" hidden><button id="returnTo">${icon('arrow-left')} <span></span></button><button id="clearLink">查看全部作品</button></div>
 <div id="filters" class="row">${[
   ['model', '模型'],
   ['author', '作者'],
   ['harness', '客户端'],
   ['effort', '思考档'],
 ]
   .map(
     ([k, t]) =>
       '<select aria-label="' +
       t +
       '" name="' +
       k +
       '">' +
       opts([['', '全部' + t], ...unique(works.map((w) => w[k]))]) +
       '</select>',
   )
   .join('')}</div><div id="grid"></div></section>
 <footer><p>纯娱乐，不构成购买建议。只统计达标交付，不统计成功率。每日北京时间 00:00 启动更新。</p>
 <div class="row"><a href="${repo}/blob/main/TASK.md">题面</a><a href="${repo}/blob/main/SPEC.md">计算规范</a><a href="report.json">数据 JSON</a><a href="${repo}">GitHub ↗</a></div></footer></main>
 <dialog id="drawer"><button id="close" aria-label="关闭">${icon('x')}</button><div id="content"></div></dialog><div role="status" id="status"></div>`
  $('close').onclick = () => $('drawer').close()
  $('drawer').onclose = () => $('content').replaceChildren()
  function work(s) {
    const plans = ranked.filter((r) => r.samples.includes(s.sample))
    drawer(
      '作品详情',
      (byId.get(s.sample)?.outerHTML || preview(s)) + cacheInfo([s], plans),
    )
  }
  function detail(r) {
    const samples = samplesFor(r)
    drawer(
      r.plan_name,
      `<p>${esc(r.group.join(' · '))}</p>
   ${r.cross_client ? '<p class="projection">跨客户端估算 · 样本来自 ' + esc(r.group[1]) + '，未在目标套餐上实测。</p>' : ''}
   <h1>${fmt(r.ppm)} <small>只/月 · 单份</small></h1>
   <button class="btn primary" id="groupGallery">${icon('images')} 查看这组作品（${samples.length}）</button>
   <p>$${r.usd} / 月　·　${r.per_usd} 只/美元　·　${r.pph} 只/小时</p>
   <p>${r.n} 份样本 · ${r.authors} 位作者 · 置信度 ${esc(r.confidence)}</p>
   ${cacheInfo(samples, [r])}
   <details><summary>查看换算依据</summary><p>${esc(r.workload)} 负载<br>输入、缓存读、缓存写、输出权重分别为 ${esc(r.weights.join(' / '))}<br>数据日期 ${esc(r.data_date)}</p>
   <a href="${repo}/blob/main/SPEC.md">完整公式 ↗</a></details>
   ${samples.map((s) => byId.get(s.sample)?.outerHTML || preview(s)).join('')}`,
    )
    $('groupGallery').onclick = () => openGallery([r])
  }
  const links = { detail, thumbnail, openGallery }
  $('returnTo').onclick = () => {
    location.hash = origin
  }
  $('clearLink').onclick = () => {
    linked = null
    for (const f of $('filters').children) f.value = ''
    gallery()
  }
  function gallery() {
    $('linked').hidden = !linked
    if (linked)
      $('returnTo').querySelector('span').textContent =
        origin === 'rank' ? '返回排行榜' : '返回自由比较'
    const list = works
      .filter((w) => !linked || linked.has(w.sample))
      .filter((w) =>
        [...$('filters').children].every(
          (f) => !f.value || f.value === w[f.name],
        ),
      )
      .sort((a, b) =>
        b.sample.split('_')[1].localeCompare(a.sample.split('_')[1]),
      )
    $('total').textContent = list.length + ' 幅作品'
    $('grid').innerHTML =
      list
        .map(
          (w, i) =>
            '<button data-i="' +
            i +
            '">' +
            preview(w) +
            '<strong>' +
            caption(w) +
            '</strong>' +
            (linked
              ? '<small>' +
                esc([...linked.get(w.sample)].join(' · ')) +
                '</small>'
              : '') +
            '<small>' +
            esc(
              byId.get(w.sample)?.querySelector('p').textContent || w.harness,
            ) +
            '</small></button>',
        )
        .join('') || '<p>这个组合还没有投稿。</p>'
    $('grid').onclick = (e) => {
      const b = e.target.closest('button')
      if (b) work(list[b.dataset.i])
    }
    enter($('grid'))
  }
  $('filters').onchange = gallery
  carousel(works, work)
  let chart, table, transfer
  function route() {
    const [id, hash] = location.hash.slice(1).split('=')
    const tab = tabs.includes(id) ? id : 'rank'
    let config
    if (hash && hash.length < 100000)
      try {
        config = JSON.parse(decodeURIComponent(hash))
      } catch {}
    tabs.forEach((t, i) => {
      $(t).hidden = t !== tab
      document
        .querySelectorAll('.tabs a')
        [i].setAttribute('aria-current', t === tab ? 'page' : 'false')
    })
    const returning = tab === origin && returnY != null
    if (tab === 'gallery') gallery()
    else {
      $('grid').replaceChildren()
      linked = null
      if (returning) config = undefined
    }
    if (tab === 'rank') {
      if (!chart || config) {
        chart?.dispose()
        chart = board(
          ranked,
          links,
          (rows) => {
            transfer = rows
            location.hash = 'compare'
          },
          config,
        )
      }
      chart?.resize()
    }
    if (tab === 'compare' && (!table || transfer || config)) {
      matrix(ranked, links, transfer, config, projections)
      transfer = null
      table = true
    }
    enter($(tab))
    scrollTo(0, returning ? returnY : 0)
    if (tab !== 'gallery') returnY = null
  }
  $('app').hidden = false
  fallback.hidden = true
  route()
  icons()
  window.addEventListener('hashchange', route)
}
fetch('report.json')
  .then((r) => r.json())
  .then(start)
  .catch((e) => {
    console.error(e)
    $('fallback').hidden = false
    $('app').hidden = true
  })
