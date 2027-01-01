import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import type { LineDetail } from '../../types'
import { entry, listed, pendingForm } from './entryFixtures'
import { EntryForms } from './EntryForms'

beforeEach(() => vi.restoreAllMocks())

const lastItem = () => screen.getAllByRole('listitem').at(-1)!
const handlers = () => ({ onKeep: vi.fn(), onRollBackForm: vi.fn(), onRemoveForm: vi.fn() })
const show = (over: Partial<Parameters<typeof EntryForms>[0]> = {}) => {
  const h = handlers()
  render(
    <MemoryRouter>
      <EntryForms slug="s" entry={entry({ kind: 'flexible', notes: 'the default' })} forms={[]} focusForm={undefined} busy={false} {...h} {...over} />
    </MemoryRouter>,
  )
  return h
}

test('a flexible entry numbers its forms and marks main, added by you and added by the judge', () => {
  show({
    entry: entry({
      kind: 'flexible', notes: 'the default',
      forms: [
        listed(1, 'patron', { when_note: 'in a shop', origin: 'owner' }),
        listed(2, 'customer', { when_note: 'at a till', origin: 'judge', reason: 'Seen on 4 lines' }),
        listed(3, 'hinted', { status: 'suggested' }),
      ],
    }),
  })
  const items = screen.getAllByRole('listitem')
  expect(items).toHaveLength(3)
  expect(items[0]).toHaveTextContent('1regular · mainthe default')
  expect(items[1]).toHaveTextContent('2patron · added by youin a shop')
  expect(items[2]).toHaveTextContent('3customer · added by the judgeat a tillSeen on 4 lines')
  expect(within(items[0]).queryByRole('button')).not.toBeInTheDocument()
  expect(within(items[1]).getByRole('button', { name: 'Remove' })).toBeInTheDocument()
})

test('a form read out of the note says so', () => {
  show({ entry: entry({ kind: 'flexible', forms: [listed(1, 'patron', { origin: 'note', when_note: 'in a shop' })] }) })
  expect(screen.getAllByRole('listitem')[1]).toHaveTextContent('2patron · from the notein a shop')
})

test('Remove on a listed form calls onRemoveForm with it', async () => {
  const h = show({ entry: entry({ kind: 'flexible', forms: [listed(1, 'patron')] }) })
  await userEvent.click(screen.getByRole('button', { name: 'Remove' }))
  expect(h.onRemoveForm).toHaveBeenCalledWith(expect.objectContaining({ id: 1 }))
})

test('a new form sits in an ochre box with a when-note box; Keep waits for a when-note', async () => {
  const detail = { line: { id: 40, source: '常連さんが来た', translation: 'The patron came.' } } as unknown as LineDetail
  vi.spyOn(api, 'getLineDetail').mockResolvedValue(detail)
  const form = pendingForm(92, 'patron')
  const h = show({ entry: entry({ kind: 'fixed' }), forms: [form] })
  const box = lastItem()
  expect(box).toHaveClass('bg-need-bg')
  expect(box).toHaveTextContent('Fluency used it on #40. Draft\'s note: "He is teasing"')
  const keep = screen.getByRole('button', { name: 'Keep' })
  expect(keep).toBeDisabled()
  await userEvent.type(screen.getByLabelText('When should this form be used?'), '   ')
  expect(keep).toBeDisabled()
  const field = screen.getByLabelText('When should this form be used?')
  await userEvent.clear(field)
  await userEvent.type(field, '  When Ria teases her  ')
  expect(keep).toBeEnabled()
  await userEvent.click(keep)
  expect(h.onKeep).toHaveBeenCalledWith(form, '  When Ria teases her  ')
  await userEvent.click(screen.getByRole('button', { name: 'Roll back' }))
  expect(h.onRollBackForm).toHaveBeenCalledWith(form)
  expect(await screen.findByText('常連さんが来た')).toBeInTheDocument()
  expect(screen.getByText('patron', { selector: 'mark' })).toBeInTheDocument()
})

test('each new form keeps its own when-note', async () => {
  vi.spyOn(api, 'getLineDetail').mockRejectedValue(new Error('x'))
  show({ forms: [pendingForm(1, 'patron'), pendingForm(2, 'client', { line_id: 41 })] })
  const [a, b] = screen.getAllByLabelText('When should this form be used?')
  await userEvent.type(a, 'first')
  expect(b).toHaveValue('')
})

test('a new form with no Draft note and no line has neither the note part nor the link nor the quote', () => {
  const get = vi.spyOn(api, 'getLineDetail')
  show({ forms: [pendingForm(1, 'patron', { draft_note: null, line_id: null })] })
  expect(lastItem()).toHaveTextContent('Fluency used it.')
  expect(screen.queryByRole('link')).not.toBeInTheDocument()
  expect(get).not.toHaveBeenCalled()
})

test('without a Draft note the line is still named', () => {
  vi.spyOn(api, 'getLineDetail').mockRejectedValue(new Error('x'))
  show({ forms: [pendingForm(1, 'patron', { draft_note: null })] })
  expect(lastItem()).toHaveTextContent('Fluency used it on #40.')
  expect(lastItem()).not.toHaveTextContent("Draft's note")
})

test('a typed when-note reports unsaved changes', async () => {
  const onDirtyChange = vi.fn()
  show({ forms: [pendingForm(92, 'patron')], onDirtyChange })
  const box = screen.getByLabelText('When should this form be used?')
  await userEvent.type(box, 'in a shop')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.clear(box)
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
})

test('a typed when-note stays reported while another pending form arrives', async () => {
  const onDirtyChange = vi.fn()
  const view = (forms: ReturnType<typeof pendingForm>[]) => (
    <MemoryRouter>
      <EntryForms slug="s" entry={entry({ kind: 'flexible' })} forms={forms} focusForm={undefined} busy={false} {...handlers()} onDirtyChange={onDirtyChange} />
    </MemoryRouter>
  )
  const a = pendingForm(92, 'patron')
  const { rerender } = render(view([a]))
  await userEvent.type(screen.getByLabelText('When should this form be used?'), 'in a shop')
  rerender(view([a, pendingForm(93, 'client')]))
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  const [boxA] = screen.getAllByLabelText('When should this form be used?')
  expect(boxA).toHaveValue('in a shop')
  await userEvent.clear(boxA)
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
})

test('the when-note waits while a write is out', () => {
  show({ forms: [pendingForm(92, 'patron')], busy: true })
  expect(screen.getByRole('textbox')).toBeDisabled()
})
