import { List } from 'lucide-react'
import { describe, expect, test } from 'vitest'
import { currentMark, readFlag, sumOf, type NavItem } from './navItems'

const item = (over: Partial<NavItem> = {}): NavItem => ({ to: '/a', label: 'A', icon: List, ...over })
const group = (isActive: boolean, isPageActive: boolean) => item({ isActive, pages: [item({ isActive: isPageActive })] })

describe('currentMark', () => {
  test.each([
    ['open itself, pages shown', group(true, false), true, 'page'],
    ['open itself, pages not shown', group(true, false), false, 'page'],
    ['a page open and shown', group(false, true), true, undefined],
    ['a page open and not shown', group(false, true), false, 'true'],
    ['nothing of it open', group(false, false), false, undefined],
    ['no pages, open', item({ isActive: true }), false, 'page'],
    ['no pages, the path decides', item(), false, undefined],
  ])('%s', (_, given, arePagesShown, expected) => {
    expect(currentMark(given, arePagesShown)).toBe(expected)
  })
})

test('sumOf adds the counts and takes a missing one as none', () => {
  expect(sumOf([item({ count: 4 }), item(), item({ count: 7 })])).toBe(11)
})

test('readFlag is false for a stored value other than "true"', () => {
  localStorage.setItem('flag', 'false')
  expect(readFlag('flag')).toBe(false)
  localStorage.removeItem('flag')
})
