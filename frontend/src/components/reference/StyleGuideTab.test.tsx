import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import { styleGuideProposal } from '../../test/factories'
import type { ProposalsOut, StyleGuideHistoryItem, StyleGuideHistoryOut, StyleGuideProposal } from '../../types'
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

const addition = (id: number, over: Partial<StyleGuideProposal> = {}) =>
  styleGuideProposal(id, { payload: { rules: ['- Keep honorifics.'], sample_line_ids: [38] }, ...over })
const withProposals = (...items: StyleGuideProposal[]) => ({ items }) as unknown as ProposalsOut

test('Add to guide accepts, the box leaves and the added line is highlighted', async () => {
  const { getHistory, getProposals } = mockApi(history('Project rules\n- Use present tense.'), withProposals(addition(4)))
  const accept = vi.spyOn(api, 'acceptProposal').mockResolvedValue({} as never)
  renderTab()
  await userEvent.click(await screen.findByRole('button', { name: 'Add to guide' }))
  expect(accept).toHaveBeenCalledWith('s', 4, undefined)
  getHistory.mockResolvedValue(history('Project rules\n- Use present tense.\n- Keep honorifics.'))
  getProposals.mockResolvedValue(withProposals())
  const added = await screen.findByText('- Keep honorifics.', { selector: '.ref-arrived' })
  expect(added).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Add to guide' })).toBeNull()
})

test('the highlight shows even when the re-read lands after the highlight time', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  try {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    const { getHistory, getProposals } = mockApi(history('Project rules'), withProposals(addition(4)))
    vi.spyOn(api, 'acceptProposal').mockResolvedValue({} as never)
    let land: (h: StyleGuideHistoryOut) => void = () => {}
    renderTab()
    const add = await screen.findByRole('button', { name: 'Add to guide' })
    getHistory.mockImplementationOnce(() => new Promise((resolve) => { land = resolve }))
    getProposals.mockResolvedValue(withProposals())
    await user.click(add)
    await vi.advanceTimersByTimeAsync(3000)
    await vi.waitFor(() => expect(getHistory).toHaveBeenCalledTimes(2))
    land(history('Project rules\n- Keep honorifics.'))
    expect(await screen.findByText('- Keep honorifics.', { selector: '.ref-arrived' })).toBeInTheDocument()
  } finally {
    vi.useRealTimers()
  }
})

test("a 409 over the limit keeps the box and shows the server's text", async () => {
  mockApi(history('Guide'), withProposals(addition(4)))
  vi.spyOn(api, 'acceptProposal').mockRejectedValue(new api.ApiError(409, { detail: 'The guide would pass 10,500 characters.' }))
  renderTab()
  await userEvent.click(await screen.findByRole('button', { name: 'Add to guide' }))
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('The guide would pass 10,500 characters.')
  expect(alert.closest('.ref-leaving')).toBeNull()
  expect(screen.getByRole('button', { name: 'Add to guide' })).toBeEnabled()
  expect(screen.getByText('- Keep honorifics.')).toBeInTheDocument()
})

test('a refused Edit then add keeps the typed draft', async () => {
  mockApi(history('Guide'), withProposals(addition(4)))
  vi.spyOn(api, 'acceptProposal').mockRejectedValue(new api.ApiError(422, { detail: 'Too long.' }))
  renderTab()
  await userEvent.click(await screen.findByRole('button', { name: 'Edit, then add' }))
  const box = screen.getByRole('textbox', { name: 'Rule' })
  await userEvent.type(box, '{enter}- Never explain jokes.')
  await userEvent.click(screen.getByRole('button', { name: 'Add' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Too long.')
  expect(screen.getByRole('textbox', { name: 'Rule' })).toHaveValue('- Keep honorifics.\n- Never explain jokes.')
})

test('Reject rejects and the box leaves', async () => {
  const { getProposals } = mockApi(history('Guide'), withProposals(addition(4)))
  const reject = vi.spyOn(api, 'rejectProposal').mockResolvedValue({} as never)
  renderTab()
  await userEvent.click(await screen.findByRole('button', { name: 'Reject' }))
  expect(reject).toHaveBeenCalledWith('s', 4)
  getProposals.mockResolvedValue(withProposals())
  await vi.waitFor(() => expect(screen.queryByRole('button', { name: 'Reject' })).toBeNull())
})

test('with two waiting additions the lower id shows', async () => {
  mockApi(history('Guide'), withProposals(
    addition(9, { payload: { rules: ['- Nine.'], sample_line_ids: [] } }),
    addition(5, { status: 'flagged', payload: { rules: ['- Five.'], sample_line_ids: [] } }),
    addition(2, { status: 'accepted', payload: { rules: ['- Two.'], sample_line_ids: [] } }),
  ))
  renderTab()
  expect(await screen.findByText('- Five.')).toBeInTheDocument()
  expect(screen.queryByText('- Nine.')).toBeNull()
  expect(screen.queryByText('- Two.')).toBeNull()
})

test('a failed History Restore shows its error under the top row, not in the addition', async () => {
  mockApi(withItems([versionItem(2, { current: true }), versionItem(1)]), withProposals(addition(4)))
  vi.spyOn(api, 'restoreStyleGuideVersion').mockRejectedValue(new api.ApiError(422, { detail: 'Nope.' }))
  renderTab()
  const row = (await screen.findByText('Version 1')).closest('li') as HTMLElement
  await userEvent.click(within(row).getByRole('button', { name: 'Restore' }))
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('Nope.')
  expect(screen.getByRole('region', { name: 'Style guide' })).toContainElement(alert)
  expect(alert.closest('.border-need-line')).toBeNull()
})
