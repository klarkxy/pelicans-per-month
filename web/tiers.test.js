import test from 'node:test'
import assert from 'node:assert/strict'
import {
  boardRoleNames,
  boardRoleOptions,
  inRole,
  modelRole,
  normalizeRole,
  resolveBoardRole,
  resolveRole,
  roleName,
  roleNames,
  roleOptions,
} from './tiers.js'

const LIVE_FLAGSHIP = [
  'claude-opus-5.5',
  'claude-opus-5.6',
  'gemini-4-carbon',
  'gemini-4-neon',
  'glm-5.3',
  'gpt-6.3-astra',
  'grok-4.6',
  'grok-4.7',
  'hy4',
  'kimi-k3.1-pro',
  'minimax-m4',
]

const LIVE_OTHER = [
  'claude-sonnet-5.5',
  'claude-sonnet-5.6',
  'deepseek-v4.1-flash',
  'gemini-4-helium',
  'gemini-4-hydrogen',
  'glm-5.3-flash',
  'gpt-5.6-luna',
  'gpt-6-luna',
  'gpt-6.2-sol',
  'hy4-flash',
  'kimi-k3.2-flash',
  'minimax-m3.1-flash',
  'muse-ember-1.1',
  'subq-savant-1.5',
]

test('all 25 live models classify cleanly into flagship (主力) or other (其他)', () => {
  assert.equal(LIVE_FLAGSHIP.length + LIVE_OTHER.length, 25)
  for (const id of LIVE_FLAGSHIP) {
    assert.equal(modelRole(id), 'flagship', `${id} should be flagship`)
    assert.equal(roleName(id), '主力')
  }
  for (const id of LIVE_OTHER) {
    assert.equal(modelRole(id), 'other', `${id} should be other`)
    assert.equal(roleName(id), '其他')
  }
})

test('flagship series per vendor: explicit entries and regex fallback classify reliably', () => {
  for (const id of [
    'claude-opus-5',
    'claude-opus-4.8',
    'glm-5.4',
    'deepseek-v4-pro',
    'qwen4-max',
    'step-5',
    'mimo-v2.6-pro',
  ]) {
    assert.equal(modelRole(id), 'flagship', `${id} explicit flagship`)
  }
  for (const id of [
    'claude-sonnet-5',
    'claude-fable-5.2',
    'claude-fable-5.1',
    'claude-fable-5',
    'claude-haiku-5.5',
    'qwen3.8-flash',
    'mimo-v2.6-flash',
  ]) {
    assert.equal(modelRole(id), 'other', `${id} explicit other`)
  }

  // Fallback patterns: flagship series per vendor (Google includes Neon and Carbon)
  for (const id of [
    'claude-opus-6',
    'claude-opus-6.0',
    'gpt-7-astra',
    'gpt-7.1-astra-preview',
    'gemini-5-neon',
    'gemini-4.5-neon-preview',
    'gemini-5-carbon',
    'gemini-4.5-carbon-preview',
    'grok-5',
    'grok-5.1',
    'glm-5.5',
    'kimi-k4-pro',
    'minimax-m5',
    'minimax-m4.5',
    'hy5',
    'hy4.5',
    'deepseek-v5',
    'deepseek-v4.2-pro',
    'qwen5-max',
    'qwen4.5-max',
    'step-6',
    'step-5.5',
    'mimo-v3-pro',
  ]) {
    assert.equal(modelRole(id), 'flagship', `${id} fallback flagship`)
  }

  // Fallback patterns: secondary series, lightweight/fast, and hybrids beat flagship
  for (const id of [
    'claude-opus-6-mini',
    'claude-opus-mini',
    'claude-sonnet-6',
    'claude-fable-6.1',
    'claude-haiku-6.0',
    'gpt-7-sol',
    'gpt-7-luna',
    'gpt-7-astra-mini',
    'gemini-5-carbon-flash',
    'gemini-5-helium',
    'gemini-5-hydrogen',
    'gemini-5-neon-flash',
    'grok-4.7-fast',
    'glm-5.5-flash',
    'glm-5.5-air',
    'kimi-k4-pro-mini',
    'minimax-m4-flash',
    'hy5-lite',
    'deepseek-v5-mini',
    'qwen5-max-lite',
    'step-5-mini',
    'mimo-v3-pro-air',
    'edge-nano-1',
    'coder-fast-2',
  ]) {
    assert.equal(modelRole(id), 'other', `${id} fallback other`)
  }

  // Unseen / niche / malformed / empty identifiers default to other
  for (const id of [
    'future-pro',
    'proton-1',
    'maximize-2',
    'fastidious-3',
    'mystery-v1',
    'gpt-.-astra',
    '',
    null,
    undefined,
  ]) {
    assert.equal(modelRole(id), 'other', `${id} should fall back to other`)
  }

  // Case-insensitive lookup with whitespace trimming
  assert.equal(modelRole('Claude-Opus-5.6'), 'flagship')
  assert.equal(modelRole('  MUSE-EMBER-1.1  '), 'other')
})

test('normalizeRole, resolveRole, and resolveBoardRole handle legacy aliases and two-board defaults', () => {
  const mixed = ['claude-opus-5.6', 'gpt-6-luna']
  const otherOnly = ['gpt-6-luna', 'mystery-v1']

  // normalizeRole
  assert.equal(normalizeRole('main'), 'flagship')
  assert.equal(normalizeRole('flagship'), 'flagship')
  assert.equal(normalizeRole('all'), 'all')
  assert.equal(normalizeRole('other'), 'other')
  assert.equal(normalizeRole('fast'), 'other')
  assert.equal(normalizeRole('unknown'), 'other')
  assert.equal(normalizeRole('invalid'), null)
  assert.equal(normalizeRole(undefined), null)
  assert.equal(normalizeRole(''), null)

  // inRole
  assert.equal(inRole('claude-opus-5.6', 'main'), true)
  assert.equal(inRole('gpt-6-luna', 'main'), false)
  assert.equal(inRole('gpt-6-luna', 'fast'), true)
  assert.equal(inRole('mystery-v1', 'unknown'), true)
  assert.equal(inRole('gpt-6-luna', 'other'), true)
  assert.equal(inRole('claude-opus-5.6', 'other'), false)
  assert.equal(inRole('gpt-6-luna', 'all'), true)

  // Non-leaderboard resolveRole defaults to 'all'
  assert.equal(resolveRole(mixed), 'all')
  assert.equal(resolveRole(mixed, undefined), 'all')
  assert.equal(resolveRole(mixed, 'made-up'), 'all')
  assert.equal(resolveRole(mixed, 'main'), 'flagship')
  assert.equal(resolveRole(mixed, 'flagship'), 'flagship')
  assert.equal(resolveRole(mixed, 'other'), 'other')
  assert.equal(resolveRole(mixed, 'fast'), 'other')
  assert.equal(resolveRole(mixed, 'unknown'), 'other')
  assert.equal(resolveRole(mixed, 'all'), 'all')

  // Leaderboard resolveBoardRole defaults to 'flagship' when present, else 'all'
  assert.equal(resolveBoardRole(mixed), 'flagship')
  assert.equal(resolveBoardRole(mixed, undefined), 'flagship')
  assert.equal(resolveBoardRole(mixed, null), 'flagship')
  assert.equal(resolveBoardRole(mixed, ''), 'flagship')
  assert.equal(resolveBoardRole(mixed, 'flagship'), 'flagship')
  assert.equal(resolveBoardRole(mixed, 'main'), 'flagship')
  assert.equal(resolveBoardRole(mixed, 'all'), 'all')
  assert.equal(resolveBoardRole(mixed, 'other'), 'all')
  assert.equal(resolveBoardRole(mixed, 'fast'), 'all')
  assert.equal(resolveBoardRole(mixed, 'unknown'), 'all')
  assert.equal(resolveBoardRole(mixed, 'made-up'), 'all')

  // Zero flagship rows -> always 'all'
  assert.equal(resolveBoardRole(otherOnly), 'all')
  assert.equal(resolveBoardRole(otherOnly, 'flagship'), 'all')
  assert.equal(resolveBoardRole(otherOnly, 'main'), 'all')
  assert.equal(resolveBoardRole([], undefined), 'all')

  // Role labels and option builders
  assert.deepEqual(roleNames, {
    all: '全部',
    flagship: '主力',
    other: '其他',
  })
  assert.deepEqual(boardRoleNames, {
    flagship: '主力榜',
    all: '全榜',
  })
  assert.deepEqual(
    roleOptions(['gpt-6-luna', 'gemini-4-neon', 'mystery-v1']),
    [
      ['all', '全部'],
      ['flagship', '主力'],
      ['other', '其他'],
    ],
  )
  assert.deepEqual(roleOptions(['gemini-4-neon'], '全部模型'), [
    ['all', '全部模型'],
    ['flagship', '主力'],
  ])
  assert.deepEqual(boardRoleOptions(['gpt-6-luna', 'gemini-4-neon']), [
    ['flagship', '主力榜'],
    ['all', '全榜'],
  ])
  assert.deepEqual(boardRoleOptions(['gemini-4-neon']), [
    ['flagship', '主力榜'],
    ['all', '全榜'],
  ])
  assert.deepEqual(boardRoleOptions(['gpt-6-luna', 'mystery-v1']), [
    ['all', '全榜'],
  ])
  assert.deepEqual(boardRoleOptions([]), [['all', '全榜']])
})
