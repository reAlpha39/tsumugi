import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import { auditProposal } from '../../test/factories'
import type { AuditGroup, AuditProposal, LineOut, LinesPage } from '../../types'
import { Renderings } from './Renderings'

const line = (id: number, translation = `Went to Haneyasumi ${id}`): LineOut =>
  ({ id, source: `羽休山${id}`, translation }) as unknown as LineOut
const pageOf = (...ids: number[]) => ({ total: ids.length, items: ids.map((i) => line(i)) }) as unknown as LinesPage
const ids = (from: number, n: number) => Array.from({ length: n }, (_, i) => from + i)

function item(groups: AuditGroup[], not_found: number[] = []): AuditProposal {
  const base = auditProposal(1)
  return { ...base, payload: { ...base.payload, groups, not_found } }
}
const two = item([
  { spelling: 'Haneyasumi', spellings: ['Haneyasumi'], count: 2, line_ids: [1, 2] },
  { spelling: 'Hayasume', spellings: ['Hayasume', 'Hayasume-san'], count: 2, line_ids: [3, 4] },
])

function show(it: AuditProposal, props: { picked?: string[]; onPick?: (s: string) => void } = {}) {
  return render(<MemoryRouter><Renderings slug="s" item={it} disabled={false} {...props} /></MemoryRouter>)
}
beforeEach(() => vi.restoreAllMocks())

test('shows each rendering with its count and its first example, the spelling forms in bold', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(1), line(3, 'He met Hayasume-san')] } as unknown as LinesPage)
  const { container } = show(two)
  expect(screen.getByRole('heading', { name: 'Renderings' })).toBeInTheDocument()
  expect(await screen.findByText('羽休山1')).toHaveAttribute('lang', 'ja')
  expect(screen.getAllByText('2 lines')).toHaveLength(2)
  expect(screen.getAllByText('Haneyasumi')).toHaveLength(2)
  expect([...container.querySelectorAll('b')].map((b) => b.textContent)).toEqual(['Haneyasumi', 'Hayasume-san'])
  expect(screen.getAllByRole('link', { name: /Open line/ })).toHaveLength(2)
})

test('fetches all first examples in one call', async () => {
  const get = vi.spyOn(api, 'getLines').mockResolvedValue(pageOf(1, 3, 9))
  show(item(two.payload.groups, [9]))
  await screen.findByText('羽休山9')
  expect(get).toHaveBeenCalledTimes(1)
  expect(get).toHaveBeenCalledWith('s', { ids: '1,3,9', limit: 3 })
})

test('Show more loads the next 10 of that rendering and disappears at the end', async () => {
  const all = ids(1, 12)
  const get = vi.spyOn(api, 'getLines').mockResolvedValueOnce(pageOf(1)).mockResolvedValueOnce(pageOf(...ids(2, 10)))
    .mockResolvedValueOnce(pageOf(12))
  show(item([{ spelling: 'Haneyasumi', spellings: ['Haneyasumi'], count: 12, line_ids: all }]))
  await screen.findByText('羽休山1')
  await userEvent.click(screen.getByRole('button', { name: 'Show more' }))
  expect(await screen.findByText('羽休山11')).toBeInTheDocument()
  expect(get).toHaveBeenLastCalledWith('s', { ids: ids(2, 10).join(','), limit: 10 })
  await userEvent.click(screen.getByRole('button', { name: 'Show more' }))
  expect(await screen.findByText('羽休山12')).toBeInTheDocument()
  expect(get).toHaveBeenLastCalledWith('s', { ids: '12', limit: 1 })
  expect(screen.queryByRole('button', { name: 'Show more' })).not.toBeInTheDocument()
  expect(screen.getAllByRole('link', { name: /Open line/ })).toHaveLength(12)
})

test('an id that returns no line leaves the rendering without an example and no error', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue(pageOf(3))
  show(two)
  expect(await screen.findByText('羽休山3')).toBeInTheDocument()
  expect(screen.getAllByRole('link', { name: /Open line/ })).toHaveLength(1)
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('Show more keeps going past ids that return nothing', async () => {
  const all = ids(1, 21)
  const get = vi.spyOn(api, 'getLines').mockResolvedValueOnce(pageOf())
    .mockResolvedValueOnce(pageOf()).mockResolvedValueOnce(pageOf(21))
  show(item([{ spelling: 'Haneyasumi', spellings: ['Haneyasumi'], count: 21, line_ids: all }]))
  await vi.waitFor(() => expect(get).toHaveBeenCalledTimes(1))
  expect(screen.queryAllByRole('link', { name: /Open line/ })).toHaveLength(0)
  await userEvent.click(screen.getByRole('button', { name: 'Show more' }))
  await vi.waitFor(() => expect(get).toHaveBeenCalledTimes(2))
  await userEvent.click(await screen.findByRole('button', { name: 'Show more' }))
  expect(await screen.findByText('羽休山21')).toBeInTheDocument()
  expect(get).toHaveBeenNthCalledWith(1, 's', { ids: '1', limit: 1 })
  expect(get).toHaveBeenNthCalledWith(2, 's', { ids: ids(2, 10).join(','), limit: 10 })
  expect(get).toHaveBeenNthCalledWith(3, 's', { ids: ids(12, 10).join(','), limit: 10 })
  expect(screen.queryByRole('button', { name: 'Show more' })).not.toBeInTheDocument()
})

test('the Not found row is last, muted, with no checkbox', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue(pageOf(1, 3, 9))
  show(item(two.payload.groups, [9, 10]), { picked: [], onPick: () => {} })
  await screen.findByText('羽休山9')
  const rows = screen.getAllByRole('listitem').filter((li) => li.dataset.row)
  expect(rows).toHaveLength(3)
  const last = rows[2]!
  expect(within(last).getByText('Not found')).toBeInTheDocument()
  expect(within(last).getByText('2 lines')).toBeInTheDocument()
  expect(within(last).queryByRole('checkbox')).not.toBeInTheDocument()
  expect(last).toHaveClass('text-muted')
  expect(screen.getAllByRole('checkbox')).toHaveLength(2)
})

test('checkboxes show only with picked, and onPick gets the spelling', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue(pageOf(1, 3))
  const onPick = vi.fn()
  const { unmount } = show(two)
  await screen.findByText('羽休山1')
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument()
  unmount()
  show(two, { picked: ['Hayasume'], onPick })
  await screen.findByText('羽休山1')
  expect(screen.getByRole('checkbox', { name: 'Hayasume' })).toBeChecked()
  expect(screen.getByRole('checkbox', { name: 'Haneyasumi' })).not.toBeChecked()
  await userEvent.click(screen.getByRole('checkbox', { name: 'Haneyasumi' }))
  expect(onPick).toHaveBeenCalledWith('Haneyasumi')
})

test('a failed fetch shows Could not load lines.', async () => {
  vi.spyOn(api, 'getLines').mockRejectedValue(new Error('boom'))
  show(two)
  expect(await screen.findByText('Could not load lines.')).toHaveClass('text-crimson')
  expect(screen.getAllByText('Could not load lines.')).toHaveLength(1)
})

test('a slow first fetch does not wipe lines a Show more already loaded', async () => {
  let release: (p: LinesPage) => void = () => {}
  const get = vi.spyOn(api, 'getLines')
    .mockReturnValueOnce(new Promise<LinesPage>((r) => { release = r }))
    .mockResolvedValueOnce(pageOf(2, 3))
  show(item([{ spelling: 'Haneyasumi', spellings: ['Haneyasumi'], count: 3, line_ids: [1, 2, 3] }]))
  await userEvent.click(screen.getByRole('button', { name: 'Show more' }))
  expect(await screen.findByText('羽休山3')).toBeInTheDocument()
  release(pageOf(1))
  expect(await screen.findByText('羽休山1')).toBeInTheDocument()
  expect(screen.getByText('羽休山2')).toBeInTheDocument()
  expect(screen.getByText('羽休山3')).toBeInTheDocument()
  expect(get).toHaveBeenCalledTimes(2)
})
