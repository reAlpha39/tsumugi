import { expect, test } from 'vitest'
import { charCount, guideBlocks, meterLabel, toRules } from './styleGuideText'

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
