import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import { ApiError } from '../../services/api'
import { auditProposal } from '../../test/factories'
import type { AuditOut, AuditProposal } from '../../types'
import { AuditTab } from './AuditTab'
import { loaded } from '../../test/loaded'
import { findToast, mountToaster } from '../../test/toast'

const auditOut = (items: AuditProposal[]) => ({ job: null, counts: { waiting: 0, accepted: 0, declined: 0, rejected: 0 }, items }) as AuditOut
const waiting = (id: number, key: string) => auditProposal(id, { key })
const accepted = (id: number, key: string) => auditProposal(id, { key, status: 'accepted' })

function mockAudit(items: AuditProposal[]) {
  return vi.spyOn(api, 'getAudit').mockResolvedValue(auditOut(items))
}

function Harness({ dirty }: { dirty: (dirty: boolean) => void }) {
  const [key, setKey] = useState(0)
  return (
    <>
      <button onClick={() => setKey((k) => k + 1)}>reload</button>
      <AuditTab slug="s" reloadKey={key} onChanged={() => {}} onDirtyChange={dirty} />
    </>
  )
}
function renderTab(entry = '/p/s/reference?tab=audit', dirty: (dirty: boolean) => void = () => {}) {
  const router = createMemoryRouter([{ path: '/p/:slug/reference', element: <Harness dirty={dirty} /> }], { initialEntries: [entry] })
  render(<RouterProvider router={router} />)
  return router
}

beforeEach(() => vi.restoreAllMocks())
afterEach(() => vi.useRealTimers())

test('opens the first waiting row when no item is in the URL', async () => {
  mockAudit([accepted(1, '天秤'), waiting(2, '羽休山'), waiting(3, '莉亜')])
  const router = renderTab()
  expect(await screen.findByRole('button', { name: /羽休山/ })).toHaveAttribute('aria-current', 'true')
  expect(within(screen.getByRole('region', { name: 'Audit detail' })).getByText('羽休山')).toBeInTheDocument()
  expect(router.state.location.search).toBe('?tab=audit')
})

test('with nothing waiting the first row opens', async () => {
  mockAudit([accepted(1, '天秤')])
  renderTab()
  expect(await screen.findByRole('button', { name: /天秤/ })).toHaveAttribute('aria-current', 'true')
})

test('a click sets ?item=a<id>', async () => {
  mockAudit([waiting(2, '羽休山'), waiting(3, '莉亜')])
  const router = renderTab()
  await userEvent.click(await screen.findByRole('button', { name: /莉亜/ }))
  expect(router.state.location.search).toBe('?tab=audit&item=a3')
  expect(screen.getByRole('button', { name: /莉亜/ })).toHaveAttribute('aria-current', 'true')
})

test('j moves to the next row', async () => {
  mockAudit([waiting(2, '羽休山'), waiting(3, '莉亜')])
  const router = renderTab()
  await screen.findByRole('button', { name: /羽休山/ })
  await userEvent.keyboard('j')
  expect(router.state.location.search).toBe('?tab=audit&item=a3')
})

test('a new row from a poll gets the arrived highlight', async () => {
  vi.useFakeTimers()
  const get = mockAudit([waiting(2, '羽休山')])
  renderTab()
  await act(() => vi.advanceTimersByTimeAsync(0))
  expect(screen.getByRole('button', { name: /羽休山/ })).not.toHaveClass('ref-arrived')
  get.mockResolvedValue(auditOut([waiting(2, '羽休山'), waiting(3, '莉亜')]))
  await act(async () => screen.getByText('reload').click())
  await act(() => vi.advanceTimersByTimeAsync(0))
  expect(screen.getByRole('button', { name: /莉亜/ })).toHaveClass('ref-arrived')
  expect(screen.getByRole('button', { name: /羽休山/ })).not.toHaveClass('ref-arrived')
})

test('on a phone the detail has Back to list, which clears the item', async () => {
  mockAudit([waiting(2, '羽休山')])
  const router = renderTab('/p/s/reference?tab=audit&item=a2')
  await userEvent.click(await screen.findByRole('button', { name: 'Back to list' }))
  expect(router.state.location.search).toBe('?tab=audit')
})

test('the detail heading is a Pair with the Japanese key in lang ja', async () => {
  mockAudit([waiting(2, '羽休山')])
  renderTab()
  await loaded()
  const detail = await screen.findByRole('region', { name: 'Audit detail' })
  expect(within(detail).getByText('Japanese')).toBeInTheDocument()
  expect(within(detail).getByText('羽休山')).toHaveAttribute('lang', 'ja')
})

test('a failed load offers Retry', async () => {
  vi.spyOn(api, 'getAudit').mockRejectedValue(new Error('down'))
  renderTab()
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the audit.')
  expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument()
})

describe('writes', () => {
  beforeEach(() => {
    vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] } as never)
  })

  test('accepting a waiting term moves to the next waiting row and highlights the accepted row', async () => {
    const get = mockAudit([waiting(2, '羽休山'), waiting(3, '莉亜')])
    const accept = vi.spyOn(api, 'acceptProposal').mockResolvedValue({} as never)
    const router = renderTab()
    await screen.findByRole('button', { name: /羽休山/ })
    await userEvent.click(screen.getByRole('checkbox', { name: 'Haneyasumi' }))
    get.mockResolvedValue(auditOut([auditProposal(2, { key: '羽休山', status: 'accepted' }), waiting(3, '莉亜')]))
    await userEvent.click(screen.getByRole('button', { name: 'Use as fixed' }))
    expect(accept).toHaveBeenCalledWith('s', 2, { english: 'Haneyasumi', kind: 'fixed' })
    await waitFor(() => expect(router.state.location.search).toBe('?tab=audit&item=a3'))
    expect(await screen.findByRole('button', { name: /羽休山/ })).toHaveClass('ref-arrived')
  })

  test('Not a term moves the row to Rejected', async () => {
    const get = mockAudit([waiting(2, '羽休山'), waiting(3, '莉亜')])
    const reject = vi.spyOn(api, 'rejectProposal').mockResolvedValue({} as never)
    const router = renderTab('/p/s/reference?tab=audit&item=a3')
    await screen.findByRole('button', { name: /莉亜/ })
    get.mockResolvedValue(auditOut([waiting(2, '羽休山'), auditProposal(3, { key: '莉亜', status: 'rejected' })]))
    await userEvent.click(screen.getByRole('button', { name: 'Not a term' }))
    expect(reject).toHaveBeenCalledWith('s', 3)
    await waitFor(() => expect(router.state.location.search).toBe('?tab=audit&item=a2'))
    expect(await screen.findByText('Rejected 1')).toBeInTheDocument()
  })

  test("a 409 on accept shows the server's text and keeps the ticks", async () => {
    mockAudit([waiting(2, '羽休山')])
    vi.spyOn(api, 'acceptProposal').mockRejectedValue(new ApiError(409, { detail: 'Someone settled this term.' }))
    renderTab()
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Haneyasumi' }))
    await userEvent.click(screen.getByRole('button', { name: 'Use as fixed' }))
    expect(await findToast()).toHaveTextContent('Someone settled this term.')
    await waitFor(() => expect(screen.getByRole('checkbox', { name: 'Haneyasumi' })).toBeChecked())
  })

  test('Roll back re-reads and the row lands in Waiting with the highlight', async () => {
    const get = mockAudit([accepted(2, '羽休山')])
    const rollback = vi.spyOn(api, 'rollbackProposal').mockResolvedValue({} as never)
    renderTab('/p/s/reference?tab=audit&item=a2')
    const button = await screen.findByRole('button', { name: 'Roll back' })
    get.mockResolvedValue(auditOut([waiting(2, '羽休山')]))
    await userEvent.click(button)
    expect(rollback).toHaveBeenCalledWith('s', 2)
    expect(await screen.findByText('Waiting for you 1')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /羽休山/ })).toHaveClass('ref-arrived')
  })
})

beforeEach(mountToaster)

// Ticks are work too: they count as unsaved until the term is answered.
test('ticks count as unsaved, and stay while a search leaves their row out', async () => {
  mockAudit([waiting(2, '羽休山'), waiting(3, '莉亜')])
  const dirty = vi.fn()
  renderTab(undefined, dirty)
  const tick = () => screen.getByRole('checkbox', { name: 'Haneyasumi' })
  await userEvent.click(await screen.findByRole('checkbox', { name: 'Haneyasumi' }))
  expect(dirty).toHaveBeenLastCalledWith(true)
  await userEvent.type(screen.getByRole('searchbox'), '莉亜')
  expect(screen.queryByRole('button', { name: /羽休山/ })).not.toBeInTheDocument()
  expect(tick()).toBeChecked()
  await userEvent.click(tick())
  expect(dirty).toHaveBeenLastCalledWith(false)
  expect(screen.getByRole('button', { name: /莉亜/ })).toHaveAttribute('aria-current', 'true')
})

test.each(['Use as fixed', 'Not a term'])('%s with ticks reports them settled before it moves on', async (name) => {
  mockAudit([waiting(2, '羽休山'), waiting(3, '莉亜')])
  vi.spyOn(api, 'acceptProposal').mockResolvedValue(accepted(2, '羽休山'))
  vi.spyOn(api, 'rejectProposal').mockResolvedValue(auditProposal(2, { key: '羽休山', status: 'rejected' }))
  const calls: string[] = []
  const router = renderTab(undefined, (d) => calls.push(`dirty:${d}`))
  router.subscribe((state) => calls.push(`url:${state.location.search}`))
  await userEvent.click(await screen.findByRole('checkbox', { name: 'Haneyasumi' }))
  expect(calls.at(-1)).toBe('dirty:true')
  await userEvent.click(screen.getByRole('button', { name }))
  await waitFor(() => expect(router.state.location.search).toBe('?tab=audit&item=a3'))
  expect(calls[calls.indexOf('url:?tab=audit&item=a3') - 1]).toBe('dirty:false')
})
