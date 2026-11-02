import { render, screen } from '@testing-library/react'
import { ImportResult } from './ImportResult'
import type { ImportSummary } from '../../types'

const summary: ImportSummary = { kept: 1, moved: 0, new: 5, orphaned: 0, needs_unencrypted_dll: false, unreadable: [] }

test('an import that read every script says nothing about scripts it could not read', () => {
  render(<ImportResult summary={summary} />)
  expect(screen.queryByText(/could not read/)).toBeNull()
})

test('an import that skipped a script names it', () => {
  render(<ImportResult summary={{ ...summary, unreadable: ['ysbin/yst00193.ybn'] }} />)
  expect(screen.getByText(/1 script could not be read/)).toBeInTheDocument()
  expect(screen.getByText(/ysbin\/yst00193\.ybn/)).toBeInTheDocument()
})

test('a long list of skipped scripts is capped and counted', () => {
  const unreadable = Array.from({ length: 14 }, (_, i) => `ysbin/yst00${100 + i}.ybn`)
  render(<ImportResult summary={{ ...summary, unreadable }} />)
  expect(screen.getByText(/14 scripts could not be read/)).toBeInTheDocument()
  expect(screen.getByText(/yst00100\.ybn/)).toBeInTheDocument()
  expect(screen.queryByText(/yst00110\.ybn/)).toBeNull() // the eleventh name is past the cap
  expect(screen.getByText(/and 4 more/)).toBeInTheDocument()
})
