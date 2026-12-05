import { expect, test } from 'vitest'
import type { StyleGuideHistoryItem } from '../../types'
import { canOpen, charCount, guideBlocks, historyLabel, meterLabel, toRules } from './styleGuideText'

test('guideBlocks splits at blank lines with spaces in them', () => {
  expect(guideBlocks('a\nb\n \t\n\nc\n\n\n')).toEqual(['a\nb', 'c'])
})

test('charCount counts code points', () => {
  expect(charCount('𠮷a')).toBe(2)
})

test('meterLabel groups digits', () => {
  expect(meterLabel(8926, 10500)).toBe('8,926 of 10,500 characters')
})

test('toRules adds the dash and drops blank lines', () => {
  expect(toRules('a\n\n- b\n-c')).toEqual(['- a', '- b', '- c'])
})

const version = (over: Partial<Extract<StyleGuideHistoryItem, { type: 'version' }>> = {}): StyleGuideHistoryItem => ({
  type: 'version', id: 1, event: 'accept', label: 'Added 2 rules', who: 'you', at: '2026-12-02T10:00:00', added: [], removed: [],
  current: false, restored_from_at: null, ...over,
})

test('historyLabel builds a restore label from restored_from_at', () => {
  const item = version({ event: 'restore', label: '', restored_from_at: '2026-12-02T10:00:00' })
  expect(historyLabel(item, new Date('2026-12-05'))).toBe('Restored the Dec 2 version')
})

test('historyLabel falls back to Restored an earlier version', () => {
  expect(historyLabel(version({ event: 'restore', label: '' }))).toBe('Restored an earlier version')
  expect(historyLabel(version())).toBe('Added 2 rules')
})

test('canOpen is false for a version with no changes and for a rejected item', () => {
  expect(canOpen(version())).toBe(false)
  expect(canOpen(version({ added: ['- a'] }))).toBe(true)
  expect(canOpen(version({ removed: ['- a'] }))).toBe(true)
  expect(canOpen({ type: 'rejected', proposal_id: 2, label: 'x', who: 'you', at: '2026-12-02T10:00:00', rules: ['- a'] })).toBe(false)
})
