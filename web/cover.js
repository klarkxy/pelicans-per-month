import { $, esc, icon, model, unique } from './ui.js'
import { previewUrl, stripPreviewUrl } from './model.js'
import { credit } from './attribution.js'
import { isPlaceholderModel } from './tiers.js'

// A site mark, independent of the submitted artwork.
export const mark = `<svg class="brand-mark" viewBox="0 0 56 52" aria-hidden="true"
  fill="none" stroke="#132e40" stroke-width="2.7" stroke-linecap="round" stroke-linejoin="round">
  <path d="M4 34C13 25 3 17 15 10L11 5Q17 3 21 8L24 3Q29 4 29 9Q36 11 36 20L32 30Q26 33 26 42Q13 52 4 34Z" fill="white"/>
  <path d="M8 31Q14 40 26 35L27 41Q16 50 4 35Z" fill="#13a995"/>
  <path d="M23 22Q26 18 30 18L47 20Q53 21 53 26Q47 43 31 39Q22 36 23 22Z" fill="#ff9837"/>
  <path d="M23 23Q27 17 32 18L47 20Q53 21 53 26L24 25" fill="#ffcf61"/>
  <path d="M28 30Q29 34 34 35" stroke="#ffdb85" stroke-width="2"/>
  <circle cx="23.2" cy="15.7" r="2.6" stroke="none" fill="#132e40"/>
</svg>`

let paused = false
const pauseListeners = new Set()
export const isPaused = () => paused
export function onPauseChange(fn) {
  pauseListeners.add(fn)
  return () => pauseListeners.delete(fn)
}
let applyPauseUi = () => {}
export function setPaused(next, { forceSync = false } = {}) {
  const value = Boolean(next)
  const changed = paused !== value
  if (!changed && !forceSync) return
  paused = value
  applyPauseUi()
  if (changed) for (const fn of [...pauseListeners]) fn(paused)
}
export function preview(
  s,
  { small = false, eager = false, anonymous = false, stillFrame = paused } = {},
) {
  const alt = small
    ? ''
    : anonymous
      ? '杂技鹈鹕作品'
      : esc(model(s.model)) + ' 的杂技鹈鹕'
  const motion = esc(previewUrl(s.sample))
  const still = esc(stripPreviewUrl(s.sample))
  return `<span class="art-frame${stillFrame ? ' still' : ''}"><img loading="${eager ? 'eager' : 'lazy'}"
    src="${stillFrame ? still : motion}" alt="${alt}"
    data-motion="${motion}" data-still="${still}" width="800" height="600"></span>`
}

// The published strip is a 3×2 contact sheet. In still mode show only its
// first 400×300 frame, without executing or rewriting any submitted SVG.
export function artworkControls(reduce) {
  paused = reduce.matches
  function update() {
    for (const img of $('app').querySelectorAll('.art-frame img')) {
      img.parentElement.classList.toggle('still', paused)
      img.src = paused ? img.dataset.still : img.dataset.motion
    }
    const title = paused ? '播放作品动画' : '暂停作品动画'
    $('playArt').innerHTML = icon(paused ? 'play' : 'pause')
    $('playArt').title = title
    $('playArt').setAttribute('aria-label', title)
    if ($('pairTime')) {
      $('pairTime').value = paused ? '0' : ''
      $('pairTime').dispatchEvent(new Event('change'))
    }
  }
  applyPauseUi = update
  $('playArt').onclick = () => setPaused(!paused)
  reduce.addEventListener('change', () =>
    setPaused(reduce.matches, { forceSync: true }),
  )
  update()
}

export function cover(works, ranked, open) {
  const latest = [...works].reverse()
  const models = unique(latest.map((w) => w.model)).filter((m) => !isPlaceholderModel(m))
  const examples = models
    .slice(0, 3)
    .map((m) => latest.find((s) => s.model === m))
  for (const w of latest) {
    if (examples.length >= 3) break
    if (!examples.includes(w)) examples.push(w)
  }
  const summary = [
    ['layers', unique(ranked.map((r) => r.plan)).length, '个套餐情景'],
    ['panels-top-left', models.length, '款模型'],
  ]
  $('cover').innerHTML = `<div class="intro">
    <h1>AI 订阅月产量榜</h1>
    <div class="overview" role="group" aria-label="全站概览">${summary
      .map(
        ([glyph, value, title]) =>
          `<span>${icon(glyph)}<b>${value}</b>${title}</span>`,
      )
      .join('')}
      <a href="#gallery">${icon('images')}<b>${works.length}</b>幅达标作品 ${icon('arrow-up-right')}</a>
      ${$('app').dataset.date ? `<span class="report-date">${icon('clock-3')}${esc($('app').dataset.date)} 更新</span>` : ''}
    </div></div>
    <div class="postcards" ${examples.length ? '' : 'hidden'}>
      ${examples
        .map(
          (s, i) =>
            `<button data-art="${i}" aria-label="查看 ${esc(model(s.model))} ${esc(s.effort)} 的作品" title="${esc(model(s.model) + ' · ' + s.effort + ' · ' + credit(s.author))}">${preview(s, { eager: true })}</button>`,
        )
        .join('')}
    </div>`
  for (const b of $('cover').querySelectorAll('[data-art]'))
    b.onclick = () => open(examples[b.dataset.art])
}
