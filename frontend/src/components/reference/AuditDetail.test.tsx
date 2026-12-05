import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import { auditProposal } from '../../test/factories'
import type { AuditGroup, AuditProposal, AuditPayload, LinesPage } from '../../types'
import { AuditDetail } from './AuditDetail'
import { waitingReason } from './auditRows'

const group = (spelling: string, line_ids: number[]): AuditGroup => ({ spelling, spellings: [spelling], count: line_ids.length, line_ids })
const withPayload = (over: Partial<AuditPayload>, top: Partial<AuditProposal> = {}): AuditProposal => {
  const base = auditProposal(1)
  return { ...base, ...top, payload: { ...base.payload, ...over } }
}
interface Handlers { onAccept?: (e: unknown) => void; onReject?: () => void; onRollback?: () => void; onRestore?: () => void }
function show(item: AuditProposal, h: Handlers = {}, extra: { busy?: boolean; error?: string | null } = {}) {
  const fns = { onAccept: vi.fn(), onReject: vi.fn(), onRollback: vi.fn(), onRestore: vi.fn(), ...h }
  render(
    <MemoryRouter>
      <AuditDetail slug="s" item={item} busy={extra.busy ?? false} error={extra.error ?? null} {...fns} />
    </MemoryRouter>,
  )
  return fns
}
beforeEach(() => {
  vi.restoreAllMocks()
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] } as unknown as LinesPage)
})

const four = [group('A', [1]), group('B', [2]), group('C', [3]), group('D', [4]), group('E', [5])]
const main = () => screen.getByRole('button', { name: /^(Use as fixed|Keep as flexible)$/ })

test('a waiting term shows the strip with Not found only when some lines lack a rendering', () => {
  const { unmount } = render(
    <MemoryRouter>
      <AuditDetail slug="s" item={auditProposal(1)} busy={false} error={null} onAccept={vi.fn()} onReject={vi.fn()} onRollback={vi.fn()} onRestore={vi.fn()} />
    </MemoryRouter>,
  )
  expect(screen.getByText('Lines')).toBeInTheDocument()
  expect(screen.getByText('Renderings', { selector: 'dt' })).toBeInTheDocument()
  expect(screen.queryByText('Not found', { selector: 'dt' })).not.toBeInTheDocument()
  unmount()
  show(withPayload({ not_found: [8, 9] }))
  expect(screen.getByText('Not found', { selector: 'dt' })).toBeInTheDocument()
  expect(screen.getByText('2 lines', { selector: 'dd' })).toBeInTheDocument()
})

test('waitingReason follows the order: rolled back, left out, short forms, then the decision', () => {
  const p = (over: Partial<AuditPayload>) => withPayload(over)
  expect(waitingReason(p({ rolled_back: true, not_found: [1], decision: 'majority' }))).toBe('Rolled back. The audit will not ask about it again.')
  expect(waitingReason(p({ not_found: [1], short_forms: ['x'], decision: 'majority' }))).toBe('Some lines leave the term out.')
  expect(waitingReason(p({ not_found: [1], decision: 'consistent' }))).toBe('Some lines leave the term out.')
  expect(waitingReason(p({ short_forms: ['x'], decision: 'majority' }))).toBe('The other renderings are shorter forms of the main one.')
  expect(waitingReason(p({ decision: 'no_majority' }))).toBe('No rendering has a clear majority.')
  expect(waitingReason(p({ decision: 'not_found' }))).toBe('Too many lines leave it out or render it another way.')
  expect(waitingReason(p({ decision: 'majority' }))).toBe('Most lines agree, but the run did not settle it.')
  expect(waitingReason(p({ decision: 'consistent' }))).toBe('Every line agrees, but the run stopped before accepting it.')
})

test('the button reads Use as fixed at 0 and 1 ticks, Keep as flexible at 2 to 4, and is disabled at 0 and past 4 with At most 4.', async () => {
  show(withPayload({ groups: four }))
  expect(main()).toHaveTextContent('Use as fixed')
  expect(main()).toBeDisabled()
  await userEvent.click(screen.getByRole('checkbox', { name: 'A' }))
  expect(main()).toHaveTextContent('Use as fixed')
  expect(main()).toBeEnabled()
  await userEvent.click(screen.getByRole('checkbox', { name: 'B' }))
  expect(main()).toHaveTextContent('Keep as flexible')
  expect(main()).toBeEnabled()
  await userEvent.click(screen.getByRole('checkbox', { name: 'C' }))
  await userEvent.click(screen.getByRole('checkbox', { name: 'D' }))
  expect(main()).toBeEnabled()
  expect(screen.queryByText('At most 4.')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('checkbox', { name: 'E' }))
  expect(main()).toHaveTextContent('Keep as flexible')
  expect(main()).toBeDisabled()
  expect(screen.getByText('At most 4.')).toBeInTheDocument()
})

test('one tick sends fixed; three ticks send flexible with the first ticked in list order as english', async () => {
  const onAccept = vi.fn()
  show(withPayload({ groups: four }), { onAccept })
  await userEvent.click(screen.getByRole('checkbox', { name: 'C' }))
  await userEvent.click(main())
  expect(onAccept).toHaveBeenLastCalledWith({ english: 'C', kind: 'fixed' })
  await userEvent.click(screen.getByRole('checkbox', { name: 'C' }))
  await userEvent.click(screen.getByRole('checkbox', { name: 'D' }))
  await userEvent.click(screen.getByRole('checkbox', { name: 'A' }))
  await userEvent.click(screen.getByRole('checkbox', { name: 'B' }))
  await userEvent.click(screen.getByRole('checkbox', { name: 'D' }))
  await userEvent.click(screen.getByRole('checkbox', { name: 'C' }))
  await userEvent.click(main())
  expect(onAccept).toHaveBeenLastCalledWith({ english: 'A', kind: 'flexible', forms: ['B', 'C'] })
})

test('Not a term calls onReject', async () => {
  const onReject = vi.fn()
  show(auditProposal(1), { onReject })
  await userEvent.click(screen.getByRole('button', { name: 'Not a term' }))
  expect(onReject).toHaveBeenCalledTimes(1)
})

test('a flagged term shows the crimson band with Flagged by the judge and the gate, else the reason', () => {
  const judged = { verdict: 'flag', reason: 'Two people share it', gate: 'Gate says no' }
  const { unmount } = render(
    <MemoryRouter>
      <AuditDetail slug="s" item={withPayload({ judged }, { status: 'flagged' })} busy={false} error={null} onAccept={vi.fn()} onReject={vi.fn()} onRollback={vi.fn()} onRestore={vi.fn()} />
    </MemoryRouter>,
  )
  const flagged = screen.getByText('Flagged by the judge')
  expect(flagged).toHaveClass('font-semibold', 'text-crimson')
  const band = flagged.parentElement!
  expect(band).toHaveClass('rounded-control', 'border', 'border-bad-line', 'bg-bad-bg', 'p-3')
  expect(within(band).getByText('Gate says no')).toBeInTheDocument()
  expect(within(band).getByText('羽休山1')).toBeInTheDocument()
  expect(screen.queryByText('Two people share it')).not.toBeInTheDocument()
  unmount()
  show(withPayload({ judged: { verdict: 'flag', reason: 'Two people share it' } }, { status: 'flagged' }))
  expect(screen.getByText('Two people share it')).toBeInTheDocument()
})

const acceptedItem = (over: Partial<AuditPayload> = {}) =>
  withPayload({ kind: 'flexible', accepted_by: 'judge', live: { state: 'same', entry: { id: 42 } as never }, ...over }, { status: 'accepted' })

test('an accepted term shows Kind, Accepted and Lines, renderings without checkboxes, and Open in Glossary to ?item=e<id>', () => {
  show(acceptedItem())
  expect(screen.getByText('English')).toBeInTheDocument()
  expect(screen.getByText('Kind', { selector: 'dt' })).toBeInTheDocument()
  expect(screen.getByText('Flexible')).toBeInTheDocument()
  expect(screen.getByText('Accepted', { selector: 'dt' })).toBeInTheDocument()
  expect(screen.getByText('by the judge')).toBeInTheDocument()
  expect(screen.getByText('Lines', { selector: 'dt' })).toBeInTheDocument()
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Open in Glossary' })).toHaveAttribute('href', '/?item=e42')
  expect(screen.queryByText('Not a term')).not.toBeInTheDocument()
})

test('Roll back is disabled with Edited since accepted when the entry was edited', async () => {
  const onRollback = vi.fn()
  const { unmount } = render(
    <MemoryRouter>
      <AuditDetail slug="s" item={acceptedItem()} busy={false} error={null} onAccept={vi.fn()} onReject={vi.fn()} onRollback={onRollback} onRestore={vi.fn()} />
    </MemoryRouter>,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Roll back' }))
  expect(onRollback).toHaveBeenCalledTimes(1)
  unmount()
  show(acceptedItem({ live: { state: 'edited', entry: { id: 42 } as never } }))
  const button = screen.getByRole('button', { name: 'Roll back' })
  expect(button).toBeDisabled()
  expect(button).toHaveAttribute('aria-describedby', screen.getByText('Edited since accepted').id)
})

test('Open in Glossary is left out when there is no live entry', () => {
  show(acceptedItem({ live: { state: 'missing' } }))
  expect(screen.queryByRole('link', { name: 'Open in Glossary' })).not.toBeInTheDocument()
})

test('a declined term shows the note as its reason', () => {
  show(withPayload({}, { status: 'declined', note: 'Only one line differs' }))
  expect(screen.getByText('Only one line differs')).toBeInTheDocument()
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Not a term' })).not.toBeInTheDocument()
})

test('a rejected term has Restore', async () => {
  const onRestore = vi.fn()
  show(withPayload({}, { status: 'rejected' }), { onRestore })
  await userEvent.click(screen.getByRole('button', { name: 'Restore' }))
  expect(onRestore).toHaveBeenCalledTimes(1)
})

test('an error shows as an alert', () => {
  show(auditProposal(1), {}, { error: 'It changed.' })
  expect(screen.getByRole('alert')).toHaveTextContent('It changed.')
})
