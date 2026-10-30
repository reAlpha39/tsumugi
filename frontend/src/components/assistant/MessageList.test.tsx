import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import type { AssistantMessage } from '../../types'
import { MessageList } from './MessageList'

const msg = (id: number, over: Partial<AssistantMessage> = {}): AssistantMessage => ({
  id, role: 'assistant', kind: 'text', text: null, tool_calls: null, card: null, context: null, summary: null, ok: null,
  tool: null, label: null, tokens_in: null, tokens_out: null, cost: null, model: null, created_at: '2026-10-29T00:00:00', ...over,
})
const card = (id: number) =>
  msg(id, { role: 'card', card: { tool_call_id: `c${id}`, tool: 't', args: {}, summary: 'Run it', reason: '', ask: 'mode', notice: null, diff: null, snapshot: {}, state: 'ran', outcome: 'done' } })
const list = (messages: AssistantMessage[]) => (
  <MemoryRouter>
    <MessageList slug="dc5" messages={messages} renderCard={(row) => <p>card {row.id}</p>} />
  </MemoryRouter>
)

test('rows render in order, cards through renderCard, in a polite live region', () => {
  render(list([msg(1, { role: 'user', text: 'go' }), msg(2, { text: 'ok' }), card(3)]))
  const region = screen.getByRole('region', { name: 'Assistant chat' })
  expect(region.getAttribute('aria-live')).toBe('polite')
  expect(region.textContent).toBe('gook' + 'card 3')
})

test('token meta sums one answer\'s steps', () => {
  render(list([
    msg(1, { role: 'user', text: 'go' }),
    msg(2, { tool_calls: [{ id: 'c1', name: 'a' }], tokens_in: 1000, tokens_out: 100, cost: 0.001 }),
    msg(3, { role: 'tool', tool: 'a', label: 'A', summary: 'x', ok: true }),
    msg(4, { text: 'Done.', tokens_in: 234, tokens_out: 110, cost: 0.0002 }),
  ]))
  expect(screen.getByText('1,234 in · 210 out · $0.0012')).toBeTruthy()
})

test('a tool row paired with a card is not drawn', () => {
  const { container } = render(list([
    card(2),
    msg(3, { role: 'tool', tool_call_id: 'c2', tool: 't', label: 'Run', summary: 'done', ok: true }),
    msg(4, { role: 'tool', tool_call_id: 'other', tool: 'u', label: 'Look', summary: '3 found', ok: true }),
  ]))
  expect(container.textContent).not.toContain('Run · done')
  expect(container.textContent).toContain('Look · 3 found')
})

test('the list scrolls to the end when a row is added', () => {
  const scrollHeight = vi.spyOn(HTMLElement.prototype, 'scrollHeight', 'get').mockReturnValue(500)
  const { rerender } = render(list([msg(1, { text: 'a' })]))
  const region = screen.getByRole('region', { name: 'Assistant chat' })
  expect(region.scrollTop).toBe(500)
  region.scrollTop = 0
  rerender(list([msg(1, { text: 'a' }), msg(2, { text: 'b' })]))
  expect(region.scrollTop).toBe(500)
  scrollHeight.mockRestore()
})

const live = (messages: AssistantMessage[], partial: string | null, working: boolean) => (
  <MemoryRouter>
    <MessageList slug="dc5" messages={messages} renderCard={() => null} partial={partial} working={working} />
  </MemoryRouter>
)

test('a running turn with no answer yet shows Working', () => {
  render(live([msg(1, { role: 'user', text: 'go' })], null, true))
  expect(screen.getByText('Working')).toBeTruthy()
  expect(screen.queryByText('Writing')).toBeNull()
})

test('a streaming answer shows its text so far and Writing', () => {
  render(live([msg(1, { role: 'user', text: 'go' })], 'Line **#12** is', true))
  expect(screen.getByText('Writing')).toBeTruthy()
  const streamed = screen.getByText('#12').closest('p')!
  expect(streamed.textContent).toBe('Line #12 is')
  expect(streamed.hasAttribute('inert')).toBe(true)
})

test('an idle chat shows no indicator', () => {
  render(live([msg(1, { role: 'user', text: 'go' }), msg(2, { text: 'ok' })], null, false))
  expect(screen.queryByText('Working')).toBeNull()
  expect(screen.queryByText('Writing')).toBeNull()
})
