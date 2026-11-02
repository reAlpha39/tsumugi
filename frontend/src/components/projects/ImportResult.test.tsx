import { render, screen } from '@testing-library/react'
import { EngineContext } from '../../context'
import type { ImportSummary } from '../../types'
import { ImportResult } from './ImportResult'

const summary = (overrides: Partial<ImportSummary> = {}): ImportSummary => ({
  kept: 1,
  moved: 0,
  new: 5,
  orphaned: 0,
  needs_unencrypted_dll: false,
  unreadable: [],
  ...overrides,
})

function renderResult(value: ImportSummary, engine = 'kirikiri') {
  return render(
    <EngineContext.Provider value={engine}>
      <ImportResult summary={value} />
    </EngineContext.Provider>,
  )
}

test('an import that could not read scripts names them, as a warning', () => {
  renderResult(summary({ unreadable: ['008_com_01', 'flow'] }))
  expect(screen.getByText('Kept 1, moved 0, new 5, orphaned 0')).toBeInTheDocument()
  expect(screen.getByText('2 scripts could not be read. Their lines are not imported:')).toBeInTheDocument()
  expect(screen.getByText('008_com_01')).toBeInTheDocument()
  expect(screen.getByText('flow')).toBeInTheDocument()
})

test('one unreadable script is counted in the singular', () => {
  renderResult(summary({ unreadable: ['flow'] }))
  expect(screen.getByText('1 script could not be read. Its lines are not imported:')).toBeInTheDocument()
})

test('an import that read every script shows no warning', () => {
  renderResult(summary())
  expect(screen.queryByText(/could not be read/)).toBeNull()
})

test('a BGI project is not told about the DLL', () => {
  renderResult(summary({ needs_unencrypted_dll: true }), 'bgi')
  expect(screen.queryByText(/version\.dll/)).toBeNull()
})

test('a Kirikiri project still gets the DLL notice', () => {
  renderResult(summary({ needs_unencrypted_dll: true }))
  expect(screen.getByText('Encrypted game: version.dll will be installed with the patch.')).toBeInTheDocument()
})
