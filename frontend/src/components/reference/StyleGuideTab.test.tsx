import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useRef, useState } from 'react'
import { createMemoryRouter, RouterProvider, useBlocker } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import { deferred } from '../../test/deferred'
import { contextProposal, styleGuideProposal } from '../../test/factories'
import type { Proposal, ProposalsOut, StyleGuideHistoryItem, StyleGuideHistoryOut, StyleGuideProposal } from '../../types'
import { StyleGuideTab } from './StyleGuideTab'
import { loaded } from '../../test/loaded'
import { findToast, mountToaster } from '../../test/toast'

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

test('asks for the open proposals of the style guide and the context', async () => {
  const { getProposals } = mockApi(history('Guide'), { items: [styleGuideProposal(3)] } as unknown as ProposalsOut)
  renderTab()
  await screen.findByText('Guide')
  expect(getProposals).toHaveBeenCalledWith('s', 'style_guide')
  expect(getProposals).toHaveBeenCalledWith('s', 'context')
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
  expect(await findToast()).toHaveTextContent('Another addition is waiting.')
  expect(screen.getByText('Addition rejected')).toBeInTheDocument()
  expect(screen.getByText('Version 1')).toBeInTheDocument()
})

const addition = (id: number, over: Partial<StyleGuideProposal> = {}) =>
  styleGuideProposal(id, { payload: { rules: ['- Keep honorifics.'], sample_line_ids: [38] }, ...over })
const withProposals = (...items: Proposal[]) => ({ items }) as unknown as ProposalsOut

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
  const alert = await findToast()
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
  expect(await findToast()).toHaveTextContent('Too long.')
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

test('a failed History Restore shows its error as a toast', async () => {
  mockApi(withItems([versionItem(2, { current: true }), versionItem(1)]), withProposals(addition(4)))
  vi.spyOn(api, 'restoreStyleGuideVersion').mockRejectedValue(new api.ApiError(422, { detail: 'Nope.' }))
  renderTab()
  const row = (await screen.findByText('Version 1')).closest('li') as HTMLElement
  await userEvent.click(within(row).getByRole('button', { name: 'Restore' }))
  const alert = await findToast()
  expect(alert).toHaveTextContent('Nope.')
})

const editBox = () => screen.getByRole('textbox', { name: 'Style guide' })

test('Edit hides the Edit button and shows the text box', async () => {
  mockApi(history('Guide'))
  renderTab()
  await loaded()
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  expect(screen.queryByRole('button', { name: 'Edit' })).toBeNull()
  expect(editBox()).toHaveValue('Guide')
})

test('Save patches the project, leaves Edit and re-reads', async () => {
  const { getHistory } = mockApi(history('Guide'))
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue({} as never)
  renderTab()
  await loaded()
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  await userEvent.type(editBox(), ' More.')
  getHistory.mockResolvedValue(history('Guide More.'))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(update).toHaveBeenCalledWith('s', { style_guide: 'Guide More.' })
  expect(await screen.findByText('Guide More.')).toBeInTheDocument()
  expect(screen.queryByRole('textbox', { name: 'Style guide' })).toBeNull()
  expect(screen.getByRole('button', { name: 'Edit' })).toBeInTheDocument()
  expect(getHistory).toHaveBeenCalledTimes(2)
})

test('Cancel leaves Edit without saving', async () => {
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue({} as never)
  mockApi(history('Guide'))
  renderTab()
  await loaded()
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  await userEvent.type(editBox(), 'x')
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(screen.queryByRole('textbox', { name: 'Style guide' })).toBeNull()
  expect(screen.getByText('Guide')).toBeInTheDocument()
  expect(update).not.toHaveBeenCalled()
})

test('a failed save keeps the draft in Edit and shows the error as a toast', async () => {
  mockApi(history('Guide'))
  vi.spyOn(api, 'updateProject').mockRejectedValue(new api.ApiError(422, { detail: 'Not saved.' }))
  renderTab()
  await loaded()
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  await userEvent.type(editBox(), ' More.')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  const alert = await findToast()
  expect(alert).toHaveTextContent('Not saved.')
  expect(editBox()).toHaveValue('Guide More.')
})

test('a poll tick while editing keeps the draft', async () => {
  const { getHistory } = mockApi(history('Guide'))
  renderTab()
  await loaded()
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  await userEvent.type(editBox(), ' More.')
  getHistory.mockResolvedValue(history('Guide changed elsewhere'))
  await userEvent.click(screen.getByRole('button', { name: 'tick' }))
  await vi.waitFor(() => expect(getHistory).toHaveBeenCalledTimes(2))
  expect(editBox()).toHaveValue('Guide More.')
})

test("while editing, the addition's buttons and every Restore are disabled", async () => {
  mockApi(withItems([versionItem(2, { current: true }), versionItem(1)]), withProposals(addition(4)))
  renderTab()
  await loaded()
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  for (const name of ['Add to guide', 'Edit, then add', 'Reject']) expect(screen.getByRole('button', { name })).toBeDisabled()
  const row = screen.getByText('Version 1').closest('li') as HTMLElement
  expect(within(row).getByRole('button', { name: 'Restore' })).toBeDisabled()
})

test("an open Edit, then add draft stays as typed while the guide is edited", async () => {
  mockApi(history('Guide'), withProposals(addition(4)))
  renderTab()
  await userEvent.click(await screen.findByRole('button', { name: 'Edit, then add' }))
  await userEvent.type(screen.getByRole('textbox', { name: 'Rule' }), ' Extra.')
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(screen.getByRole('textbox', { name: 'Rule' })).toHaveValue('- Keep honorifics. Extra.')
  expect(screen.getByRole('button', { name: 'Add' })).toBeDisabled()
})

test('while editing, the meter counts the draft and turns crimson past the limit; Save stays allowed', async () => {
  mockApi(history('x'.repeat(10), 12))
  renderTab()
  await loaded()
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  expect(screen.getByText('10 of 12 characters')).not.toHaveClass('text-crimson')
  await userEvent.type(editBox(), 'yyy')
  expect(screen.getByText('13 of 12 characters')).toHaveClass('text-crimson')
  expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled()
})

test('a highlight left by an earlier Accept does not flash after a later Save', async () => {
  const { getHistory, getProposals } = mockApi(history('Project rules\n- Keep honorifics.'), withProposals(addition(4)))
  vi.spyOn(api, 'acceptProposal').mockResolvedValue({} as never)
  vi.spyOn(api, 'updateProject').mockResolvedValue({} as never)
  renderTab()
  await userEvent.click(await screen.findByRole('button', { name: 'Add to guide' }))
  getProposals.mockResolvedValue(withProposals())
  await vi.waitFor(() => expect(getHistory).toHaveBeenCalledTimes(2)) // same text: no highlight yet
  await vi.waitFor(() => expect(screen.queryByRole('button', { name: 'Add to guide' })).toBeNull())
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.type(editBox(), '{enter}- New.')
  getHistory.mockResolvedValue(history('Project rules\n- Keep honorifics.\n- New.'))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByText('- New.')).toBeInTheDocument()
  expect(document.querySelector('.ref-arrived')).toBeNull()
})

function GuardedRoot() {
  const dirty = useRef(false)
  const blocker = useBlocker(({ currentLocation: x, nextLocation: y }) => dirty.current && x.search !== y.search)
  const onDirtyChange = (d: boolean) => {
    dirty.current = d
  }
  return (
    <>
      {blocker.state === 'blocked' && <p role="alertdialog">Leave?</p>}
      <StyleGuideTab slug="s" reloadKey={0} onChanged={() => {}} onDirtyChange={onDirtyChange} />
    </>
  )
}

test('leaving the page while editing asks first; a clean Edit does not', async () => {
  mockApi(history('Guide'))
  const router = createMemoryRouter([{ path: '/p/:slug/reference', element: <GuardedRoot /> }], { initialEntries: ['/p/s/reference?tab=style-guide'] })
  render(<RouterProvider router={router} />)
  await loaded()
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  await router.navigate('/p/s/reference?tab=glossary')
  expect(screen.queryByRole('alertdialog')).toBeNull() // opened, untouched: nothing to lose
  await router.navigate('/p/s/reference?tab=style-guide')
  await userEvent.type(editBox(), 'x')
  await router.navigate('/p/s/reference?tab=glossary')
  expect(await screen.findByRole('alertdialog')).toBeInTheDocument()
  expect(router.state.location.search).toBe('?tab=style-guide')
})

test('Save clears the guard before it leaves Edit', async () => {
  mockApi(history('Guide'))
  vi.spyOn(api, 'updateProject').mockResolvedValue({} as never)
  const dirty = vi.fn()
  const router = createMemoryRouter(
    [{ path: '/p/:slug/reference', element: <StyleGuideTab slug="s" reloadKey={0} onChanged={() => {}} onDirtyChange={dirty} /> }],
    { initialEntries: ['/p/s/reference'] },
  )
  render(<RouterProvider router={router} />)
  await loaded()
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  await userEvent.type(editBox(), 'x')
  expect(dirty).toHaveBeenLastCalledWith(true)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await vi.waitFor(() => expect(screen.queryByRole('textbox', { name: 'Style guide' })).toBeNull())
  expect(dirty).toHaveBeenLastCalledWith(false)
})

beforeEach(mountToaster)

test('a waiting context proposal shows above the guide', async () => {
  mockApi(history('Context: A romance game.'), withProposals(contextProposal(8)))
  renderTab()
  const accept = await screen.findByRole('button', { name: 'Accept' })
  expect(screen.getByText('A romance game.', { selector: '.line-through' })).toBeInTheDocument()
  const guide = screen.getByText('Context: A romance game.')
  expect(accept.compareDocumentPosition(guide) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
})

test('only the oldest open context proposal shows', async () => {
  mockApi(history('Guide'), withProposals(contextProposal(9, { payload: { text: 'Later.', replaces: '', sample_line_ids: [] } }), contextProposal(8)))
  renderTab()
  await screen.findByRole('button', { name: 'Accept' })
  expect(screen.getAllByRole('button', { name: 'Accept' })).toHaveLength(1)
  expect(screen.getByText(/A school romance set in a seaside town\./)).toBeInTheDocument()
})

test('accepting it reloads the guide', async () => {
  const { getHistory, getProposals } = mockApi(history('Context: A romance game.'), withProposals(contextProposal(8)))
  const accept = vi.spyOn(api, 'acceptProposal').mockResolvedValue({} as never)
  renderTab()
  await userEvent.click(await screen.findByRole('button', { name: 'Accept' }))
  expect(accept).toHaveBeenCalledWith('s', 8, undefined)
  getHistory.mockResolvedValue(history('Context: New.'))
  getProposals.mockResolvedValue(withProposals())
  expect(await screen.findByText('Context: New.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Accept' })).toBeNull()
})

test('Edit then accept on a context proposal sends the edited text', async () => {
  mockApi(history('Guide'), withProposals(contextProposal(8)))
  const accept = vi.spyOn(api, 'acceptProposal').mockResolvedValue({} as never)
  renderTab()
  await userEvent.click(await screen.findByRole('button', { name: 'Edit then accept' }))
  const box = screen.getByRole('textbox', { name: 'Context' })
  await userEvent.clear(box)
  await userEvent.type(box, 'Mine.')
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(accept).toHaveBeenCalledWith('s', 8, { text: 'Mine.' })
})

test('Reject on a context proposal rejects it', async () => {
  mockApi(history('Guide'), withProposals(contextProposal(8)))
  const reject = vi.spyOn(api, 'rejectProposal').mockResolvedValue({} as never)
  renderTab()
  const box = (await screen.findByRole('button', { name: 'Accept' })).closest('div.border-need-line') as HTMLElement
  await userEvent.click(within(box).getByRole('button', { name: 'Reject' }))
  expect(reject).toHaveBeenCalledWith('s', 8)
})

test('Edit on the whole guide locks the context buttons', async () => {
  mockApi(history('Guide'), withProposals(contextProposal(8)))
  renderTab()
  await screen.findByRole('button', { name: 'Accept' })
  await userEvent.click(screen.getByRole('button', { name: 'Edit', exact: true }))
  expect(screen.getByRole('button', { name: 'Accept' })).toBeDisabled()
})

test('Edit waits while an addition is accepted: its box would open on the guide without the new rule', async () => {
  const { getHistory, getProposals } = mockApi(history('Project rules'), withProposals(addition(4)))
  const answer = deferred<Proposal>()
  vi.spyOn(api, 'acceptProposal').mockReturnValue(answer.promise)
  renderTab()
  await userEvent.click(await screen.findByRole('button', { name: 'Add to guide' }))
  expect(screen.getByRole('button', { name: 'Edit' })).toBeDisabled()
  getHistory.mockResolvedValue(history('Project rules\n- Keep honorifics.'))
  getProposals.mockResolvedValue(withProposals())
  await act(async () => answer.resolve({} as never))
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Edit' })).toBeEnabled())
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(editBox()).toHaveValue('Project rules\n- Keep honorifics.')
})

test('the text box waits while the guide is saved, and a refused save gives it back with the text', async () => {
  mockApi(history('Guide'))
  const answer = deferred<never>()
  vi.spyOn(api, 'updateProject').mockReturnValue(answer.promise)
  renderTab()
  await loaded()
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  await userEvent.type(editBox(), ' More.')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(editBox()).toBeDisabled()
  await act(async () => answer.reject(new api.ApiError(409, { detail: 'No.' })))
  await vi.waitFor(() => expect(editBox()).toBeEnabled())
  expect(editBox()).toHaveValue('Guide More.')
})
