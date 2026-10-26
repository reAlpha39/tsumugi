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
