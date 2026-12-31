import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import type { AuditJob, PrepareJob, ReferenceState } from '../../types'
import { referenceState } from '../../test/factories'
import { ReferenceHeader, type ReferenceHeaderProps } from './ReferenceHeader'

const job = (over: Partial<PrepareJob> = {}): PrepareJob => ({
  id: 1, status: 'done', chunks_done: 0, chunks_total: 0, started_at: null, finished_at: null, summary: {}, errors: 0, error: null, ...over,
})
const stateOf = (over: Partial<ReferenceState> = {}) =>
  referenceState({ tabs: { glossary: 4, characters: 0, style_guide: 0, audit: 0 }, accept_all: 3, reject_all: 9, declined: 6, ...over })

function setup(state: ReferenceState | null, over: Partial<ReferenceHeaderProps> = {}) {
  const props: ReferenceHeaderProps = {
    slug: 's', state, busy: false,
    onRun: vi.fn(), onStop: vi.fn(), onAudit: vi.fn(), onStopAudit: vi.fn(), onAcceptAll: vi.fn(), onRejectAll: vi.fn(),
    ...over,
  }
  render(<MemoryRouter><ReferenceHeader {...props} /></MemoryRouter>)
  return props
}

test('idle: title and the four controls, no run line', () => {
  const props = setup(stateOf())
  expect(screen.getByRole('heading', { name: 'Reference' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Audit terms' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Accept all waiting' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'More' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Stop' })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Run Reference' }))
  expect(props.onRun).toHaveBeenCalledWith(false)
})

test('while running, Stop replaces Run Reference and Audit terms and Accept all waiting are disabled', () => {
  const props = setup(stateOf({ job: job({ status: 'running', summary: { step: { kind: 'naming', runner: 'neon', count: null } } }) }))
  expect(screen.queryByRole('button', { name: 'Run Reference' })).toBeNull()
  expect(screen.getByRole('button', { name: 'Audit terms' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Accept all waiting' })).toBeDisabled()
  expect(screen.getByText('Naming speakers · neon')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Stop' }))
  expect(props.onStop).toHaveBeenCalled()
})

test('while auditing, Stop replaces Audit terms and Run Reference is disabled', () => {
  const audit = job({ status: 'running', chunks_done: 2, chunks_total: 6, runner: { name: 'hy' } }) as AuditJob
  const props = setup(stateOf({ audit_job: audit }))
  expect(screen.queryByRole('button', { name: 'Audit terms' })).toBeNull()
  expect(screen.getByRole('button', { name: 'Run Reference' })).toBeDisabled()
  expect(screen.getByText('Auditing terms · Batch 2 of 6 · hy')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Stop' }))
  expect(props.onStopAudit).toHaveBeenCalled()
  expect(props.onStop).not.toHaveBeenCalled()
})

test('Accept all waiting is disabled when nothing can be accepted, and every button while busy', () => {
  const { unmount } = render(<MemoryRouter><ReferenceHeader slug="s" state={stateOf({ accept_all: 0 })} busy={false} onRun={vi.fn()} onStop={vi.fn()} onAudit={vi.fn()} onStopAudit={vi.fn()} onAcceptAll={vi.fn()} onRejectAll={vi.fn()} /></MemoryRouter>)
  expect(screen.getByRole('button', { name: 'Accept all waiting' })).toBeDisabled()
  unmount()
  setup(stateOf(), { busy: true })
  expect(screen.getByRole('button', { name: 'Run Reference' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Audit terms' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Accept all waiting' })).toBeDisabled()
})

test.each([
  ['Reference runs', stateOf({ job: job({ status: 'running' }) }), 'Reference is running'],
  ['only entries wait that it leaves alone', stateOf({ accept_all: 0 }), 'What is waiting must be decided one by one'],
  ['nothing waits', stateOf({ accept_all: 0, tabs: { glossary: 0, characters: 0, style_guide: 0, audit: 0 } }), 'Nothing is waiting'],
])('Accept all waiting says why it is off when %s', (_when, state, title) => {
  setup(state)
  expect(screen.getByRole('button', { name: 'Accept all waiting' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Accept all waiting' })).toHaveAttribute('title', title)
})

test('Accept all waiting has no tooltip while it can be pressed', () => {
  setup(stateOf())
  expect(screen.getByRole('button', { name: 'Accept all waiting' })).not.toHaveAttribute('title')
})

test('the More menu shows both counts, focuses its first enabled item and closes on Escape back to More', async () => {
  const user = userEvent.setup()
  const props = setup(stateOf())
  const more = screen.getByRole('button', { name: 'More' })
  expect(more).toHaveAttribute('aria-expanded', 'false')
  expect(more).not.toHaveAttribute('aria-controls')
  await user.click(more)
  expect(more).toHaveAttribute('aria-expanded', 'true')
  expect(more).toHaveAttribute('aria-controls', screen.getByRole('menu').id)
  const ask = screen.getByRole('menuitem', { name: 'Ask declined terms again 6' })
  expect(screen.getByRole('menuitem', { name: 'Reject all waiting 9' })).toHaveClass('text-crimson')
  expect(ask).toHaveFocus()
  await user.keyboard('{Escape}')
  expect(screen.queryByRole('menu')).toBeNull()
  expect(more).toHaveFocus()
  await user.click(more)
  await user.click(screen.getByRole('menuitem', { name: 'Ask declined terms again 6' }))
  expect(props.onRun).toHaveBeenCalledWith(true)
  expect(screen.queryByRole('menu')).toBeNull()
  await user.click(more)
  await user.click(screen.getByRole('menuitem', { name: 'Reject all waiting 9' }))
  expect(props.onRejectAll).toHaveBeenCalled()
  expect(screen.queryByRole('menu')).toBeNull()
})

test('Reject all waiting is disabled at 0 and while running; Ask declined terms again while running or auditing', async () => {
  const user = userEvent.setup()
  const { unmount } = render(<MemoryRouter><ReferenceHeader slug="s" state={stateOf({ reject_all: 0 })} busy={false} onRun={vi.fn()} onStop={vi.fn()} onAudit={vi.fn()} onStopAudit={vi.fn()} onAcceptAll={vi.fn()} onRejectAll={vi.fn()} /></MemoryRouter>)
  await user.click(screen.getByRole('button', { name: 'More' }))
  expect(screen.getByRole('menuitem', { name: 'Reject all waiting' })).toBeDisabled()
  expect(screen.getByRole('menuitem', { name: /Ask declined/ })).toBeEnabled()
  unmount()

  const running = setup(stateOf({ job: job({ status: 'running' }) }))
  await user.click(screen.getByRole('button', { name: 'More' }))
  expect(screen.getByRole('menuitem', { name: /Reject all waiting/ })).toBeDisabled()
  expect(screen.getByRole('menuitem', { name: /Ask declined/ })).toBeDisabled()
  expect(running.onRejectAll).not.toHaveBeenCalled()
})

test('while auditing, Ask declined terms again is disabled and Reject all waiting is not', async () => {
  const user = userEvent.setup()
  setup(stateOf({ audit_job: job({ status: 'queued' }) as AuditJob }))
  await user.click(screen.getByRole('button', { name: 'More' }))
  expect(screen.getByRole('menuitem', { name: /Ask declined/ })).toBeDisabled()
  expect(screen.getByRole('menuitem', { name: /Reject all waiting/ })).toBeEnabled()
})

test('a click outside closes the menu', async () => {
  const user = userEvent.setup()
  setup(stateOf())
  await user.click(screen.getByRole('button', { name: 'More' }))
  expect(screen.getByRole('menu')).toBeInTheDocument()
  await user.click(document.body)
  expect(screen.queryByRole('menu')).toBeNull()
})

test('the failed line links to Logs', () => {
  setup(stateOf({ job: job({ id: 12, status: 'done_with_errors', errors: 2 }) }))
  expect(screen.getByRole('link', { name: 'Logs' })).toHaveAttribute('href', '/p/s/logs?run=12')
  expect(screen.getByText('2 batches failed')).toHaveClass('text-crimson')
})

test('no state yet: no run line and nothing to accept', () => {
  setup(null)
  expect(screen.getByRole('button', { name: 'Accept all waiting' })).toBeDisabled()
  expect(screen.queryByRole('link', { name: 'Logs' })).toBeNull()
})
