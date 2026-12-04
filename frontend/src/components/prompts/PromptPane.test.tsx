import { act, render, screen } from '@testing-library/react'
import { PromptPane } from './PromptPane'
import { ApiError, renderPrompt } from '../../services/api'
import { promptMarks } from './promptMarks'

vi.mock('./promptMarks', async importOriginal => { const actual = await importOriginal<typeof import('./promptMarks')>(); return { promptMarks: vi.fn(actual.promptMarks) } })
vi.mock('../../services/api', async importOriginal => ({ ...await importOriginal<typeof import('../../services/api')>(), renderPrompt: vi.fn() }))
const saved = { system: 'old', user: 'user' }
const edit = { system: 'new', user: 'user' }
const result = (system: string, chars = 12, limit: number | null = 30000) => ({ system, user: 'user', chars, limit })
const props = { slug: 'dc5', stage: 'draft' as const, part: 'system' as const, lineId: '1', onLineId: vi.fn(), saved, edit: null, runner: null }
const advance = async () => { await act(async () => { await vi.advanceTimersByTimeAsync(300) }) }
beforeEach(() => { vi.useFakeTimers(); vi.mocked(renderPrompt).mockReset(); vi.mocked(renderPrompt).mockResolvedValue(result('plain')) })
afterEach(() => { vi.useRealTimers() })

test('debounces changes and renders once after the last change', async () => {
  const view = render(<PromptPane {...props} />)
  await act(async () => { await vi.advanceTimersByTimeAsync(200) })
  view.rerender(<PromptPane {...props} lineId="12" />)
  await act(async () => { await vi.advanceTimersByTimeAsync(200) })
  view.rerender(<PromptPane {...props} lineId="123" />)
  expect(renderPrompt).not.toHaveBeenCalled()
  await advance()
  expect(renderPrompt).toHaveBeenCalledOnce()
  expect(renderPrompt).toHaveBeenCalledWith('dc5', 'draft', { ...saved, line_id: 123, runner: null })
})

test('marks deletions and additions for an edit, and uses no marks when clean', async () => {
  vi.mocked(renderPrompt).mockImplementation(async (_slug, _stage, body) => result(body.system === 'old' ? 'deleted phrase' : 'added sentence'))
  const view = render(<PromptPane {...props} edit={edit} />)
  await advance()
  expect(screen.getByText(/deleted/).closest('mark')).toHaveClass('bg-del-strong')
  expect(screen.getByText(/added/).closest('mark')).toHaveClass('bg-add-strong')
  view.rerender(<PromptPane {...props} />)
  await advance()
  expect(document.querySelector('mark')).toBeNull()
})

test('shows a count without a limit and crimson when over the limit', async () => {
  vi.mocked(renderPrompt).mockResolvedValueOnce(result('plain', 12502, null)).mockResolvedValueOnce(result('plain', 30001, 30000))
  const view = render(<PromptPane {...props} />)
  await advance()
  expect(screen.getByText('12,502 characters')).toBeInTheDocument()
  view.rerender(<PromptPane {...props} lineId="2" />)
  await advance()
  expect(screen.getByText('30,001 of 30,000 characters')).toHaveClass('text-crimson')
})

test('shows render errors in place of the prompt', async () => {
  vi.mocked(renderPrompt).mockRejectedValue(new ApiError(409, { detail: 'line has no translation' }))
  render(<PromptPane {...props} />)
  await advance()
  expect(screen.getByText('line has no translation')).toBeInTheDocument()
})

test('ignores an older response arriving after a newer one', async () => {
  let resolveOld!: (value: ReturnType<typeof result>) => void
  vi.mocked(renderPrompt).mockImplementationOnce(() => new Promise(resolve => { resolveOld = resolve })).mockResolvedValueOnce(result('newer'))
  const view = render(<PromptPane {...props} />)
  await advance()
  view.rerender(<PromptPane {...props} lineId="2" />)
  await advance()
  expect(screen.getByText('newer')).toBeInTheDocument()
  await act(async () => { resolveOld(result('older')) })
  expect(screen.queryByText('older')).not.toBeInTheDocument()
  expect(screen.getByText('newer')).toBeInTheDocument()
})

test('keeps the previous prompt visible and dimmed until the new render arrives', async () => {
  let resolveNext!: (value: ReturnType<typeof result>) => void
  vi.mocked(renderPrompt).mockResolvedValueOnce(result('first', 11)).mockImplementationOnce(() => new Promise(resolve => { resolveNext = resolve }))
  const view = render(<PromptPane {...props} />)
  await advance()
  const box = screen.getByRole('region', { name: 'Rendered prompt' })
  expect(screen.getByText('first')).toBeInTheDocument()
  expect(box).not.toHaveClass('opacity-50')
  view.rerender(<PromptPane {...props} lineId="2" />)
  expect(screen.getByText('first')).toBeInTheDocument()
  expect(box).toHaveClass('opacity-50')
  await advance()
  expect(screen.getByText('first')).toBeInTheDocument()
  expect(screen.getByText('11 of 30,000 characters')).toHaveClass('opacity-50')
  await act(async () => { resolveNext(result('second', 22)) })
  expect(screen.getByText('second')).toBeInTheDocument()
  expect(screen.queryByText('first')).not.toBeInTheDocument()
  expect(box).not.toHaveClass('opacity-50')
})

test('does not keep the previous prompt for another stage or an unusable line id', async () => {
  const view = render(<PromptPane {...props} />)
  await advance()
  expect(screen.getByText('plain')).toBeInTheDocument()
  view.rerender(<PromptPane {...props} lineId="" />)
  expect(screen.queryByText('plain')).not.toBeInTheDocument()
  view.rerender(<PromptPane {...props} />)
  await advance()
  view.rerender(<PromptPane {...props} stage="review" />)
  expect(screen.queryByText('plain')).not.toBeInTheDocument()
})

test('the prompt scrolls inside a fixed-height box that is there before any render', async () => {
  vi.mocked(renderPrompt).mockResolvedValue(result('x\n'.repeat(500)))
  render(<PromptPane {...props} lineId="" />)
  expect(screen.getByRole('region', { name: 'Rendered prompt' })).toHaveClass('h-[250px]', 'overflow-y-auto')
})

test('formats the character count the same way in every locale', async () => {
  vi.mocked(renderPrompt).mockResolvedValue(result('plain', 12502, 30000))
  const format = vi.spyOn(Number.prototype, 'toLocaleString')
  render(<PromptPane {...props} />)
  await advance()
  expect(screen.getByText('12,502 of 30,000 characters')).toBeInTheDocument()
  expect(format).toHaveBeenCalledWith('en-US')
  expect(format.mock.calls.every(([locale]) => locale === 'en-US')).toBe(true)
  format.mockRestore()
})

test('computes the marks once per render result, not on every re-render', async () => {
  vi.mocked(renderPrompt).mockImplementation(async (_slug, _stage, body) => result(body.system === 'old' ? 'deleted phrase' : 'added sentence'))
  const view = render(<PromptPane {...props} edit={edit} />)
  await advance()
  const calls = vi.mocked(promptMarks).mock.calls.length
  expect(calls).toBeGreaterThan(0)
  view.rerender(<PromptPane {...props} edit={edit} onLineId={vi.fn()} />)
  expect(vi.mocked(promptMarks)).toHaveBeenCalledTimes(calls)
  view.rerender(<PromptPane {...props} edit={edit} part="user" />)
  expect(vi.mocked(promptMarks).mock.calls.length).toBeGreaterThan(calls)
})

test('the count is crimson only when it is over the limit, not at it', async () => {
  vi.mocked(renderPrompt).mockResolvedValueOnce(result('plain', 30000, 30000)).mockResolvedValueOnce(result('plain', 30001, 30000))
  const view = render(<PromptPane {...props} />)
  await advance()
  expect(screen.getByText('30,000 of 30,000 characters')).not.toHaveClass('text-crimson')
  view.rerender(<PromptPane {...props} lineId="2" />)
  await advance()
  expect(screen.getByText('30,001 of 30,000 characters')).toHaveClass('text-crimson')
})

test('the line input fits its placeholder and its row can wrap', () => {
  render(<PromptPane {...props} />)
  const input = screen.getByLabelText('Line for the prompt')
  expect(input).toHaveClass('w-28')
  expect(input.parentElement).toHaveClass('flex-wrap')
})

test('returning to a stage shows its own last render at once, never another stage\'s', async () => {
  vi.mocked(renderPrompt).mockImplementation(async (_slug, stage) => result(`${stage} prompt`, 5))
  const view = render(<PromptPane {...props} />)
  await advance()
  view.rerender(<PromptPane {...props} stage="review" />)
  expect(screen.queryByText('draft prompt')).not.toBeInTheDocument()
  expect(screen.getByRole('region', { name: 'Rendered prompt' })).toHaveClass('h-[250px]')
  await advance()
  expect(screen.getByText('review prompt')).toBeInTheDocument()
  vi.mocked(renderPrompt).mockImplementation(() => new Promise(() => {}))
  view.rerender(<PromptPane {...props} />)
  expect(screen.getByText('draft prompt')).toBeInTheDocument()
  expect(screen.queryByText('review prompt')).not.toBeInTheDocument()
  expect(screen.getByText('5 of 30,000 characters')).toBeInTheDocument()
})
