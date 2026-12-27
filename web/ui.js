import { animate } from 'motion/mini'
import {
  createIcons,
  ChevronLeft,
  ChevronRight,
  ArrowUpRight,
  ChartNoAxesCombined,
  Grid2x2,
  Images,
  Plus,
  Share2,
  RotateCcw,
  Pause,
  Play,
  SlidersHorizontal,
  X,
  Copy,
  Trash2,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  ArrowDown,
  Save,
  Eye,
  EyeOff,
  Settings2,
} from 'lucide'

export const $ = (id) => document.getElementById(id)
export const icons = () =>
  createIcons({
    icons: {
      ChevronLeft,
      ChevronRight,
      ArrowUpRight,
      ChartNoAxesCombined,
      Grid2x2,
      Images,
      Plus,
      Share2,
      RotateCcw,
      Pause,
      Play,
      SlidersHorizontal,
      X,
      Copy,
      Trash2,
      ArrowLeft,
      ArrowRight,
      ArrowUp,
      ArrowDown,
      Save,
      Eye,
      EyeOff,
      Settings2,
    },
  })
export const icon = (name) => '<i data-lucide="' + name + '"></i>'
export const esc = (v) =>
  String(v)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;')
export const unique = (a) => [...new Set(a)]
export const fmt = (n) =>
  n.toLocaleString('en-US', { maximumFractionDigits: 3 })
export const usd = (c) => '$' + (c / 100).toFixed(2).replace(/\.00$/, '')
export const model = (m) =>
  m
    .replace(/^gemini-4-/, 'Gemini 4 ')
    .replaceAll('-', ' ')
    .replace(/\b[a-z]/g, (x) => x.toUpperCase())
export const label = (r) =>
  r.plan_name + ' · ' + model(r.group[0]) + ' · ' + r.group[1]
export const opts = (arr, current) =>
  arr
    .map((x) => {
      const [v, t] = Array.isArray(x) ? x : [x, x]
      return (
        '<option value="' +
        esc(v) +
        '" ' +
        (current === v ? 'selected' : '') +
        '>' +
        esc(t) +
        '</option>'
      )
    })
    .join('')
export const reduce = matchMedia('(prefers-reduced-motion: reduce)')
export function enter(node, x = 0) {
  if (!reduce.matches)
    animate(
      node,
      {
        opacity: [0, 1],
        transform: [
          'translate(' + x + 'px,' + (x ? 0 : 7) + 'px)',
          'translate(0,0)',
        ],
      },
      { duration: 0.3, ease: 'easeOut' },
    )
}
export function drawer(title, body) {
  $('content').innerHTML = '<h2>' + esc(title) + '</h2>' + body
  icons()
  if (!$('drawer').open) $('drawer').showModal()
  $('drawer').scrollTop = 0
  enter($('content'), 20)
}
export function toast(text) {
  $('status').textContent = text
  clearTimeout(toast.timer)
  toast.timer = setTimeout(() => ($('status').textContent = ''), 2500)
}
export async function share(tab, data) {
  const url = new URL(location.href)
  url.hash = tab + '=' + encodeURIComponent(JSON.stringify(data))
  try {
    await navigator.clipboard.writeText(url.href)
    toast('分享链接已复制')
  } catch {
    prompt('复制分享链接', url.href)
  }
}
