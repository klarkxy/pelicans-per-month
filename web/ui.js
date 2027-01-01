import { animate } from 'motion/mini'
import {
  createElement,
  ChevronDown,
  Mail,
  Github,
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
  Trophy,
  CalendarDays,
  BadgeDollarSign,
  Timer,
  Search,
  GitCompareArrows,
  Check,
  CircleHelp,
  Layers,
  PanelsTopLeft,
  Info,
  Clock3,
} from 'lucide'

export const $ = (id) => document.getElementById(id)
const glyphs = {
  ChevronDown,
  Mail,
  Github,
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
  Trophy,
  CalendarDays,
  BadgeDollarSign,
  Timer,
  Search,
  GitCompareArrows,
  Check,
  CircleHelp,
  Layers,
  PanelsTopLeft,
  Info,
  Clock3,
}
// A matrix can repeat the same few controls hundreds of times.
const iconCache = new Map()
export function icon(name) {
  if (!iconCache.has(name)) {
    const id = name.replace(/(^|-)(\w)/g, (_, sep, letter) =>
      letter.toUpperCase(),
    )
    const svg = createElement(glyphs[id], {
      'aria-hidden': 'true',
      class: 'lucide lucide-' + name,
    })
    iconCache.set(name, svg.outerHTML)
  }
  return iconCache.get(name)
}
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
export const model = (m) => {
  if (m.includes(':')) return m
  return m
    .replaceAll('-', ' ')
    .replace(/\b[a-z]/g, (x) => x.toUpperCase())
    .replace(/^Gpt\b/, 'GPT')
    .replace(/^Glm\b/, 'GLM')
    .replace(/^Hy4\b/, 'HY4')
    .replace(/^Subq\b/, 'SubQ')
    .replace(/^Deepseek\b/, 'DeepSeek')
    .replace(/^Minimax\b/, 'MiniMax')
}
export const quantity = (r, id) =>
  id === 'ppm' ? fmt(r.ppm) : r[id].toFixed(3)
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
let drawerCleanup = null
export function onDrawerCleanup(fn) {
  runDrawerCleanup()
  drawerCleanup = typeof fn === 'function' ? fn : null
}
export function runDrawerCleanup() {
  if (!drawerCleanup) return
  const fn = drawerCleanup
  drawerCleanup = null
  fn()
}
export function drawer(title, body) {
  runDrawerCleanup()
  $('drawerTitle').textContent = title
  $('content').innerHTML = body
  if (!$('drawer').open) $('drawer').showModal()
  else $('close').focus({ preventScroll: true })
  $('content').scrollTop = 0
  enter($('content'), 20)
}
export function toast(text) {
  $('status').textContent = text
  clearTimeout(toast.timer)
  toast.timer = setTimeout(() => ($('status').textContent = ''), 2500)
}
export async function share(tab, data) {
  const url = new URL(location.href)
  url.searchParams.delete('role')
  url.hash = tab + '=' + encodeURIComponent(JSON.stringify(data))
  if (url.hash.length >= 100000)
    return toast('链接过长，请减少自定义行列或保存到本机')
  try {
    await navigator.clipboard.writeText(url.href)
    toast('分享链接已复制')
  } catch {
    prompt('复制分享链接', url.href)
  }
}
