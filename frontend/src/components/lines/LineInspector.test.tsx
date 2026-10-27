import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import { ApiError } from '../../services/api'
import { line } from '../../test/factories'
import type { LineOut, QcIssue } from '../../types'
import { LineInspector } from './LineInspector'

const overflow: QcIssue = { rule: 'BOX_OVERFLOW', message: 'Wraps to 4 lines, the box holds 3', severity: 'warning' }
const punctuation: QcIssue = { rule: 'JP_PUNCTUATION', message: 'Non-ASCII punctuation: 。', severity: 'warning' }
const withIssues = (id: number, qc_issues: QcIssue[], overrides: Partial<LineOut> = {}) =>
  line(id, { translation: 'Hello。', qc_status: 'warning', qc_issues, ...overrides })

const inspector = (target: LineOut, onLineChange = () => {}) => (
  <LineInspector slug="s" line={target} onClose={() => {}} onLineChange={onLineChange} />
)

beforeEach(() => {
  vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [] })
})

test('each issue gets its own actions, and each Dismiss is named after its issue', () => {
  render(inspector(withIssues(1, [punctuation, overflow])))
  expect(screen.getByRole('button', { name: 'Fix punctuation' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: `Dismiss: ${punctuation.message}` })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: `Dismiss: ${overflow.message}` })).toBeInTheDocument()
})

test('a glossary issue sends its key', async () => {
  const dismiss = vi.spyOn(api, 'dismissQcIssue').mockResolvedValue(line(1))
  const issue: QcIssue = { rule: 'GLOSSARY_CONSISTENCY', message: 'Uses "brother" for 兄さん', severity: 'warning', key: '兄さん' }
  render(inspector(withIssues(1, [issue])))
  await userEvent.click(screen.getByRole('button', { name: `Dismiss: ${issue.message}` }))
  expect(dismiss).toHaveBeenCalledWith('s', 1, 'GLOSSARY_CONSISTENCY', '兄さん')
})

test('an orphaned line that kept QC issues lists them without actions', () => {
  render(inspector(withIssues(1, [punctuation, overflow], { status: 'orphaned', ordinal: -1 })))
  const qc = screen.getByRole('heading', { name: 'QC' }).parentElement as HTMLElement
  expect(within(qc).getByText(overflow.message)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /^Dismiss/ })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Fix punctuation' })).not.toBeInTheDocument()
})

test('selecting another line drops the previous line error', async () => {
  vi.spyOn(api, 'dismissQcIssue').mockRejectedValue(new ApiError(409, { detail: 'the line moved on' }))
  const view = render(inspector(withIssues(1, [overflow])))
  await userEvent.click(screen.getByRole('button', { name: /^Dismiss/ }))
  expect(await screen.findByRole('alert')).toHaveTextContent('the line moved on')

  view.rerender(inspector(withIssues(2, [overflow])))

  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: /^Dismiss/ })).toBeEnabled()
})

test('selecting another line drops the previous line in-flight state', async () => {
  vi.spyOn(api, 'dismissQcIssue').mockReturnValue(new Promise(() => {}))
  const view = render(inspector(withIssues(1, [overflow])))
  await userEvent.click(screen.getByRole('button', { name: /^Dismiss/ }))
  expect(screen.getByRole('button', { name: /^Dismiss/ })).toBeDisabled()

  view.rerender(inspector(withIssues(2, [overflow])))

  expect(screen.getByRole('button', { name: /^Dismiss/ })).toBeEnabled()
})

describe('Auto-fix button', () => {
  const NOTHING_TO_FIX = 'Nothing to fix: no open QC issue'
  const show = (target: LineOut, props: Partial<React.ComponentProps<typeof LineInspector>> = {}) =>
    render(<LineInspector slug="s" line={target} onClose={() => {}} onAutofix={() => {}} {...props} />)

  test('a line with an open QC issue gets an enabled button that auto-fixes that line', async () => {
    const onAutofix = vi.fn()
    const target = withIssues(1, [overflow])
    show(target, { onAutofix })
    const button = screen.getByRole('button', { name: 'Auto-fix' })
    expect(button).toBeEnabled()
    expect(button).not.toHaveAttribute('title')
    await userEvent.click(button)
    expect(onAutofix).toHaveBeenCalledTimes(1)
    expect(onAutofix).toHaveBeenCalledWith(target)
  })

  test('a clean line has the button disabled, and says why', async () => {
    const onAutofix = vi.fn()
    show(line(1, { translation: 'Hello' }), { onAutofix })
    const button = screen.getByRole('button', { name: 'Auto-fix' })
    expect(button).toBeDisabled()
    expect(button).toHaveAttribute('title', NOTHING_TO_FIX)
    await userEvent.click(button)
    expect(onAutofix).not.toHaveBeenCalled()
  })

  test('while a call for the line is pending the button is disabled without a reason, and the wait is said', () => {
    show(withIssues(1, [overflow]), { autofixPending: true })
    const button = screen.getByRole('button', { name: 'Auto-fix' })
    expect(button).toBeDisabled()
    expect(button).not.toHaveAttribute('title')
    expect(screen.getByText('Waiting for the auto-fix runner')).toBeInTheDocument()
  })

  test('the wait is not said when nothing is pending', () => {
    show(withIssues(1, [overflow]))
    expect(screen.queryByText('Waiting for the auto-fix runner')).toBeNull()
  })

  test('a kept note shows under the button as a muted status', () => {
    show(withIssues(1, [overflow]), { autofixNote: { kind: 'kept', text: 'Auto-fix: nothing better' } })
    const status = screen.getByRole('status')
    expect(status).toHaveTextContent('Auto-fix: nothing better')
    expect(status).toHaveClass('text-muted')
    expect(screen.queryByRole('alert')).toBeNull()
    expect(screen.getByRole('button', { name: 'Auto-fix' }).compareDocumentPosition(status) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  test('a failed note shows under the button as a crimson alert', () => {
    show(withIssues(1, [overflow]), { autofixNote: { kind: 'failed', text: 'Could not auto-fix the line. runner down' } })
    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent('Could not auto-fix the line. runner down')
    expect(alert).toHaveClass('text-crimson')
    expect(screen.queryByRole('status')).toBeNull()
  })

  test('with no note there is no status and no alert', () => {
    show(withIssues(1, [overflow]), { autofixNote: null })
    expect(screen.queryByRole('status')).toBeNull()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  test('an orphaned line has no button', () => {
    show(withIssues(1, [overflow], { status: 'orphaned', ordinal: -1 }))
    expect(screen.queryByRole('button', { name: 'Auto-fix' })).toBeNull()
  })

  test('without a handler there is no button', () => {
    show(withIssues(1, [overflow]), { onAutofix: undefined })
    expect(screen.queryByRole('button', { name: 'Auto-fix' })).toBeNull()
  })
})

describe('Flags block', () => {
  test('no block for a line without flags', () => {
    render(inspector(line(1, { flags: [] })))
    expect(screen.queryByRole('heading', { name: 'Flags' })).toBeNull()
  })

  test('a review flag shows "Review" and its note', () => {
    render(
      inspector(
        line(1, {
          flags: [{ stage: 'review', author: 'agent', note: 'Check tone', created_at: '2026-10-27T00:00:00Z' }],
        }),
      ),
    )
    expect(screen.getByRole('heading', { name: 'Flags' })).toBeInTheDocument()
    expect(screen.getByText('Review')).toBeInTheDocument()
    expect(screen.getByText('Check tone')).toBeInTheDocument()
  })

  test('a Spot-check flag shows "Spot-check"', () => {
    render(
      inspector(
        line(1, {
          flags: [{ stage: 'spot-check', author: 'human', note: 'Wrong speaker', created_at: '2026-10-27T00:00:00Z' }],
        }),
      ),
    )
    expect(screen.getByRole('heading', { name: 'Flags' })).toBeInTheDocument()
    expect(screen.getByText('Spot-check')).toBeInTheDocument()
    expect(screen.getByText('Wrong speaker')).toBeInTheDocument()
  })

  test('two flags show two rows', () => {
    render(
      inspector(
        line(1, {
          flags: [
            { stage: 'review', author: 'agent', note: 'Check tone', created_at: '2026-10-27T00:00:00Z' },
            { stage: 'spot-check', author: 'human', note: 'Wrong speaker', created_at: '2026-10-27T00:00:00Z' },
          ],
        }),
      ),
    )
    const flags = screen.getByRole('heading', { name: 'Flags' }).parentElement as HTMLElement
    const rows = within(flags).getAllByRole('listitem')
    expect(rows).toHaveLength(2)
    expect(within(rows[0]).getByText('Review')).toBeInTheDocument()
    expect(within(rows[0]).getByText('Check tone')).toBeInTheDocument()
    expect(within(rows[1]).getByText('Spot-check')).toBeInTheDocument()
    expect(within(rows[1]).getByText('Wrong speaker')).toBeInTheDocument()
  })

  test('any other stage is capitalised', () => {
    render(
      inspector(
        line(1, {
          flags: [{ stage: 'custom', author: 'agent', note: 'Special flag', created_at: '2026-10-27T00:00:00Z' }],
        }),
      ),
    )
    expect(screen.getByText('Custom')).toBeInTheDocument()
    expect(screen.getByText('Special flag')).toBeInTheDocument()
  })

  test.each([
    ['review', 'Review'],
    ['spot-check', 'Spot-check'],
    ['custom', 'Custom'],
  ])('the stage %s reads "%s"', (stage, word) => {
    render(inspector(line(1, { flags: [{ stage, note: 'A note' }] })))
    expect(screen.getByText(word)).toBeInTheDocument()
  })

  test.each([
    ['a missing stage', undefined],
    ['an empty stage', ''],
  ])('%s reads "Flag"', (_name, stage) => {
    render(inspector(line(1, { flags: [{ stage, note: 'A note' }] })))
    expect(screen.getByText('Flag')).toBeInTheDocument()
    expect(screen.getByText('A note')).toBeInTheDocument()
  })

  test('a long unbroken note may wrap inside the pane', () => {
    const note = 'x'.repeat(200)
    render(inspector(line(1, { flags: [{ stage: 'review', note }] })))
    expect(screen.getByText(note)).toHaveClass('break-words')
  })
})
