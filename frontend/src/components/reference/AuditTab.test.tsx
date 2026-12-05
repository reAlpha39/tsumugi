import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import { auditProposal } from '../../test/factories'
import type { AuditOut, AuditProposal } from '../../types'
import { AuditTab } from './AuditTab'

const auditOut = (items: AuditProposal[]) => ({ job: null, counts: { waiting: 0, accepted: 0, declined: 0, rejected: 0 }, items }) as AuditOut
const waiting = (id: number, key: string) => auditProposal(id, { key })
const accepted = (id: number, key: string) => auditProposal(id, { key, status: 'accepted' })

function mockAudit(items: AuditProposal[]) {
  return vi.spyOn(api, 'getAudit').mockResolvedValue(auditOut(items))
}

function Harness() {
  const [key, setKey] = useState(0)
  return (
    <>
      <button onClick={() => setKey((k) => k + 1)}>reload</button>
      <AuditTab slug="s" reloadKey={key} onChanged={() => {}} onDirtyChange={() => {}} />
    </>
  )
}
function renderTab(entry = '/p/s/reference?tab=audit') {
  const router = createMemoryRouter([{ path: '/p/:slug/reference', element: <Harness /> }], { initialEntries: [entry] })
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
