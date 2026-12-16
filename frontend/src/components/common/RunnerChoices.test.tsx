import { render, screen, within } from '@testing-library/react'
import { RunnerOptions, RunnerTypeTag } from './RunnerChoices'
import { runnerTypeOf, type RunnerChoice } from './runnerType'

function renderSelect(runners: RunnerChoice[]): HTMLElement {
  render(
    <select aria-label="R">
      <RunnerOptions runners={runners} />
    </select>,
  )
  return screen.getByLabelText('R')
}

function groups(select: HTMLElement): [string, (string | null)[]][] {
  return [...select.querySelectorAll('optgroup')].map((g) => [
    g.label,
    [...g.querySelectorAll('option')].map((o) => o.textContent),
  ])
}

const list: RunnerChoice[] = [
  { name: 'z-api', type: 'api' },
  { name: 'b-agy', type: 'agy' },
  { name: 'a-api', type: 'api' },
  { name: 'a-agy', type: 'agy' },
]

describe('RunnerOptions', () => {
  test('groups agy runners first, then API runners, each by name', () => {
    const select = renderSelect(list)
    expect(groups(select)).toEqual([
      ['AGY', ['a-agy', 'b-agy']],
      ['API', ['a-api', 'z-api']],
    ])
  })

  test('puts codex runners in their own group between AGY and API', () => {
    const select = renderSelect([...list, { name: 'c', type: 'codex' }])
    expect(groups(select).map(([label]) => label)).toEqual(['AGY', 'CODEX', 'API'])
  })

  test('leaves out a group with no runner', () => {
    const select = renderSelect(list.filter((r) => r.type === 'api'))
    expect(groups(select)).toEqual([['API', ['a-api', 'z-api']]])
  })

  test('keeps a disabled runner and its label inside its group', () => {
    const select = renderSelect([
      { name: 'b', type: 'api', disabled: true, label: 'b (batch)' },
    ])
    const option = within(select).getByRole('option', { name: 'b (batch)' })
    expect(option).toBeDisabled()
    expect(option).toHaveAttribute('value', 'b')
    expect(groups(select)).toEqual([['API', ['b (batch)']]])
  })
})

describe('runnerTypeOf', () => {
  test('finds the type, or null', () => {
    expect(runnerTypeOf(list, 'a-agy')).toBe('agy')
    expect(runnerTypeOf(list, 'gone')).toBeNull()
    expect(runnerTypeOf(list, '')).toBeNull()
    expect(runnerTypeOf(list, null)).toBeNull()
  })
})

describe('RunnerTypeTag', () => {
  test('shows the type with its id', () => {
    render(<RunnerTypeTag id="t" type="api" />)
    expect(screen.getByText('API')).toHaveAttribute('id', 't')
    expect(screen.getByText('API')).toHaveAttribute('aria-hidden', 'true')
  })

  test('reads CODEX for a codex runner', () => {
    render(<RunnerTypeTag id="t" type="codex" />)
    expect(screen.getByText('CODEX')).toBeInTheDocument()
  })

  test('dims with a disabled select', () => {
    render(<RunnerTypeTag id="t" type="agy" disabled />)
    expect(screen.getByText('AGY')).toHaveClass('opacity-50')
  })
})
