import {
  $,
  esc,
  usd,
  icon,
  fmt,
  model,
  unique,
  opts,
  enter,
  drawer,
  onDrawerCleanup,
  runDrawerCleanup,
  toast,
  reduce,
} from './ui.js'
import { sampleIndex, partitionWorks, cents, stripPreviewUrl } from './model.js'
import { cacheInfo } from './cache.js'
import { telemetryFold, telemetrySummary } from './telemetry.js'
import { board } from './board.js'
import { matrix } from './matrix.js'

import {
  cover,
  mark,
  artworkControls,
  preview,
  isPaused,
  setPaused,
  onPauseChange,
} from './cover.js'
import { leaderboard } from './leaderboard.js'
import {
  mergeRankUrlRole,
  orderedEfforts,
  parseTabHash,
  planVariantsFor,
  variantSwitcherLabel,
} from './ranking.js'
import { coverage, inRole, roleName, roleOptions } from './tiers.js'
import { compareArt } from './art-compare.js'
import { credit, authorCount } from './attribution.js'
import {
  pickMedianSample,
  pickMedianIndex,
  groupGalleryWorks,
  groupAuthorsLabel,
  samplePillTitle,
  compareSampleDesc,
} from './samples.js'

const repo = 'https://github.com/klarkxy/pelicans-per-month'
const weightSources = new Map([
  ['metered', 'API 分项标价'],
  ['list_price', '上游模型标价'],
  ['quota_coefficients', '套餐用量系数'],
  ['channel_price', '渠道分项标价'],
  ['subscription_note', '订阅额度计算记录'],
])
const stripPreview = (s) =>
  '<img loading="lazy" class="strip" src="' +
  esc(stripPreviewUrl(s.sample)) +
  '" alt="' +
  esc(model(s.model)) +
  ' 6 帧关键时刻总览（0 / 0.5 / 1.25 / 2.25 / 3.5 / 4.75 秒）">'
const caption = (s) =>
  esc(model(s.model) + ' · ' + s.effort + ' · ' + credit(s.author))

function gateSummary(s) {
  const entries = Object.entries(s.checks || {})
  const passed = entries.filter(([, v]) => v == null).length
  return `验收 ${passed}/${entries.length}`
}

function gateList(s) {
  const entries = Object.entries(s.checks || {})
  if (!entries.length) return ''
  return (
    '<ul class="gate-list">' +
    entries
      .map(
        ([k, v]) =>
          '<li><b>' +
          esc(k) +
          '</b> · ' +
          esc(v == null ? '通过' : v) +
          '</li>',
      )
      .join('') +
    '</ul>'
  )
}

const compactRate = (n) => (n >= 1 ? n.toFixed(2) : n.toFixed(3))
const sourceUrl = (s) =>
  `${repo}/blob/main/submissions/${encodeURIComponent(s.sample)}/pelican.html`

function tokenGridHtml(s) {
  const u = s.usage || {}
  const cols = [
    ['input', '输入'],
    ['cache_read', '缓存读'],
    ['cache_write', '缓存写'],
    ['output', '输出'],
  ]
    .map(
      ([k, name]) =>
        `<div><dt>${name}</dt><dd>${u[k] != null ? fmt(u[k]) : '—'}</dd></div>`,
    )
    .join('')
  return `<dl class="token-grid" aria-label="Token 用量">${cols}</dl>`
}

function start(data) {
  const { works = [], ranked = [], projections = [] } = data
  const { galleryWorks, archiveWorks } = partitionWorks(data)
  const models = coverage({ ...data, ranked, galleryWorks })
  const fallback = $('fallback')
  const cards = [...fallback.querySelectorAll('.entry')]
  const byId = new Map(
    cards.map((c) => [
      c.dataset.sample ||
        c.querySelector('a')?.getAttribute('href')?.split('/').at(-2),
      c,
    ]),
  )
  const bySample = new Map(works.map((w) => [w.sample, w]))
  const archiveIds = new Set(archiveWorks.map((w) => w.sample))
  const samplesFor = (r) =>
    r.samples.map((id) => bySample.get(id)).filter(Boolean)
  let linked = null,
    origin,
    returnY

  function statusText(s) {
    const fallbackStatus = byId.get(s.sample)?.querySelector('p')?.textContent
    if (fallbackStatus) return fallbackStatus
    if (archiveIds.has(s.sample)) {
      return (
        '实验记录（未达标归档） · ' +
        ((s.reasons || []).join('、') || '验收未全过')
      )
    }
    return (s.reasons || []).length
      ? '默认图鉴 · ' + s.reasons.join('、')
      : s.harness
  }

  function thumbnail(r) {
    if (!r) return ''
    const samples = samplesFor(r)
    const s = pickMedianSample(samples, r.weights) || bySample.get(r.samples[0])
    return s
      ? '<div class="mini">' +
          preview(s, { small: true }) +
          (r.samples.length > 1 ? '<sup>×' + r.samples.length + '</sup>' : '') +
          '</div>'
      : ''
  }

  let currentTab = 'rank'
  function resetFilters() {
    for (const f of $('filters').querySelectorAll('select'))
      f.value = f.name === 'role' ? 'all' : ''
  }

  function openGallery(rows) {
    linked = rows ? sampleIndex(rows) : null
    origin = currentTab
    if ($('drawer').open) $('drawer').close()
    returnY = window.scrollY
    resetFilters()
    $('groupWorks').checked = !linked
    location.hash = 'gallery'
  }

  function showModel(id) {
    openGallery()
    $('filters').querySelector('[name=model]').value = id
  }

  function look(role, selected) {
    compareArt(galleryWorks, work, role, selected)
  }

  const nav = {
    rank: ['排行榜', 'trophy'],
    simulate: ['产量模拟', 'chart-no-axes-combined'],
    compare: ['自由比较', 'grid-2x2'],
    gallery: ['作品图鉴', 'images'],
  }
  const tabs = Object.keys(nav)
  const date = $('app').dataset.date
  const source = fallback.querySelector('footer a')?.getAttribute('href')
  const mail = $('mailEntry')?.getAttribute('href')
  $('app').innerHTML = `<header><nav class="wrap" aria-label="主导航">
    <a class="brand" href="#rank" aria-label="PPM 鹈鹕榜">${mark}<strong>PPM</strong><span>鹈鹕榜</span></a>
    <div class="site-tabs">${tabs.map((t) => `<a href="#${t}">${icon(nav[t][1])}${nav[t][0]}</a>`).join('')}</div>
    <div class="row nav-end">
      <button id="playArt"></button>
      <a class="github" href="${repo}" aria-label="GitHub 项目" title="GitHub">${icon('github')}</a>
      <button id="submitOptions" class="btn primary">投一只 ${icon('chevron-down')}</button>
    </div></nav></header>
  <main class="wrap">
    <section id="rank"><div id="cover"></div><div id="leaderboard"></div></section>
    <section id="simulate" hidden><div id="board"></div></section>
    <section id="compare" hidden></section>
    <section id="gallery" hidden>
      <div class="page-title line"><h1>作品图鉴</h1>
        <button class="btn" id="galleryLook" ${galleryWorks.length < 2 ? 'hidden' : ''}>${icon('git-compare-arrows')} 作品对照</button>
      </div>
      <div id="linked" class="line" hidden><button id="returnTo">${icon('arrow-left')} <span></span></button><button id="clearLink">查看全部达标作品</button></div>
      <div id="filters" class="row">
        <select name="role" aria-label="图鉴模型定位">${opts(
          roleOptions(
            galleryWorks.map((w) => w.model),
            '全部定位',
          ),
          'all',
        )}</select>${[
          ['model', '模型'],
          ['author', '作者'],
          ['harness', '客户端'],
          ['effort', '思考档'],
        ]
          .map(([k, t]) => {
            const values = unique(galleryWorks.map((w) => w[k]))
            const choices =
              k === 'effort'
                ? orderedEfforts(values)
                : k === 'model'
                  ? values.map((v) => [v, model(v)])
                  : values
            return `<select aria-label="${t}" name="${k}">${opts([['', '全部' + t], ...choices])}</select>`
          })
          .join(
            '',
          )}<label class="gallery-group-toggle"><input type="checkbox" id="groupWorks" checked> 按组合归并</label><button class="text-link" id="galleryReset">${icon('rotate-ccw')} 重置筛选</button>
      <span id="total" role="status"></span></div>
      <div id="grid"></div>
      <details id="archiveBox" class="archive-box" hidden><summary id="archiveSummary"></summary>
        <div id="archiveGrid" class="archive-grid"></div></details>
    </section>
    <footer><div><strong>Pelicans Per Month</strong>${date ? '　' + esc(date) : ''}　纯娱乐，不构成购买建议。</div>
      <div class="row"><a href="${repo}/blob/main/docs/TASK.md">题面</a><a href="${repo}/blob/main/docs/SPEC.md">计算规范</a>
      ${source ? `<a href="${esc(source)}">价格与额度</a>` : ''}
      <a href="report.json">数据 JSON</a><a href="${repo}">GitHub ↗</a></div></footer>
  </main>
  <dialog id="drawer" aria-labelledby="drawerTitle">
    <div class="drawer-heading"><h2 id="drawerTitle"></h2><button id="close" aria-label="关闭">${icon('x')}</button></div>
    <div id="content"></div></dialog>
  <div role="status" id="status"></div>`
  $('close').onclick = () => $('drawer').close()
  $('submitOptions').onclick = () => {
    drawer('投稿', `<div class="submit-options">
      <p><strong>想上排行榜，开跑前先计时并记录用量。</strong>只交 <code>pelican.html</code> 无法上榜；缺耗时或任一栏 Token 用量时，9 项验收全过后仅进默认图鉴（合规但未全过的仅进实验记录）。</p>
      <p>每次投稿都须同时提交 <code>pelican.html</code> 和 <code>metadata.json</code>（含模型、客户端、思考档、<code>duration_ms</code> 与四栏 <code>usage</code>）。</p>
      <a class="btn primary" href="${repo}/blob/main/SUBMISSION_PROMPT.md">${icon('github')} 用本地 Agent 投稿（含匿名 ZIP 打包） ${icon('arrow-up-right')}</a>
      <a href="${repo}/blob/main/docs/CONTRIBUTING.md">手动投稿步骤与格式</a>
      <h3>匿名邮件投稿</h3>
      ${mail ? `<p>无需 GitHub 账号。维护者和邮件服务商可见发件地址。</p>
        <p>可用上方提示词选「匿名邮件打包」自动生成无密码 ZIP 和邮件正文，也可手动附上 <code>pelican.html</code> 与 <code>metadata.json</code>（或仅含两者的 ZIP）。文件和计量经审核后公开。</p>
        <a class="btn" href="${esc(mail)}">${icon('mail')} ${esc(mail.slice(7).split('?')[0])}</a>` : '<p>暂未开放</p>'}
      <a href="${repo}/blob/main/docs/ANONYMOUS.md">匿名投稿须知与模板</a>
    </div>`)
  }
  $('drawer').onclose = () => {
    if ($('drawer').open) return
    runDrawerCleanup()
    $('content').replaceChildren()
  }
  artworkControls(reduce)
  const CAROUSEL_MS = 6000

  function sampleStatusText(index, total, medianIndex) {
    return (
      `第 ${index + 1} / ${total} 份样本` +
      (index === medianIndex ? '（中位数代表）' : '')
    )
  }

  function sampleMetaHtml(s, { index = 0, total = 1, medianIndex = 0 } = {}) {
    const setupLabel = s.setup === 'clean' ? '纯净环境' : '非纯净环境'
    const dur =
      s.duration_ms != null
        ? (s.duration_ms / 1000).toFixed(2) + ' 秒'
        : '耗时未知'
    const archived = archiveIds.has(s.sample)
    const status = statusText(s)
    const showNote = Boolean(
      status && status !== s.harness && status !== '已参与排名',
    )
    const prefix =
      total > 1
        ? `<strong>#${index + 1}</strong>${index === medianIndex ? '<span class="sample-median-tag">中位数</span>' : ''}`
        : ''
    return `<div class="sample-meta-head">${prefix}<span>${esc([dur, setupLabel, credit(s.author)].join(' · '))}</span></div>
      ${showNote ? `<p class="sample-status-note${archived ? ' archived' : ''}">${esc(status)}</p>` : ''}
      ${tokenGridHtml(s)}`
  }

  function sampleFoldsHtml(s, { openStrip = false, includeCache = false } = {}) {
    const archived = archiveIds.has(s.sample)
    const plans = includeCache
      ? ranked.filter((r) => r.samples.includes(s.sample))
      : []
    return `${includeCache ? cacheInfo([s], plans) : ''}
      <details class="drawer-fold"${openStrip ? ' open' : ''}><summary><span class="fold-title">6 帧总览</span></summary><div class="fold-body">${stripPreview(s)}</div></details>
      <details class="drawer-fold"${archived ? ' open' : ''}><summary><span class="fold-title">${esc(gateSummary(s))}</span></summary><div class="fold-body">${gateList(s)}</div></details>
      ${telemetryFold(s.profile)}`
  }

  function sampleSwitcherHtml(samples, medianIndex) {
    if (samples.length <= 1) return ''
    const pills = samples
      .map((s, i) => {
        const isMed = i === medianIndex
        return `<button type="button" class="sample-pill${isMed ? ' is-median' : ''}" data-sample-index="${i}" aria-pressed="${isMed}" aria-label="第 ${i + 1} 份样本${isMed ? '，中位数代表' : ''}" title="${esc(samplePillTitle(s, isMed))}">#${i + 1}${isMed ? '<span>中位数</span>' : ''}</button>`
      })
      .join('')
    return `<div class="sample-switcher">
      <div class="sample-switcher-bar">
        <button type="button" class="sample-nav" data-sample-step="-1" aria-label="上一份样本" title="上一份样本">${icon('arrow-left')}</button>
        <div class="sample-pills" role="group" aria-label="选择样本">${pills}</div>
        <button type="button" class="sample-nav" data-sample-step="1" aria-label="下一份样本" title="下一份样本">${icon('arrow-right')}</button>
        <button type="button" class="btn sample-carousel-toggle" data-sample-carousel aria-pressed="false" title="开启 6 秒自动轮播">${icon('play')}<span>6秒轮播</span></button>
      </div>
      <div class="sample-switcher-status sr-only" role="status" aria-live="polite">${esc(sampleStatusText(medianIndex, samples.length, medianIndex))}</div>
      <div class="sample-carousel-note" hidden></div>
    </div>`
  }

  function mountSampleStage(samples, medianIndex, { includeCache = false } = {}) {
    if (samples.length <= 1) return
    const stage = $('content').querySelector('.sample-stage')
    if (!stage) return
    const statusEl = stage.querySelector('.sample-switcher-status')
    const noteEl = stage.querySelector('.sample-carousel-note')
    const pillsEl = stage.querySelector('.sample-pills')
    const artworkEl = stage.querySelector('.stage-artwork')
    const metaEl = stage.querySelector('.stage-sample-meta')
    const foldsEl = stage.querySelector('.stage-sample-folds')
    const sourceLinkEl = stage.querySelector('.stage-source-link')
    const carouselBtn = stage.querySelector('[data-sample-carousel]')
    let current = medianIndex
    let timer = null

    function setNote(text, { pauseAction = false } = {}) {
      noteEl.dataset.pauseNote = pauseAction ? '1' : ''
      if (!text) {
        noteEl.replaceChildren()
        noteEl.hidden = true
        return
      }
      noteEl.innerHTML =
        `<span>${esc(text)}</span>` +
        (pauseAction
          ? '<button type="button" class="text-link" data-resume-play>恢复播放并轮播</button>'
          : '')
      noteEl.hidden = false
    }

    function stopCarousel(note = '', options = {}) {
      if (timer != null) {
        clearInterval(timer)
        timer = null
      }
      if (carouselBtn) {
        carouselBtn.setAttribute('aria-pressed', 'false')
        carouselBtn.innerHTML = `${icon('play')}<span>6秒轮播</span>`
        carouselBtn.title = '开启 6 秒自动轮播'
      }
      setNote(note, options)
    }

    function hasPanelSelection(panel) {
      if (!panel) return false
      const sel = window.getSelection?.()
      if (!sel || sel.isCollapsed || !sel.rangeCount) return false
      if (panel.contains(sel.anchorNode) || panel.contains(sel.focusNode))
        return true
      return Boolean(sel.containsNode?.(panel, true))
    }

    function startCarousel() {
      if (timer != null) return
      setNote('')
      carouselBtn.setAttribute('aria-pressed', 'true')
      carouselBtn.innerHTML = `${icon('pause')}<span>停止轮播</span>`
      carouselBtn.title = '停止 6 秒自动轮播'
      timer = setInterval(() => {
        if (!$('drawer')?.open || !stage.isConnected) {
          stopCarousel()
          return
        }
        if (document.hidden) return
        if (isPaused()) {
          stopCarousel('全局作品动画已暂停，自动轮播已停止', {
            pauseAction: true,
          })
          return
        }
        if (
          [metaEl, foldsEl, sourceLinkEl].some(
            (panel) =>
              panel?.contains(document.activeElement) ||
              hasPanelSelection(panel),
          )
        ) {
          stopCarousel('正在浏览当前样本详情，自动轮播已暂停')
          return
        }
        select(current + 1, { fromCarousel: true })
      }, CAROUSEL_MS)
    }

    function revealPill(pill) {
      if (!pill || pillsEl.scrollWidth <= pillsEl.clientWidth) return
      const left = pill.offsetLeft - pillsEl.offsetLeft
      const right = left + pill.offsetWidth
      if (left < pillsEl.scrollLeft) {
        pillsEl.scrollLeft = Math.max(0, left - 12)
      } else if (right > pillsEl.scrollLeft + pillsEl.clientWidth) {
        pillsEl.scrollLeft = right - pillsEl.clientWidth + 12
      }
    }

    function select(nextIndex, { fromCarousel = false } = {}) {
      if (!fromCarousel) stopCarousel()
      current = ((nextIndex % samples.length) + samples.length) % samples.length
      const active = samples[current]
      statusEl.textContent = sampleStatusText(
        current,
        samples.length,
        medianIndex,
      )
      for (const pill of pillsEl.querySelectorAll('[data-sample-index]')) {
        const isCurrent = Number(pill.dataset.sampleIndex) === current
        pill.setAttribute('aria-pressed', isCurrent)
        if (isCurrent) revealPill(pill)
      }
      if (artworkEl) artworkEl.innerHTML = preview(active, { eager: true })
      if (metaEl)
        metaEl.innerHTML = sampleMetaHtml(active, {
          index: current,
          total: samples.length,
          medianIndex,
        })
      if (foldsEl)
        foldsEl.innerHTML = sampleFoldsHtml(active, {
          openStrip: false,
          includeCache,
        })
      if (sourceLinkEl) sourceLinkEl.href = sourceUrl(active)
    }

    for (const panel of [metaEl, foldsEl, sourceLinkEl]) {
      panel?.addEventListener('focusin', () => {
        if (timer != null) stopCarousel('正在浏览当前样本详情，自动轮播已暂停')
      })
    }
    metaEl?.addEventListener('pointerdown', () => {
      if (timer != null) stopCarousel('正在浏览当前样本详情，自动轮播已暂停')
    })
    foldsEl?.addEventListener(
      'toggle',
      (e) => {
        if (timer != null && e.target?.open)
          stopCarousel('正在浏览当前样本详情，自动轮播已暂停')
      },
      true,
    )

    stage.onclick = (e) => {
      const resumeBtn = e.target.closest('[data-resume-play]')
      if (resumeBtn) {
        setPaused(false)
        if (timer == null) startCarousel()
        carouselBtn.focus({ preventScroll: true })
        return
      }
      const stepBtn = e.target.closest('[data-sample-step]')
      if (stepBtn) {
        select(current + Number(stepBtn.dataset.sampleStep))
        return
      }
      const pill = e.target.closest('[data-sample-index]')
      if (pill) {
        select(Number(pill.dataset.sampleIndex))
        return
      }
      const toggle = e.target.closest('[data-sample-carousel]')
      if (!toggle) return
      if (timer != null) {
        stopCarousel()
        return
      }
      if (isPaused()) {
        setNote('全局作品动画已暂停，无法自动轮播。', { pauseAction: true })
        toast('全局作品动画已暂停')
        return
      }
      startCarousel()
    }

    revealPill(pillsEl.querySelector(`[data-sample-index="${medianIndex}"]`))
    if (!isPaused()) startCarousel()

    const unsubPause = onPauseChange((nowPaused) => {
      if (nowPaused && timer != null) {
        stopCarousel('全局作品动画已暂停，自动轮播已停止', {
          pauseAction: true,
        })
      } else if (!nowPaused && noteEl.dataset.pauseNote) {
        setNote('')
      }
    })

    const resizeObserver =
      typeof ResizeObserver === 'function'
        ? new ResizeObserver(() => {
            revealPill(
              pillsEl.querySelector(`[data-sample-index="${current}"]`),
            )
          })
        : null
    resizeObserver?.observe(pillsEl)

    onDrawerCleanup(() => {
      if (timer != null) {
        clearInterval(timer)
        timer = null
      }
      unsubPause()
      resizeObserver?.disconnect()
    })
  }

  function work(s) {
    const archived = archiveIds.has(s.sample)
    const heading = archived ? '实验记录详情（未达标归档）' : model(s.model)
    const subtitleParts = archived
      ? [model(s.model), roleName(s.model), s.harness, s.effort]
      : [roleName(s.model), s.harness, s.effort]
    drawer(
      heading,
      `<article class="sample-stage work-drawer${archived ? ' archived' : ''}">
        <p class="detail-subtitle">${esc(subtitleParts.join(' · '))}</p>
        <div class="stage-visual">
          <div class="stage-artwork">${preview(s, { eager: true })}</div>
        </div>
        <div class="stage-sample-meta">${sampleMetaHtml(s)}</div>
        <div class="drawer-folds">
          ${sampleFoldsHtml(s, { openStrip: true, includeCache: true })}
        </div>
        <div class="drawer-footer row">
          <a class="stage-source-link" href="${sourceUrl(s)}">作品源码 ↗</a>
        </div>
      </article>`,
    )
  }

  function workGroup(g) {
    if (g.count <= 1) return work(g.samples[0])
    const active = g.samples[g.medianIndex]
    drawer(
      `${model(g.model)} · ${g.effort}`,
      `<article class="sample-stage work-drawer">
        <p class="detail-subtitle">${esc([roleName(g.model), g.harness, g.count + ' 份样本', groupAuthorsLabel(g.samples)].join(' · '))}</p>
        <div class="stage-visual">
          <div class="stage-artwork">${preview(active, { eager: true })}</div>
          ${sampleSwitcherHtml(g.samples, g.medianIndex)}
        </div>
        <div class="stage-sample-meta">${sampleMetaHtml(active, { index: g.medianIndex, total: g.samples.length, medianIndex: g.medianIndex })}</div>
        <div class="drawer-folds stage-sample-folds">
          ${sampleFoldsHtml(active, { openStrip: false, includeCache: true })}
        </div>
        <div class="drawer-footer row">
          <a class="stage-source-link" href="${sourceUrl(active)}">作品源码 ↗</a>
        </div>
      </article>`,
    )
    mountSampleStage(g.samples, g.medianIndex, { includeCache: true })
  }

  function detail(r) {
    const samples = samplesFor(r)
    const medianIndex =
      samples.length > 1 ? Math.max(0, pickMedianIndex(samples, r.weights)) : 0
    const active = samples[medianIndex] || null
    const variants = planVariantsFor(r.cross_client ? projections : ranked, r)
    let activeRow = r

    const kpiStripHtml = (row) => {
      const sampleMeta = `${row.n} 份样本 · ${authorCount(row)}`
      return `<span class="kpi-main" title="PPM · Pelicans Per Month"><strong>${fmt(row.ppm)}</strong><small>PPM · 只/月</small></span>
        <span class="kpi-item" title="PPU · Pelicans Per USD"><b>${compactRate(row.per_usd)}</b><small>PPU · 只/$</small></span>
        <span class="kpi-item" title="PPH · Pelicans Per Hour"><b>${compactRate(row.pph)}</b><small>PPH · 只/h</small></span>
        <span class="kpi-item">单份 <b>${usd(cents(row))}</b>/月</span>
        <span class="kpi-item kpi-samples">${esc(sampleMeta)}</span>`
    }

    const basisFoldHtml = (row, open = false) =>
      `<details class="drawer-fold"${open ? ' open' : ''}><summary><span class="fold-title">换算依据</span></summary>
        <div class="fold-body">
          <p>${weightSources.get(row.weight_source) || 'API 分项标价'} · ${esc(row.workload)} 负载<br>输入 / 缓存读 / 缓存写 / 输出：${esc(row.weights.join(' / '))}<br>数据日期：${esc(row.data_date)}${row.quota_note ? `<br>${esc(row.quota_note)}` : ''}</p>
          <a href="${repo}/blob/main/docs/SPEC.md">完整公式 ↗</a>
        </div>
      </details>`

    const variantSwitcherHtml =
      variants.length > 1
        ? `<div class="variant-switcher" role="group" aria-label="切换套餐变体">
            <span class="variant-switcher-label">套餐变体</span>
            <div class="variant-pills">${variants
              .map(
                (v, idx) =>
                  `<button type="button" class="variant-pill" data-variant-index="${idx}" aria-pressed="${v.plan === activeRow.plan}">${esc(variantSwitcherLabel(v, variants))}</button>`,
              )
              .join('')}</div>
          </div>`
        : ''

    drawer(
      r.plan_name,
      `<div class="sample-stage plan-drawer">
        <p class="detail-subtitle">${esc([model(r.group[0]), roleName(r.group[0]), ...r.group.slice(1)].join(' · '))}</p>
        ${r.cross_client ? '<p class="projection">跨客户端估算 · ' + esc(r.group[1]) + '</p>' : ''}
        ${
          active
            ? `<div class="stage-visual">
            <div class="stage-artwork">${preview(active, { eager: true })}</div>
            ${sampleSwitcherHtml(samples, medianIndex)}
          </div>`
            : ''
        }
        ${variantSwitcherHtml}
        <div class="kpi-strip" aria-label="核心产量指标">${kpiStripHtml(activeRow)}</div>
        ${
          active
            ? `<div class="stage-sample-meta">${sampleMetaHtml(active, { index: medianIndex, total: samples.length, medianIndex })}</div>`
            : ''
        }
        <div class="drawer-folds">
          <div class="plan-cache-slot">${cacheInfo(samples, [activeRow])}</div>
          <div class="plan-basis-slot">${basisFoldHtml(activeRow)}</div>
          ${
            active
              ? `<div class="stage-sample-folds">${sampleFoldsHtml(active, { openStrip: false })}</div>`
              : ''
          }
        </div>
        <div class="drawer-footer row">
          <button class="btn" id="groupGallery" ${!samples.length ? 'disabled' : ''}>${icon('images')} 查看这组全部作品（${samples.length}）</button>
          ${active ? `<a class="stage-source-link" href="${sourceUrl(active)}">作品源码 ↗</a>` : ''}
        </div>
      </div>`,
    )
    $('groupGallery').onclick = () => openGallery([activeRow])
    const variantBar = $('content').querySelector('.variant-switcher')
    if (variantBar) {
      variantBar.onclick = (e) => {
        const btn = e.target.closest('[data-variant-index]')
        if (!btn) return
        const next = variants[Number(btn.dataset.variantIndex)]
        if (!next || next.plan === activeRow.plan) return
        const sameSamples =
          next.samples.length === activeRow.samples.length &&
          next.samples.every((id, i) => id === activeRow.samples[i])
        const sameWeights =
          Array.isArray(next.weights) &&
          Array.isArray(activeRow.weights) &&
          next.weights.length === activeRow.weights.length &&
          next.weights.every((w, i) => w === activeRow.weights[i])
        if (!sameSamples || !sameWeights) return detail(next)
        activeRow = next
        $('drawerTitle').textContent = next.plan_name
        for (const p of variantBar.querySelectorAll('[data-variant-index]')) {
          p.setAttribute(
            'aria-pressed',
            variants[Number(p.dataset.variantIndex)].plan === next.plan,
          )
        }
        const kpiEl = $('content').querySelector('.kpi-strip')
        if (kpiEl) kpiEl.innerHTML = kpiStripHtml(next)
        const cacheSlot = $('content').querySelector('.plan-cache-slot')
        if (cacheSlot) {
          const wasOpen = Boolean(cacheSlot.querySelector('details')?.open)
          cacheSlot.innerHTML = cacheInfo(samples, [next])
          if (wasOpen) {
            const d = cacheSlot.querySelector('details')
            if (d) d.open = true
          }
        }
        const basisSlot = $('content').querySelector('.plan-basis-slot')
        if (basisSlot) {
          const wasOpen = Boolean(basisSlot.querySelector('details')?.open)
          basisSlot.innerHTML = basisFoldHtml(next, wasOpen)
        }
      }
    }
    if (samples.length > 1) mountSampleStage(samples, medianIndex)
  }

  const links = {
    repo,
    detail,
    thumbnail,
    openGallery,
    showModel,
    look,
    models,
  }
  $('returnTo').onclick = () => {
    location.hash = origin
  }
  $('clearLink').onclick = () => {
    linked = null
    resetFilters()
    $('groupWorks').checked = true
    gallery()
  }
  $('galleryReset').onclick = () => {
    resetFilters()
    gallery()
    $('filters').querySelector('select').focus()
  }
  function renderArchive() {
    const box = $('archiveBox')
    if (linked || !archiveWorks.length) {
      box.hidden = true
      $('archiveGrid').replaceChildren()
      return
    }
    const sorted = [...archiveWorks].sort(compareSampleDesc)
    box.hidden = false
    $('archiveSummary').textContent =
      `实验记录（未达标归档 · ${sorted.length} 幅）`
    $('archiveGrid').innerHTML = sorted
      .map((w, i) => {
        const failed = Object.entries(w.checks || {})
          .filter(([, v]) => v != null)
          .map(([k]) => k)
        return (
          '<button data-ai="' +
          i +
          '">' +
          preview(w) +
          '<strong>' +
          caption(w) +
          '</strong><small>' +
          esc(gateSummary(w)) +
          (failed.length ? ' · 未过：' + esc(failed.join('、')) : '') +
          '</small><small>' +
          esc(statusText(w)) +
          '</small></button>'
        )
      })
      .join('')
    $('archiveGrid').onclick = (e) => {
      const b = e.target.closest('button')
      if (b) work(sorted[b.dataset.ai])
    }
  }

  function gallery() {
    $('linked').hidden = !linked
    if (linked)
      $('returnTo').querySelector('span').textContent = '返回' + nav[origin][0]
    const filters = [...$('filters').querySelectorAll('select')]
    $('galleryReset').hidden = !filters.some((f) =>
      f.name === 'role' ? f.value !== 'all' : f.value,
    )
    const list = galleryWorks
      .filter((w) => !linked || linked.has(w.sample))
      .filter((w) =>
        filters.every((f) =>
          f.name === 'role'
            ? inRole(w.model, f.value)
            : !f.value || f.value === w[f.name],
        ),
      )
      .sort(compareSampleDesc)
    const grouped = $('groupWorks').checked
    $('galleryLook').disabled = list.length < 2
    $('galleryLook').onclick = () =>
      look(
        $('filters').querySelector('[name=role]').value,
        linked || filters.some((f) => f.name !== 'role' && f.value)
          ? list.map((w) => w.sample)
          : undefined,
      )
    if (grouped) {
      const groups = groupGalleryWorks(list)
      $('total').textContent = groups.length
        ? `${groups.length} 组（共 ${list.length} 幅达标作品）`
        : '0 幅达标作品'
      $('grid').innerHTML =
        groups
          .map((g, i) => {
            const rep = g.representative
            const tel = telemetrySummary(rep.profile)
            const linkedPlans = linked
              ? unique(
                  g.samples.flatMap((s) => [...(linked.get(s.sample) || [])]),
                )
              : []
            if (g.count === 1) {
              return (
                '<button data-gi="' +
                i +
                '">' +
                preview(rep) +
                '<strong>' +
                caption(rep) +
                '</strong>' +
                (linkedPlans.length
                  ? '<small>' + esc(linkedPlans.join(' · ')) + '</small>'
                  : '') +
                (tel
                  ? '<small class="telemetry-summary">' + esc(tel) + '</small>'
                  : '') +
                '<small>' +
                esc(
                  roleName(rep.model) +
                    ' · ' +
                    statusText(rep).replace(/^默认图鉴 · /, ''),
                ) +
                '</small></button>'
              )
            }
            return (
              '<button data-gi="' +
              i +
              '">' +
              '<div class="card-media">' +
              preview(rep) +
              '<span class="sample-badge" aria-label="共 ' +
              g.count +
              ' 份样本">×' +
              g.count +
              '</span></div>' +
              '<strong>' +
              esc(model(g.model) + ' · ' + g.effort) +
              '</strong>' +
              (linkedPlans.length
                ? '<small>' + esc(linkedPlans.join(' · ')) + '</small>'
                : '') +
              (tel
                ? '<small class="telemetry-summary">' + esc(tel) + '</small>'
                : '') +
              '<small>' +
              esc(
                roleName(g.model) +
                  ' · ' +
                  g.harness +
                  ' · ' +
                  g.count +
                  ' 份 · ' +
                  groupAuthorsLabel(g.samples),
              ) +
              '</small></button>'
            )
          })
          .join('') || '<p>无匹配作品</p>'
      $('grid').onclick = (e) => {
        const b = e.target.closest('button')
        if (!b) return
        const g = groups[b.dataset.gi]
        if (g) workGroup(g)
      }
    } else {
      $('total').textContent = list.length + ' 幅达标作品'
      $('grid').innerHTML =
        list
          .map((w, i) => {
            const tel = telemetrySummary(w.profile)
            return (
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
              (tel
                ? '<small class="telemetry-summary">' + esc(tel) + '</small>'
                : '') +
              '<small>' +
              esc(
                roleName(w.model) +
                  ' · ' +
                  statusText(w).replace(/^默认图鉴 · /, ''),
              ) +
              '</small></button>'
            )
          })
          .join('') || '<p>无匹配作品</p>'
      $('grid').onclick = (e) => {
        const b = e.target.closest('button')
        if (b) work(list[b.dataset.i])
      }
    }
    renderArchive()
    enter($('grid'))
  }

  $('filters').onchange = gallery
  let chart, table, transfer, rankingReady
  function compareRows(rows) {
    transfer = rows
    location.hash = 'compare'
  }
  function route() {
    const parsed = parseTabHash(location.hash)
    let tab = tabs.includes(parsed.id) ? parsed.id : 'rank'
    let config
    if (parsed.payload && parsed.payload.length < 100000) {
      try {
        config = JSON.parse(decodeURIComponent(parsed.payload))
      } catch {}
    }
    // Older #rank links contain the simulator's axis and cursor.
    if (tab === 'rank' && ['price', 'time'].includes(config?.axis))
      tab = 'simulate'
    if ($('drawer').open) $('drawer').close()
    currentTab = tab
    tabs.forEach((t, i) => {
      $(t).hidden = t !== tab
      document
        .querySelectorAll('.site-tabs a')
        [i].setAttribute('aria-current', t === tab ? 'page' : 'false')
    })
    const hasExplicitRoute =
      Boolean(config) ||
      (tab === 'rank' && new URLSearchParams(parsed.query).has('role'))
    const returning = tab === origin && returnY != null && !hasExplicitRoute
    if (tab === 'gallery') gallery()
    else {
      $('grid').replaceChildren()
      $('archiveGrid').replaceChildren()
      if (linked) $('groupWorks').checked = true
      linked = null
      if (returning) config = undefined
    }
    if (tab === 'rank') {
      const rankConfig = returning
        ? undefined
        : mergeRankUrlRole(config, {
            hashQuery: parsed.query,
            search: location.search,
            initialLoad: !rankingReady,
          })
      if (!rankingReady || rankConfig) {
        if (!rankingReady) cover(galleryWorks, ranked, work)
        leaderboard(ranked, links, compareRows, rankConfig)
        rankingReady = true
      }
    }
    if (tab === 'simulate') {
      if (!chart || config) {
        chart?.dispose()
        chart = board(ranked, links, compareRows, config)
      }
      chart?.resize()
    }
    if (tab === 'compare' && (!table || transfer || config)) {
      matrix(ranked, links, transfer, config, projections)
      transfer = null
      table = true
    }
    scrollTo(0, returning ? returnY : 0)
    if (tab !== 'gallery') returnY = null
  }
  $('app').hidden = false
  fallback.hidden = true
  route()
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
