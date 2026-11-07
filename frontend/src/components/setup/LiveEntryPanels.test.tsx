import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import type { LiveGlossary } from '../../types'
import { LiveEntryPanels } from './LiveEntryPanels'

const proposed = {
  key: '秤事',
  english: 'Hakarigoto',
  category: 'concept' as const,
  entry_note: 'A rite.',
  kind: 'fixed' as const,
  marker: '' as const,
  evidence: { form_lines: 1, term_lines: 1 },
  sample_line_ids: [],
}
const live: LiveGlossary = {
  state: 'edited',
  entry: {
    id: 3,
    source_term: '秤事',
    target_term: 'Weighing',
    category: 'concept',
    notes: 'A rite.',
    kind: 'flexible',
    forms: [
      { text: 'Weighing', when_note: 'in rites', status: 'listed', origin: 'owner' },
      { text: 'Scales', when_note: 'literal', status: 'pending', origin: 'fluency' },
    ],
  },
}

const view = () =>
  render(
    <MemoryRouter>
      <LiveEntryPanels slug="x" proposed={proposed} live={live} />
    </MemoryRouter>,
  )

describe('LiveEntryPanels', () => {
  it('shows the proposal and the live entry side by side, marking what changed', () => {
    const { container } = view()
    expect(screen.getByRole('heading', { name: 'Proposed by the Scan' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'In the glossary now' })).toBeInTheDocument()
    expect(container.querySelectorAll('s')).toHaveLength(0)
    // Each changed field shows the History diff: the proposed value removed, the live value added.
    const changes = screen.getAllByRole('group', { name: 'Changes' })
    expect(changes).toHaveLength(2)
    const rowsOf = (group: HTMLElement) =>
      [...group.querySelectorAll('[data-kind]')].map((el) => [el.getAttribute('data-kind'), el.textContent])
    expect(rowsOf(changes[0])).toEqual([['del', '−Hakarigoto'], ['add', '+Weighing']])
    expect(rowsOf(changes[1])).toEqual([['del', '−fixed'], ['add', '+flexible']])
  })

  it('lists the live forms with their when-notes and tags an owner form', () => {
    view()
    const panel = screen.getByRole('region', { name: 'In the glossary now' })
    expect(within(panel).getByText('in rites')).toBeInTheDocument()
    expect(within(panel).getByText('literal')).toBeInTheDocument()
    expect(within(panel).getAllByText('added by you')).toHaveLength(1)
  })

  it('links to the Glossary settings', () => {
    view()
    expect(screen.getByRole('link', { name: 'Open in Glossary' })).toHaveAttribute('href', '/p/x/settings/glossary')
  })
})
