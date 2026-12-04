import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { GlossaryOut, GlossaryProposal, PendingForm } from '../../types'
import { buildGlossaryRows, filterGlossaryRows, type GlossaryFilter, type GlossarySources } from './glossaryRows'
import { GlossaryList, type GlossaryListProps } from './GlossaryList'

const entry = (id: number, source: string, target: string, kind: GlossaryOut['kind'] = 'fixed'): GlossaryOut => ({
  id, source_term: source, target_term: target, category: 'concept', notes: '', kind, forms: [], note_count: 0,
})
const proposal = (id: number, key: string, english: string, status: GlossaryProposal['status'] = 'pending'): GlossaryProposal => ({
  id, kind: 'glossary', key, status, note: null, samples: [], created_at: '2026-12-01T00:00:00Z', decided_at: null,
  payload: {
    english, category: 'concept', entry_note: '', kind: 'fixed', marker: '',
    evidence: { form_lines: 0, term_lines: 0 }, sample_line_ids: [],
  },
})
const newForm: PendingForm = {
  id: 9, entry_id: 1, source_term: '叔母さん', main_form: 'Auntie Mio', text: 'Auntie', when_note: '',
  status: 'pending', origin: 'fluency', line_id: null, reason: null, draft_note: null, created_at: '2026-12-02T00:00:00Z',
}
const sources: GlossarySources = {
  entries: [entry(1, '叔母さん', 'Auntie Mio'), entry(2, '主くん', 'Master', 'flexible'), entry(3, 'カフェ', 'cafe')],
  proposals: [proposal(5, '常連さん', 'regular'), proposal(6, '先輩', 'senior', 'rejected')],
  forms: [newForm], flags: [], audit: [],
}

function setup(over: Partial<GlossaryListProps> & { filter?: GlossaryFilter; query?: string } = {}) {
  const { filter = 'all', query = '' } = over
  const rows = filterGlossaryRows(buildGlossaryRows(sources), filter, query)
  const props: GlossaryListProps = {
    rows, liveTotal: rows.live.length, selectedId: 'p5', leavingId: null, arrivedIds: new Set(), query, filter,
    onQuery: vi.fn(), onFilter: vi.fn(), onSelect: vi.fn(), onAddTerm: vi.fn(), ...over,
  }
  render(<GlossaryList {...props} />)
  return props
}

test('groups waiting rows over live rows with their counts, pills and sublines', () => {
  setup()
  expect(screen.getByText('Waiting for you 2')).toHaveClass('text-ochre-ink')
  expect(screen.getByText('In the glossary 3')).toBeInTheDocument()
  expect(screen.queryByText(/^Rejected \d/)).not.toBeInTheDocument()
  const row = screen.getByRole('button', { name: /常連さん/ })
  expect(within(row).getByText('Proposed')).toBeInTheDocument()
  expect(within(row).getByText('regular · Reference')).toBeInTheDocument()
  expect(within(screen.getByRole('button', { name: /叔母さん.*New form/ })).getByText('Auntie · Fluency')).toBeInTheDocument()
  expect(within(screen.getByRole('button', { name: /主くん/ })).getByText('Flexible')).toBeInTheDocument()
})

test('search and chips narrow the rows; Rejected shows only rejected proposals', async () => {
  const props = setup()
  await userEvent.click(screen.getByRole('button', { name: 'Flexible' }))
  expect(props.onFilter).toHaveBeenCalledWith('flexible')
  await userEvent.type(screen.getByPlaceholderText('Search Japanese or English'), 'a')
  expect(props.onQuery).toHaveBeenCalledWith('a')
})

test('the Rejected filter lists only the Rejected group', () => {
  setup({ filter: 'rejected' })
  expect(screen.getByText('Rejected 1')).toBeInTheDocument()
  expect(screen.queryByText(/^Waiting for you/)).not.toBeInTheDocument()
  expect(screen.queryByText(/^In the glossary/)).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: /先輩/ })).toBeInTheDocument()
})

test('j and k move the selection and / focuses search; typing in search does not move', async () => {
  const props = setup()
  await userEvent.keyboard('j')
  expect(props.onSelect).toHaveBeenLastCalledWith('f9', { replace: true })
  await userEvent.keyboard('/')
  const search = screen.getByPlaceholderText('Search Japanese or English')
  expect(search).toHaveFocus()
  vi.mocked(props.onSelect).mockClear()
  await userEvent.keyboard('jk')
  expect(props.onSelect).not.toHaveBeenCalled()
  expect(props.onQuery).toHaveBeenLastCalledWith('k')
})

test('k moves back one row and stops at the first', async () => {
  const props = setup({ selectedId: 'f9' })
  await userEvent.keyboard('k')
  expect(props.onSelect).toHaveBeenLastCalledWith('p5', { replace: true })
  vi.mocked(props.onSelect).mockClear()
  cleanup()
  const again = setup({ selectedId: 'p5' })
  await userEvent.keyboard('k')
  expect(again.onSelect).not.toHaveBeenCalled()
})

test('the footer and the search placeholder read as the spec says', () => {
  setup()
  expect(screen.getByPlaceholderText('Search Japanese or English')).toBeInTheDocument()
  expect(screen.getByText('move')).toBeInTheDocument()
  expect(screen.getByText('search')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Add term' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'All' })).toHaveTextContent(/^All$/)
})

test('the footer keys are drawn in the sans font with a rule border', () => {
  setup()
  const keys = screen.getAllByText(/^[jk/]$/).filter((el) => el.tagName === 'KBD')
  expect(keys).toHaveLength(3)
  keys.forEach((k) => {
    expect(k).toHaveClass('font-sans')
    expect(k).toHaveClass('border-rule')
  })
})

test('Add term calls onAddTerm', async () => {
  const props = setup()
  await userEvent.click(screen.getByRole('button', { name: 'Add term' }))
  expect(props.onAddTerm).toHaveBeenCalled()
})

test('a leaving row and an arrived row carry the motion classes; the selected row is marked', () => {
  setup({ leavingId: 'p5', arrivedIds: new Set(['e3']), selectedId: 'e1' })
  expect(screen.getByRole('button', { name: /常連さん/ })).toHaveClass('ref-leaving')
  expect(screen.getByRole('button', { name: /カフェ/ })).toHaveClass('ref-arrived')
  expect(screen.getByRole('button', { name: /叔母さん.*Auntie Mio/ })).toHaveAttribute('aria-current', 'true')
  expect(screen.getByRole('button', { name: /カフェ/ })).not.toHaveAttribute('aria-current')
})

test('clicking a row selects it', () => {
  const props = setup()
  fireEvent.click(screen.getByRole('button', { name: /カフェ/ }))
  expect(props.onSelect).toHaveBeenCalledWith('e3')
})

test('j and k leave the selection alone while a dialog is open', async () => {
  const props = setup()
  const dialog = document.createElement('div')
  dialog.setAttribute('role', 'alertdialog')
  document.body.appendChild(dialog)
  await userEvent.keyboard('j')
  expect(props.onSelect).not.toHaveBeenCalled()
  dialog.remove()
  await userEvent.keyboard('j')
  expect(props.onSelect).toHaveBeenCalled()
})
