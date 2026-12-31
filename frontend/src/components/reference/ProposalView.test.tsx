import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import type { GlossaryProposal, LinesPage } from '../../types'
import { entry } from './entryFixtures'
import { judgeSuggestion, ProposalView, type ProposalViewProps } from './ProposalView'

const proposal = (over: Partial<GlossaryProposal> = {}, payload: Partial<GlossaryProposal['payload']> = {}): GlossaryProposal => ({
  id: 301, kind: 'glossary', key: '主人', status: 'pending', note: 'The maids call the owner this.', samples: [],
  created_at: '2026-12-01T00:00:00Z', decided_at: null,
  payload: {
    english: 'master', category: 'concept', entry_note: 'Servant register', kind: 'fixed', marker: '',
    evidence: { form_lines: 3, term_lines: 5 }, sample_line_ids: [], ...payload,
  },
  ...over,
})
const flagged = (judged: NonNullable<GlossaryProposal['payload']['judged']>) =>
  proposal({ status: 'flagged' }, { judged })

beforeEach(() => {
  vi.restoreAllMocks()
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] } as unknown as LinesPage)
})

function show(p: GlossaryProposal, over: Partial<ProposalViewProps> = {}) {
  const props: ProposalViewProps = {
    slug: 's', proposal: p, against: null, busy: false,
    onAccept: vi.fn(), onReject: vi.fn(), onRestore: vi.fn(), onOpenEntry: vi.fn(), onDirtyChange: vi.fn(), ...over,
  }
  render(<MemoryRouter><ProposalView {...props} /></MemoryRouter>)
  return props
}

test('a pending proposal shows its band with Accept, Edit then accept and Reject, then the reason and lines', async () => {
  show(proposal())
  expect(screen.getByText('Japanese').nextSibling).toHaveTextContent('主人')
  expect(screen.getByText('English').nextSibling).toHaveTextContent('master')
  expect(screen.getByText('concept')).toBeInTheDocument()
  expect(screen.getByText('fixed')).toBeInTheDocument()
  for (const name of ['Accept', 'Edit, then accept', 'Reject']) expect(screen.getByRole('button', { name })).toBeInTheDocument()
  expect(screen.queryByText('Flagged by the judge')).not.toBeInTheDocument()
  expect(screen.getByText('Why Reference proposed it.')).toBeInTheDocument()
  expect(screen.getByText('The maids call the owner this.')).toBeInTheDocument()
  await vi.waitFor(() => expect(api.getLines).toHaveBeenCalledWith('s', expect.objectContaining({ source: '主人' })))
})

test('a flagged proposal shows the judge reason, the clashing entry with Open entry, and Accept suggestion first', async () => {
  const against = entry({ id: 12, source_term: '主人公', target_term: 'protagonist' })
  const props = show(
    flagged({ verdict: 'flag', reason: 'Clashes with the protagonist.', gate: 'A longer term exists.', suggest: { english: 'owner', entry_note: 'Used by maids' } }),
    { against },
  )
  expect(screen.getByText('Flagged by the judge')).toBeInTheDocument()
  expect(screen.getByText('A longer term exists.')).toBeInTheDocument()
  expect(screen.getByText('Clashes with the protagonist.')).toBeInTheDocument()
  const already = screen.getByText('Already in the glossary').parentElement as HTMLElement
  expect(already).toHaveTextContent('主人公')
  expect(already).toHaveTextContent('protagonist')
  await userEvent.click(within(already).getByRole('button', { name: 'Open entry' }))
  expect(props.onOpenEntry).toHaveBeenCalledWith(12)
  const sugg = screen.getByText('The judge suggests').parentElement as HTMLElement
  expect(sugg).toHaveTextContent('owner')
  expect(sugg).toHaveTextContent('Used by maids')
  const names = screen.getAllByRole('button').map((b) => b.textContent)
  expect(names.slice(0, 4)).toEqual(['Open entry', 'Accept suggestion', 'Accept as proposed', 'Edit, then accept'])
  await userEvent.click(screen.getByRole('button', { name: 'Accept suggestion' }))
  expect(props.onAccept).toHaveBeenCalledWith({ english: 'owner', entry_note: 'Used by maids' })
  await userEvent.click(screen.getByRole('button', { name: 'Accept as proposed' }))
  expect(props.onAccept).toHaveBeenLastCalledWith()
})

test('a flagged proposal with no overlapping entry and no suggestion shows neither box and a primary Accept', () => {
  show(flagged({ verdict: 'flag', reason: 'Unsure.' }))
  expect(screen.queryByText('Already in the glossary')).not.toBeInTheDocument()
  expect(screen.queryByText('The judge suggests')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Accept suggestion' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Accept as proposed' })).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Accept' }).className).toContain('bg-indigo-solid')
})

test('a rejected proposal offers only Restore', async () => {
  const props = show(proposal({ status: 'rejected' }))
  expect(screen.getAllByRole('button').map((b) => b.textContent)).toEqual(['Restore'])
  await userEvent.click(screen.getByRole('button', { name: 'Restore' }))
  expect(props.onRestore).toHaveBeenCalled()
})

test('Edit, then accept sends the edited fields and reports dirty', async () => {
  const props = show(proposal())
  await userEvent.click(screen.getByRole('button', { name: 'Edit, then accept' }))
  expect(screen.queryByRole('button', { name: 'Reject' })).not.toBeInTheDocument()
  expect(props.onDirtyChange).not.toHaveBeenLastCalledWith(true)
  const english = screen.getByLabelText('English')
  await userEvent.clear(english)
  await userEvent.type(english, 'the master')
  expect(props.onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(props.onAccept).toHaveBeenCalledWith(expect.objectContaining({ english: 'the master' }))
})

test('Cancel closes the edit and clears dirty', async () => {
  const props = show(proposal())
  await userEvent.click(screen.getByRole('button', { name: 'Edit, then accept' }))
  await userEvent.type(screen.getByLabelText('English'), 'x')
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(props.onDirtyChange).toHaveBeenLastCalledWith(false)
  expect(screen.getByRole('button', { name: 'Reject' })).toBeInTheDocument()
})

test('buttons are disabled while busy', () => {
  show(proposal(), { busy: true })
  expect(screen.getByRole('button', { name: 'Accept' })).toBeDisabled()
})

test('judgeSuggestion reads suggest, else an older judged.english that differs', () => {
  expect(judgeSuggestion(flagged({ verdict: 'flag', reason: '', suggest: { kind: 'flexible' } }))).toEqual({ kind: 'flexible' })
  expect(judgeSuggestion(flagged({ verdict: 'flag', reason: '', english: 'owner' }))).toEqual({ english: 'owner' })
  expect(judgeSuggestion(flagged({ verdict: 'flag', reason: '', english: 'master' }))).toBeNull()
  expect(judgeSuggestion(proposal())).toBeNull()
})

test('the fields being edited wait while the Accept is out', async () => {
  const view = (busy: boolean) => (
    <MemoryRouter>
      <ProposalView slug="s" proposal={proposal()} against={null} busy={busy} onAccept={vi.fn()} onReject={vi.fn()} onRestore={vi.fn()} onOpenEntry={vi.fn()} onDirtyChange={vi.fn()} />
    </MemoryRouter>
  )
  const { rerender } = render(view(false))
  await userEvent.click(screen.getByRole('button', { name: 'Edit, then accept' }))
  const fields = () => screen.getAllByRole('textbox')
  fields().forEach((field) => expect(field).toBeEnabled())
  rerender(view(true))
  fields().forEach((field) => expect(field).toBeDisabled())
})
