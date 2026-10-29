import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import type { AssistantMessage } from '../../types'
import { AssistantContext, type AssistantApi } from './assistantContext'
import { MessageRow } from './MessageRow'

const msg = (id: number, over: Partial<AssistantMessage> = {}): AssistantMessage => ({
  id, role: 'assistant', kind: 'text', text: null, tool_calls: null, card: null, context: null, summary: null, ok: null,
  tool: null, label: null, tokens_in: null, tokens_out: null, cost: null, model: null, created_at: '2026-10-29T00:00:00', ...over,
})
const none = async () => {}
const never = async () => false
const api = (send: AssistantApi['send']): AssistantApi => ({
  chat: null, messages: [], loadError: null, actionError: null, busy: false, open: true, setOpen: () => {}, context: {},
  send, answer: none, stop: none, clear: never, setMode: none, reload: () => {},
})
const show = (row: AssistantMessage, tokens: { tokens_in: number; tokens_out: number; cost: number | null } | null = null, send = vi.fn()) =>
  render(
    <MemoryRouter>
      <AssistantContext.Provider value={api(send)}>
        <MessageRow slug="dc5" row={row} tokens={tokens} />
      </AssistantContext.Provider>
    </MemoryRouter>,
  )

test('user and assistant text render, with #id as a line link', () => {
  show(msg(1, { role: 'user', text: 'why is #1478 here?' }))
  expect(screen.getByRole('link', { name: 'Open line #1478' }).getAttribute('href')).toBe('/p/dc5/lines?line=1478')
  expect(screen.getByText(/why is/).closest('div')?.className).toContain('bg-indigo-tint')
})

test('assistant text shows the token meta, with the cost when known', () => {
  show(msg(2, { text: 'It was sent back.' }), { tokens_in: 1234, tokens_out: 210, cost: 0.0012 })
  expect(screen.getByText('It was sent back.').className).toContain('whitespace-pre-wrap')
  expect(screen.getByText('1,234 in · 210 out · $0.0012')).toBeTruthy()
})

test('the token meta leaves the cost out when it is unknown', () => {
  show(msg(2, { text: 'Hi.' }), { tokens_in: 5, tokens_out: 6, cost: null })
  expect(screen.getByText('5 in · 6 out')).toBeTruthy()
})

test('an assistant row with only calls draws nothing', () => {
  const { container } = show(msg(2, { tool_calls: [{ id: 'c1', name: 'search_lines' }] }))
  expect(container.textContent).toBe('')
  const blank = show(msg(3, { text: '  ' }))
  expect(blank.container.textContent).toBe('')
})

test('error row is crimson and says what failed', () => {
  show(msg(3, { kind: 'error', text: 'The runner did not answer.' }))
  expect(screen.getByText('The runner did not answer.').closest('div')?.className).toContain('text-crimson')
})

test('limit row has Continue which sends continue', async () => {
  const send = vi.fn()
  show(msg(4, { kind: 'limit', text: 'Stopped after 10 steps.' }), null, send)
  expect(screen.getByText('Stopped after 10 steps.')).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: 'Continue' }))
  expect(send).toHaveBeenCalledWith('continue')
})

test('an older limit row shows no Continue', () => {
  render(
    <MemoryRouter>
      <AssistantContext.Provider value={api(vi.fn())}>
        <MessageRow slug="dc5" row={msg(4, { kind: 'limit', text: 'old stop' })} tokens={null} canContinue={false} />
      </AssistantContext.Provider>
    </MemoryRouter>,
  )
  expect(screen.getByText('old stop')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Continue' })).toBeNull()
})

test('note row shows Stopped.', () => {
  show(msg(5, { kind: 'note', text: 'Stopped.' }))
  expect(screen.getByText('Stopped.').className).toContain('text-muted')
})

test('tool row shows label and summary, failed in crimson', () => {
  show(msg(6, { role: 'tool', tool: 'search_lines', label: 'Search lines', summary: '2 found', ok: true }))
  expect(screen.getByText(/Search lines/).textContent).toBe('Search lines · 2 found')
  show(msg(7, { role: 'tool', tool: 'edit_line', label: null, summary: 'No such line', ok: false }))
  expect(screen.getByText(/edit_line/).textContent).toBe('edit_line · No such line')
  expect(screen.getByText('No such line').className).toContain('text-crimson')
})

test('late tool row says finished after Stop', () => {
  show(msg(8, { role: 'tool', kind: 'late', tool: 'x', label: 'Run', summary: 'Started', ok: true }))
  expect(screen.getByText('finished after Stop').className).toContain('text-muted')
})

test('no all-caps or monospace classes in the rows', () => {
  const rows = [
    msg(1, { role: 'user', text: 'a' }), msg(2, { text: 'b' }), msg(3, { kind: 'error', text: 'c' }),
    msg(4, { kind: 'limit', text: 'd' }), msg(5, { kind: 'note', text: 'e' }),
    msg(6, { role: 'tool', kind: 'late', label: 'f', summary: 'g', ok: false }),
  ]
  for (const row of rows) {
    const { container } = show(row, { tokens_in: 1, tokens_out: 1, cost: 0.5 })
    expect(container.innerHTML).not.toMatch(/uppercase|font-mono/)
  }
})

test('assistant **bold** renders as strong with no asterisks, a link inside it still links', () => {
  show(msg(1, { text: 'It is **Sent back** and **see #12** now' }))
  const bold = [...document.querySelectorAll('strong')]
  expect(bold.map((b) => b.textContent)).toEqual(['Sent back', 'see #12'])
  expect(bold[1].querySelector('a')?.getAttribute('href')).toBe('/p/dc5/lines?line=12')
  expect(document.body.textContent).not.toContain('**')
})

test('an unmatched ** and raw html stay literal assistant text', () => {
  show(msg(1, { text: 'a ** b <b>x</b>' }))
  expect(document.querySelector('strong')).toBeNull()
  expect(document.querySelector('b')).toBeNull()
  expect(screen.getByText('a ** b <b>x</b>')).toBeTruthy()
})

test('user text is not bold-parsed', () => {
  show(msg(1, { role: 'user', text: 'a **b**' }))
  expect(document.querySelector('strong')).toBeNull()
})
