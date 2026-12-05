import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import { styleGuideProposal } from '../../test/factories'
import type { ProposalsOut, StyleGuideHistoryItem, StyleGuideHistoryOut } from '../../types'
import { StyleGuideTab } from './StyleGuideTab'

const history = (style_guide: string, cut = 10500): StyleGuideHistoryOut => ({ style_guide, cut, items: [] })
const none = { items: [] } as unknown as ProposalsOut

function mockApi(guide: StyleGuideHistoryOut, proposals: ProposalsOut = none) {
  const getHistory = vi.spyOn(api, 'getStyleGuideHistory').mockResolvedValue(guide)
  const getProposals = vi.spyOn(api, 'getProposals').mockResolvedValue(proposals)
  return { getHistory, getProposals }
}

function Harness() {
  const [reloadKey, setReloadKey] = useState(0)
  return (
    <>
      <button onClick={() => setReloadKey((k) => k + 1)}>tick</button>
      <StyleGuideTab slug="s" reloadKey={reloadKey} onChanged={() => {}} onDirtyChange={() => {}} />
    </>
  )
}

function renderTab() {
  const router = createMemoryRouter([{ path: '/p/:slug/reference', element: <Harness /> }], {
    initialEntries: ['/p/s/reference?tab=style-guide'],
  })
  return render(<RouterProvider router={router} />)
}

beforeEach(() => vi.restoreAllMocks())

test('shows the meter from the history reply', async () => {
  mockApi(history('x'.repeat(8926)))
  renderTab()
  expect(await screen.findByText('8,926 of 10,500 characters')).toBeInTheDocument()
})

test('the meter turns crimson at the limit', async () => {
  mockApi(history('x'.repeat(10500)))
  renderTab()
  expect(await screen.findByText('10,500 of 10,500 characters')).toHaveClass('text-crimson')
})

test('the meter stays muted below the limit', async () => {
  mockApi(history('x'.repeat(10)))
  renderTab()
  expect(await screen.findByText('10 of 10,500 characters')).not.toHaveClass('text-crimson')
})

test('shows the guide text', async () => {
  mockApi(history('Keep honorifics.\n\nUse present tense.'))
  renderTab()
  expect(await screen.findByText('Keep honorifics.')).toBeInTheDocument()
  expect(screen.getByText('Use present tense.')).toBeInTheDocument()
})

test('a failed load shows Retry, and Retry loads again', async () => {
  const { getHistory } = mockApi(history('Guide'))
  getHistory.mockRejectedValueOnce(new Error('down'))
  renderTab()
  expect(await screen.findByText('Could not load the style guide.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
  expect(await screen.findByText('Guide')).toBeInTheDocument()
  expect(getHistory).toHaveBeenCalledTimes(2)
})

test('a poll tick re-reads the history', async () => {
  const { getHistory } = mockApi(history('Guide'))
  renderTab()
  await screen.findByText('Guide')
  expect(getHistory).toHaveBeenCalledTimes(1)
  getHistory.mockResolvedValue(history('Guide two'))
  await userEvent.click(screen.getByRole('button', { name: 'tick' }))
  expect(await screen.findByText('Guide two')).toBeInTheDocument()
  expect(getHistory).toHaveBeenCalledTimes(2)
})

test('asks for the open proposals of the style guide', async () => {
  const { getProposals } = mockApi(history('Guide'), { items: [styleGuideProposal(3)] } as unknown as ProposalsOut)
  renderTab()
  await screen.findByText('Guide')
  expect(getProposals).toHaveBeenCalledWith('s', 'style_guide')
})

const versionItem = (id: number, over: Partial<Extract<StyleGuideHistoryItem, { type: 'version' }>> = {}): StyleGuideHistoryItem => ({
  type: 'version', id, event: 'accept', label: `Version ${id}`, who: 'you', at: '2026-12-02T10:00:00', added: [], removed: [],
  current: false, restored_from_at: null, ...over,
})
const withItems = (items: StyleGuideHistoryItem[]): StyleGuideHistoryOut => ({ ...history('Guide'), items })
const rejectedItem: StyleGuideHistoryItem = { type: 'rejected', proposal_id: 7, label: 'Addition rejected', who: 'you', at: '2026-12-03T10:00:00', rules: ['- x'] }

test('Restore on a version posts and re-reads', async () => {
  const { getHistory } = mockApi(withItems([versionItem(2, { current: true }), versionItem(1)]))
  const restore = vi.spyOn(api, 'restoreStyleGuideVersion').mockResolvedValue({ style_guide: 'Guide', items: [] })
  renderTab()
  const row = (await screen.findByText('Version 1')).closest('li') as HTMLElement
  await userEvent.click(within(row).getByRole('button', { name: 'Restore' }))
  expect(restore).toHaveBeenCalledWith('s', 1)
  await vi.waitFor(() => expect(getHistory).toHaveBeenCalledTimes(2))
})

test('Restore on a rejected addition posts the proposal restore', async () => {
  const { getHistory } = mockApi(withItems([rejectedItem, versionItem(1, { current: true })]))
  const restore = vi.spyOn(api, 'restoreProposal').mockResolvedValue({} as never)
  renderTab()
  const row = (await screen.findByText('Addition rejected')).closest('li') as HTMLElement
  await userEvent.click(within(row).getByRole('button', { name: 'Restore' }))
  expect(restore).toHaveBeenCalledWith('s', 7)
  await vi.waitFor(() => expect(getHistory).toHaveBeenCalledTimes(2))
})

test("a 409 on a rejected restore shows the server's detail and History is unchanged", async () => {
  mockApi(withItems([rejectedItem, versionItem(1, { current: true })]))
  vi.spyOn(api, 'restoreProposal').mockRejectedValue(new api.ApiError(409, { detail: 'Another addition is waiting.' }))
  renderTab()
  const row = (await screen.findByText('Addition rejected')).closest('li') as HTMLElement
  await userEvent.click(within(row).getByRole('button', { name: 'Restore' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Another addition is waiting.')
  expect(screen.getByText('Addition rejected')).toBeInTheDocument()
  expect(screen.getByText('Version 1')).toBeInTheDocument()
})
