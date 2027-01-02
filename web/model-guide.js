import { $, esc, icon, model, drawer } from './ui.js'
import {
  inRole,
  modelRole,
  normalizeRole,
  roleNames,
} from './tiers.js'

const references = [
  [
    'Anthropic',
    'https://docs.anthropic.com/en/docs/about-claude/models/overview',
  ],
  [
    'OpenAI',
    'https://help.openai.com/en/articles/20001354-choosing-a-model-in-chatgpt',
  ],
  [
    'Google',
    'https://docs.cloud.google.com/gemini/platform/models/gemini/choosing-a-model?hl=zh-cn',
  ],
  ['Kimi', 'https://www.kimi.com/en/help/new-user-guide/agentic-chat'],
  ['MiniMax', 'https://platform.minimax.io/docs/guides/text-generation'],
  ['DeepSeek', 'https://api-docs.deepseek.com/zh-cn/quick_start/pricing/'],
]

function modelEntry(m) {
  const name = esc(model(m.model))
  return `<tr class="role-entry">
    <th scope="row">${name}</th>
    <td>${
      m.plans ||
      `<details>
      <summary aria-label="${name} 未上榜原因">未上榜</summary>
      <span>${esc(m.reason)}</span>
    </details>`
    }</td>
    <td><button class="text-link" data-gallery="${esc(m.model)}" aria-label="查看 ${name} 的 ${m.works.length} 幅作品">${m.works.length} ${icon('chevron-right')}</button></td>
  </tr>`
}

export function showRoles({ models, showModel, look }, role) {
  const active = normalizeRole(role) ?? 'all'
  const groups = ['flagship', 'other']
  if (groups.includes(active))
    groups.unshift(...groups.splice(groups.indexOf(active), 1))
  drawer(
    '模型覆盖',
    `<div class="roles-guide">
    <table class="role-table">
      <thead><tr><th scope="col">模型</th><th scope="col">套餐情景</th><th scope="col">达标作品</th></tr></thead>
      ${groups
        .map((id) => {
          const items = models.filter((m) => inRole(m.model, id))
          if (!items.length) return ''
          return `<tbody>
          <tr><th scope="rowgroup" colspan="3">${roleNames[id]}　${items.filter((m) => m.plans).length} / ${items.length} 上榜</th></tr>
          ${items.map(modelEntry).join('')}
        </tbody>`
        })
        .join('')}
    </table>
    <details class="role-sources"><summary>分组依据</summary>
      <p>按各家主力旗舰系列归类（包含同系列各代，Google 含 Neon 与 Carbon；其余归入其他），排行榜分「主力榜」与「全榜」。</p>
      <div class="row">${references.map(([title, url]) => `<a href="${url}" target="_blank" rel="noopener noreferrer">${title} ↗</a>`).join('')}</div>
    </details>
    <button class="btn" id="watchPair" ${models.length < 2 ? 'hidden' : ''}>${icon('git-compare-arrows')} 作品对照</button>
  </div>`,
  )
  for (const b of $('content').querySelectorAll('[data-gallery]'))
    b.onclick = () => showModel(b.dataset.gallery)
  $('watchPair').onclick = () => look(active)
}

export function roleTag(id) {
  const role = modelRole(id)
  return `<span class="role-tag role-${role}">${roleNames[role]}</span>`
}
