import { act, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '../services/api'
import { ApiError } from '../services/api'
import { characterProposal, prepareJob, proposal, proposalsOut, styleGuideProposal } from '../test/factories'
import type { AuditOut, ProposalsOut } from '../types'
import { AssistantProvider } from '../components/assistant/AssistantProvider'
import { useAssistant } from '../components/assistant/assistantContext'
import { SetupPage } from './SetupPage'

interface Deferred<T> {
  promise: Promise<T>
  resolve: (value: T) => void
}

function deferred<T>(): Deferred<T> {
  let resolve!: (value: T) => void
  const promise = new Promise<T>((r) => {
    resolve = r
  })
  return { promise, resolve }
}

const noAudit: AuditOut = { job: null, counts: { waiting: 0, accepted: 0, declined: 0, rejected: 0 }, items: [] }

describe('SetupPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    vi.spyOn(api, 'getPendingForms').mockResolvedValue([])
    vi.spyOn(api, 'getEntryFlags').mockResolvedValue([])
    vi.spyOn(api, 'getGlossary').mockResolvedValue([])
    vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
    vi.spyOn(api, 'getAudit').mockResolvedValue(noAudit)
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('lists pending proposals by default and the chips show counts', async () => {
    const p1 = proposal(1, { status: 'pending', key: '秤事1' })
    const p2 = proposal(2, { status: 'accepted', key: '秤事2' })
    const p3 = proposal(3, { status: 'rejected', key: '秤事3' })
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([p1, p2, p3]))

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    expect(await screen.findByRole('region', { name: 'Queue' })).toBeInTheDocument()
    expect(api.getProposals).toHaveBeenCalledWith('s', 'glossary')

    // Tab strip shows Glossary with pending count
    const glossaryTab = screen.getByRole('tab', { name: /glossary/i })
    expect(glossaryTab).toBeInTheDocument()
    expect(within(glossaryTab).getByText('1')).toBeInTheDocument()

    // Filter chips
    const pendingChip = screen.getByRole('button', { name: /pending 1/i })
    const acceptedChip = screen.getByRole('button', { name: /accepted 1/i })
    const rejectedChip = screen.getByRole('button', { name: /rejected 1/i })
    expect(pendingChip).toBeInTheDocument()
    expect(acceptedChip).toBeInTheDocument()
    expect(rejectedChip).toBeInTheDocument()

    // Queue lists pending proposals by default
    const queue = screen.getByRole('region', { name: 'Queue' })
    expect(within(queue).getByText('秤事1')).toBeInTheDocument()
    expect(within(queue).queryByText('秤事2')).toBeNull()
    expect(within(queue).queryByText('秤事3')).toBeNull()

    // Detail pane shows the selected pending proposal
    expect(screen.getByRole('region', { name: 'Proposal detail' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 3, name: '秤事1' })).toBeInTheDocument()
  })

  const liveAccepted = (id: number, key: string, state: 'same' | 'edited') => {
    const base = proposal(id, { key, status: 'accepted' })
    return { ...base, payload: { ...base.payload, live: { state } } } as ReturnType<typeof proposal>
  }

  it('the Edited since chip counts and lists only edited accepted proposals', async () => {
    const edited = liveAccepted(1, '編集済み', 'edited')
    const same = liveAccepted(2, '同じ', 'same')
    const pending = proposal(3, { key: '保留', status: 'pending' })
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([edited, same, pending]))

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await userEvent.click(await screen.findByRole('button', { name: /edited since 1/i }))
    const queue = screen.getByRole('region', { name: 'Queue' })
    expect(within(queue).getByText('編集済み')).toBeInTheDocument()
    expect(within(queue).queryByText('同じ')).toBeNull()
    expect(within(queue).queryByText('保留')).toBeNull()
  })

  it('the Characters tab has no Edited since chip and drops that filter', async () => {
    const edited = liveAccepted(1, '編集済み', 'edited')
    const person = characterProposal(2, { status: 'accepted' })
    vi.spyOn(api, 'getProposals').mockImplementation(async (_slug, kind) =>
      proposalsOut(kind === 'character' ? [person] : [edited]),
    )

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await userEvent.click(await screen.findByRole('button', { name: /edited since 1/i }))
    await userEvent.click(screen.getByRole('tab', { name: /characters/i }))
    await screen.findByRole('button', { name: /accepted 1/i })
    expect(screen.queryByRole('button', { name: /edited since/i })).toBeNull()
    expect(screen.getByRole('button', { name: /accepted 1/i })).toHaveAttribute('aria-pressed', 'true')
    expect(within(screen.getByRole('region', { name: 'Queue' })).getByText(person.key)).toBeInTheDocument()
  })

  it('selecting a proposal under Edited since keeps it selected', async () => {
    const e1 = liveAccepted(1, '編集一', 'edited')
    const e2 = liveAccepted(2, '編集二', 'edited')
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([e1, e2]))
    vi.spyOn(api, 'getChat').mockReturnValue(new Promise(() => {}))
    function Probe() {
      const { context } = useAssistant()
      return <output>{JSON.stringify(context)}</output>
    }
    render(
      <MemoryRouter initialEntries={['/p/s/reference']}>
        <AssistantProvider slug="s">
          <SetupPage slug="s" />
          <Probe />
        </AssistantProvider>
      </MemoryRouter>,
    )

    await userEvent.click(await screen.findByRole('button', { name: /edited since 2/i }))
    const queue = screen.getByRole('region', { name: 'Queue' })
    await userEvent.click(within(queue).getByText('編集二'))
    expect(screen.getByRole('heading', { level: 3, name: '編集二' })).toBeInTheDocument()
    expect(screen.getByText('{"page":"Reference","proposal_id":2}')).toBeInTheDocument()
  })

  it('tells the assistant which proposal is shown', async () => {
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([proposal(7, { status: 'pending', key: '秤事' })]))
    vi.spyOn(api, 'getChat').mockReturnValue(new Promise(() => {}))
    function Probe() {
      const { context } = useAssistant()
      return <output>{JSON.stringify(context)}</output>
    }
    render(
      <MemoryRouter initialEntries={['/p/s/reference']}>
        <AssistantProvider slug="s">
          <SetupPage slug="s" />
          <Probe />
        </AssistantProvider>
      </MemoryRouter>,
    )
    expect(await screen.findByText('{"page":"Reference","proposal_id":7}')).toBeInTheDocument()
  })

  it('Scan starts the job and the page polls until it finishes', async () => {
    vi.useFakeTimers()
    const start = vi.spyOn(api, 'startPrepare').mockResolvedValue({ id: 10 })
    const get = vi
      .spyOn(api, 'getProposals')
      .mockResolvedValueOnce(proposalsOut([], { job: null }))
      .mockResolvedValueOnce(
        proposalsOut([], {
          job: prepareJob({ id: 10, status: 'running', chunks_done: 1, chunks_total: 2 }),
        }),
      )
      .mockResolvedValueOnce(
        proposalsOut([proposal(1)], {
          job: prepareJob({ id: 10, status: 'done', chunks_done: 2, chunks_total: 2 }),
        }),
      )

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await act(() => vi.advanceTimersByTimeAsync(0))
    expect(screen.getByText('No proposals yet.')).toBeInTheDocument()

    const runBtn = screen.getByRole('button', { name: 'Scan' })
    fireEvent.click(runBtn)
    expect(start).toHaveBeenCalledWith('s', false)

    await act(() => vi.advanceTimersByTimeAsync(0))
    expect(get).toHaveBeenCalledTimes(2)
    expect(screen.getByText('Batch 1 of 2')).toBeInTheDocument()

    // After 2000 ms, polls again
    await act(() => vi.advanceTimersByTimeAsync(2000))
    expect(get).toHaveBeenCalledTimes(3)
    expect(screen.getByRole('region', { name: 'Queue' })).toBeInTheDocument()

    // Advanced another 2000 ms, job is done so polling has stopped
    await act(() => vi.advanceTimersByTimeAsync(2000))
    expect(get).toHaveBeenCalledTimes(3)

    vi.useRealTimers()
  })

  it('accepting a row moves it out of Pending and selects the next row', async () => {
    const p1 = proposal(1, { status: 'pending', key: 'Term1' })
    const p2 = proposal(2, { status: 'pending', key: 'Term2' })
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([p1, p2]))
    const accept = vi
      .spyOn(api, 'acceptProposal')
      .mockResolvedValue({ ...p1, status: 'accepted' })

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    const queue = await screen.findByRole('region', { name: 'Queue' })
    expect(within(queue).getByText('Term1')).toBeInTheDocument()
    expect(within(queue).getByText('Term2')).toBeInTheDocument()

    // Detail is showing Term1
    expect(screen.getByRole('heading', { level: 3, name: 'Term1' })).toBeInTheDocument()

    const acceptBtn = screen.getByRole('button', { name: 'Accept' })
    await userEvent.click(acceptBtn)
    expect(accept).toHaveBeenCalledWith('s', 1, expect.any(Object))

    // Term1 moved out of Pending, Term2 is now selected
    expect(within(queue).queryByText('Term1')).toBeNull()
    expect(within(queue).getByText('Term2')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 3, name: 'Term2' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /pending 1/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /accepted 1/i })).toBeInTheDocument()
  })

  it('A then R act on the proposal shown: accept the first, the pane shows the second, R rejects the second', async () => {
    const a = proposal(1, { key: 'TermA' })
    const b = proposal(2, { key: 'TermB' })
    const c = proposal(3, { key: 'TermC' })
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([a, b, c]))
    const accept = vi.spyOn(api, 'acceptProposal').mockResolvedValue({ ...a, status: 'accepted' })
    const reject = vi.spyOn(api, 'rejectProposal').mockResolvedValue({ ...b, status: 'rejected' })

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    const queue = await screen.findByRole('region', { name: 'Queue' })
    await userEvent.click(within(queue).getByText('TermA'))
    await userEvent.keyboard('a')
    expect(accept).toHaveBeenCalledTimes(1)
    expect(accept).toHaveBeenCalledWith('s', 1, expect.any(Object))

    expect(await screen.findByRole('heading', { level: 3, name: 'TermB' })).toBeInTheDocument()
    await userEvent.keyboard('r')

    expect(reject).toHaveBeenCalledTimes(1)
    expect(reject).toHaveBeenCalledWith('s', 2)
    expect(reject).not.toHaveBeenCalledWith('s', 1)
  })

  it('A then R still act on the shown proposal when a poll replaces the items in between', async () => {
    vi.useFakeTimers()
    const a = proposal(1, { key: 'TermA' })
    const b = proposal(2, { key: 'TermB' })
    const c = proposal(3, { key: 'TermC' })
    const d = proposal(4, { key: 'TermD' })
    const running = prepareJob({ id: 10, status: 'running', chunks_done: 1, chunks_total: 5 })
    vi.spyOn(api, 'getProposals')
      .mockResolvedValueOnce(proposalsOut([a, b, c], { job: running }))
      .mockResolvedValue(proposalsOut([d, { ...a, status: 'accepted' }, b, c], { job: running }))
    const accept = vi.spyOn(api, 'acceptProposal').mockResolvedValue({ ...a, status: 'accepted' })
    const reject = vi.spyOn(api, 'rejectProposal').mockResolvedValue({ ...b, status: 'rejected' })

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )
    await act(() => vi.advanceTimersByTimeAsync(0))
    const queue = screen.getByRole('region', { name: 'Queue' })
    fireEvent.click(within(queue).getByText('TermA'))
    fireEvent.keyDown(document.body, { key: 'a' })
    await act(() => vi.advanceTimersByTimeAsync(0))
    expect(accept).toHaveBeenCalledWith('s', 1, expect.any(Object))
    expect(screen.getByRole('heading', { level: 3, name: 'TermB' })).toBeInTheDocument()

    // The poll puts a new first row (TermD) in the queue; the pane still shows TermB.
    await act(() => vi.advanceTimersByTimeAsync(2000))
    expect(within(queue).getByText('TermD')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 3, name: 'TermB' })).toBeInTheDocument()

    fireEvent.keyDown(document.body, { key: 'r' })
    await act(() => vi.advanceTimersByTimeAsync(0))

    expect(reject).toHaveBeenCalledTimes(1)
    expect(reject).toHaveBeenCalledWith('s', 2)
  })

  it('an accept that resolves after a poll keeps the rows the poll brought in', async () => {
    vi.useFakeTimers()
    const p1 = proposal(1, { status: 'pending', key: 'Term1' })
    const p2 = proposal(2, { status: 'pending', key: 'Term2' })
    const p3 = proposal(3, { status: 'pending', key: 'Term3' })
    const running = prepareJob({ id: 10, status: 'running', chunks_done: 1, chunks_total: 5 })
    vi.spyOn(api, 'getProposals')
      .mockResolvedValueOnce(proposalsOut([p1, p2], { job: running }))
      .mockResolvedValue(proposalsOut([p1, p2, p3], { job: running }))
    let resolveAccept: (value: typeof p1) => void = () => {}
    vi.spyOn(api, 'acceptProposal').mockReturnValue(
      new Promise((resolve) => {
        resolveAccept = resolve
      }),
    )

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )
    await act(() => vi.advanceTimersByTimeAsync(0))
    const queue = screen.getByRole('region', { name: 'Queue' })
    expect(within(queue).queryByText('Term3')).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Accept' }))
    await act(() => vi.advanceTimersByTimeAsync(2000))
    expect(within(queue).getByText('Term3')).toBeInTheDocument()

    await act(async () => {
      resolveAccept({ ...p1, status: 'accepted' })
    })

    expect(within(queue).queryByText('Term1')).toBeNull()
    expect(within(queue).getByText('Term2')).toBeInTheDocument()
    expect(within(queue).getByText('Term3')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /pending 2/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /accepted 1/i })).toBeInTheDocument()
  })

  it('an accept refused with 409 shows the message and keeps the row pending', async () => {
    const p1 = proposal(1, { status: 'pending', key: '秤事' })
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([p1]))
    vi.spyOn(api, 'acceptProposal').mockRejectedValue(
      new ApiError(409, { detail: '"秤事" is already in the glossary' }),
    )

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await screen.findByRole('region', { name: 'Queue' })
    const acceptBtn = screen.getByRole('button', { name: 'Accept' })
    await userEvent.click(acceptBtn)

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('"秤事" is already in the glossary')

    const queue = screen.getByRole('region', { name: 'Queue' })
    expect(within(queue).getByText('秤事')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /pending 1/i })).toBeInTheDocument()
  })

  it('a failed Scan shows its message in a page alert even with no proposals', async () => {
    vi.spyOn(api, 'getProposals').mockResolvedValue(
      proposalsOut([], { job: prepareJob({ status: 'done' }) }),
    )
    vi.spyOn(api, 'startPrepare').mockRejectedValue(
      new ApiError(409, { detail: 'no prepare runner' }),
    )

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await userEvent.click(await screen.findByRole('button', { name: 'Scan' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('no prepare runner')
  })

  it('Rescan asks the API without declined terms, Ask declined terms again asks with them', async () => {
    const get = vi
      .spyOn(api, 'getProposals')
      .mockResolvedValue(proposalsOut([proposal(1)], { job: prepareJob({ status: 'done' }) }))
    const start = vi.spyOn(api, 'startPrepare').mockResolvedValue({ id: 11 })

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await userEvent.click(await screen.findByRole('button', { name: 'Rescan' }))
    expect(start).toHaveBeenCalledTimes(1)
    expect(start).toHaveBeenLastCalledWith('s', false)
    // the page refreshes after the start, as it does for a plain run
    await vi.waitFor(() => expect(get).toHaveBeenCalledTimes(2))

    await userEvent.click(screen.getByRole('button', { name: 'Ask declined terms again' }))
    expect(start).toHaveBeenCalledTimes(2)
    expect(start).toHaveBeenLastCalledWith('s', true)
    await vi.waitFor(() => expect(get).toHaveBeenCalledTimes(3))
  })

  it('a failed Ask declined terms again shows its message in the page alert', async () => {
    vi.spyOn(api, 'getProposals').mockResolvedValue(
      proposalsOut([proposal(1)], { job: prepareJob({ status: 'done' }) }),
    )
    vi.spyOn(api, 'startPrepare').mockRejectedValue(
      new ApiError(409, { detail: 'no prepare runner' }),
    )

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await userEvent.click(await screen.findByRole('button', { name: 'Ask declined terms again' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('no prepare runner')
    expect(api.startPrepare).toHaveBeenCalledWith('s', true)
  })

  it('a failed header action shows in the page alert, not under the selected proposal', async () => {
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([proposal(1)]))
    vi.spyOn(api, 'acceptAllProposals').mockRejectedValue(
      new ApiError(500, { detail: 'accept all broke' }),
    )

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await userEvent.click(await screen.findByRole('button', { name: 'Accept all 1' }))

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('accept all broke')
    const detail = screen.getByRole('region', { name: 'Proposal detail' })
    expect(within(detail).queryByRole('alert')).toBeNull()
  })

  it('a failed Accept shows in the detail pane and not in the page alert', async () => {
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([proposal(1)]))
    vi.spyOn(api, 'acceptProposal').mockRejectedValue(
      new ApiError(409, { detail: 'term already exists' }),
    )

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await userEvent.click(await screen.findByRole('button', { name: 'Accept' }))

    const detail = screen.getByRole('region', { name: 'Proposal detail' })
    expect(await within(detail).findByRole('alert')).toHaveTextContent('term already exists')
    expect(screen.getAllByRole('alert')).toHaveLength(1)
  })

  it('a header action error is cleared when the next header action starts', async () => {
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([proposal(1)]))
    vi.spyOn(api, 'startPrepare').mockRejectedValue(
      new ApiError(409, { detail: 'no prepare runner' }),
    )
    vi.spyOn(api, 'acceptAllProposals').mockReturnValue(new Promise(() => {}))

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await userEvent.click(await screen.findByRole('button', { name: 'Rescan' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('no prepare runner')

    await userEvent.click(screen.getByRole('button', { name: 'Accept all 1' }))
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('Reject remaining and Accept all call the API and refresh; the skipped count is shown', async () => {
    const p1 = proposal(1, { status: 'pending', key: 'Term1' })
    const p2 = proposal(2, { status: 'pending', key: 'Term2' })
    vi.spyOn(api, 'getProposals')
      .mockResolvedValueOnce(proposalsOut([p1, p2]))
      .mockResolvedValueOnce(
        proposalsOut([
          { ...p1, status: 'accepted' },
          { ...p2, status: 'pending' },
        ]),
      )
      .mockResolvedValueOnce(
        proposalsOut([
          { ...p1, status: 'accepted' },
          { ...p2, status: 'rejected' },
        ]),
      )

    const acceptAll = vi
      .spyOn(api, 'acceptAllProposals')
      .mockResolvedValue({ accepted: 1, skipped: 1 })
    const rejectRem = vi
      .spyOn(api, 'rejectRemaining')
      .mockResolvedValue({ rejected: 1 })

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await screen.findByRole('region', { name: 'Queue' })

    const acceptAllBtn = screen.getByRole('button', { name: 'Accept all 2' })
    await userEvent.click(acceptAllBtn)
    expect(acceptAll).toHaveBeenCalledWith('s')

    const status = await screen.findByRole('status')
    expect(status).toHaveTextContent('1 accepted, 1 skipped')

    const rejectRemBtn = screen.getByRole('button', { name: 'Reject remaining' })
    await userEvent.click(rejectRemBtn)
    expect(rejectRem).toHaveBeenCalledWith('s')
  })

  it('shows an empty state with Scan when there are no proposals', async () => {
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([], { job: null }))

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    expect(await screen.findByText('No proposals yet.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Scan' })).toBeInTheDocument()
  })

  it('puts Scan in the header beside the title, above the tabs, on the empty page', async () => {
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([], { job: null }))

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    const header = await screen.findByRole('banner')
    const scan = within(header).getByRole('button', { name: 'Scan' })
    expect(within(header).getByRole('heading', { name: 'Reference' })).toBeInTheDocument()
    expect(scan.compareDocumentPosition(screen.getByRole('tablist')) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('J and K move the selection', async () => {
    const p1 = proposal(1, { status: 'pending', key: 'Term1' })
    const p2 = proposal(2, { status: 'pending', key: 'Term2' })
    const p3 = proposal(3, { status: 'pending', key: 'Term3' })
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([p1, p2, p3]))

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await screen.findByRole('region', { name: 'Queue' })
    expect(screen.getByRole('heading', { level: 3, name: 'Term1' })).toBeInTheDocument()

    await userEvent.keyboard('j')
    expect(screen.getByRole('heading', { level: 3, name: 'Term2' })).toBeInTheDocument()

    await userEvent.keyboard('j')
    expect(screen.getByRole('heading', { level: 3, name: 'Term3' })).toBeInTheDocument()

    await userEvent.keyboard('k')
    expect(screen.getByRole('heading', { level: 3, name: 'Term2' })).toBeInTheDocument()
  })

  it('a job that stays running is polled again after each poll', async () => {
    vi.useFakeTimers()
    const running = prepareJob({ id: 10, status: 'running', chunks_done: 1, chunks_total: 5 })
    const get = vi
      .spyOn(api, 'getProposals')
      .mockResolvedValue(proposalsOut([proposal(1)], { job: running }))

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await act(() => vi.advanceTimersByTimeAsync(0))
    expect(get).toHaveBeenCalledTimes(1)

    await act(() => vi.advanceTimersByTimeAsync(2000))
    expect(get).toHaveBeenCalledTimes(2)

    await act(() => vi.advanceTimersByTimeAsync(2000))
    expect(get).toHaveBeenCalledTimes(3)
  })

  it('unmounting the page stops the polling', async () => {
    vi.useFakeTimers()
    const running = prepareJob({ id: 10, status: 'running', chunks_done: 1, chunks_total: 5 })
    const get = vi
      .spyOn(api, 'getProposals')
      .mockResolvedValue(proposalsOut([proposal(1)], { job: running }))

    const { unmount } = render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await act(() => vi.advanceTimersByTimeAsync(0))
    expect(get).toHaveBeenCalledTimes(1)

    unmount()
    await act(() => vi.advanceTimersByTimeAsync(4000))
    expect(get).toHaveBeenCalledTimes(1)
  })

  it('J and K are ignored while typing in a field', async () => {
    const p1 = proposal(1, { status: 'pending', key: 'Term1' })
    const p2 = proposal(2, { status: 'pending', key: 'Term2' })
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([p1, p2]))

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await screen.findByRole('region', { name: 'Queue' })
    const english = screen.getByLabelText('English')
    await userEvent.click(english)
    await userEvent.keyboard('jk')

    expect(screen.getByRole('heading', { level: 3, name: 'Term1' })).toBeInTheDocument()
    expect(english).toHaveValue('Hakarigotojk')
  })

  it('shows proposal tabs with their pending counts from pending_by_kind', async () => {
    const p1 = proposal(1, { status: 'pending', key: 'Glossary1' })
    const out = proposalsOut([p1], {
      pending_by_kind: { glossary: 1, character: 3, style_guide: 2 },
      total: 6,
    })
    vi.spyOn(api, 'getProposals').mockResolvedValue(out)

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    expect(await screen.findByRole('region', { name: 'Queue' })).toBeInTheDocument()

    const glossaryTab = screen.getByRole('tab', { name: /glossary/i })
    expect(glossaryTab).toBeInTheDocument()
    expect(within(glossaryTab).getByText('1')).toBeInTheDocument()

    const charTab = screen.getByRole('tab', { name: /characters/i })
    expect(charTab).toBeInTheDocument()
    expect(within(charTab).getByText('3')).toBeInTheDocument()

    const styleTab = screen.getByRole('tab', { name: /style guide/i })
    expect(styleTab).toBeInTheDocument()
    expect(within(styleTab).getByText('2')).toBeInTheDocument()
  })

  it('shows a Forms tab with the pending glossary form count', async () => {
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([], {
      pending_by_kind: { glossary: 1, character: 0, style_guide: 0 }, total: 1,
    }))
    vi.spyOn(api, 'getPendingForms').mockResolvedValue([{
      id: 10, entry_id: 1, source_term: '秤事', main_form: 'Hakarigoto', text: 'Hakarigoto ritual',
      when_note: '', status: 'pending', origin: 'draft', line_id: 42, reason: 'Context', draft_note: 'Draft note',
    }])
    render(<MemoryRouter><SetupPage slug="s" /></MemoryRouter>)
    const tab = await screen.findByRole('tab', { name: /forms/i })
    expect(await within(tab).findByText('1')).toBeInTheDocument()
    await userEvent.click(tab)
    expect(await screen.findByText('New form: Hakarigoto ritual')).toBeInTheDocument()
  })

  it('shows a Flagged tab counting flagged proposals plus entry flags', async () => {
    const flagged = proposal(1, { status: 'flagged', key: '秤事1' })
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([flagged]))
    vi.spyOn(api, 'getEntryFlags').mockResolvedValue([{
      id: 5, entry_id: 1, source_term: '聖杯', main_form: 'Grail', text: 'the Cup',
      reason: 'entry already has 4 forms', line_id: 7, created_at: '2026-11-06T00:00:00',
    }])
    render(<MemoryRouter><SetupPage slug="s" /></MemoryRouter>)
    const tab = await screen.findByRole('tab', { name: /flagged/i })
    expect(await within(tab).findByText('2')).toBeInTheDocument()
    expect(within(screen.getByRole('tab', { name: /glossary/i })).getByText('0')).toBeInTheDocument() // flagged is not pending
    expect(screen.getByRole('button', { name: 'Accept all 0' })).toBeDisabled() // nothing pending to accept
    expect(screen.getByRole('button', { name: /Reject remaining/ })).toBeEnabled() // but it would reject the flagged one
    await userEvent.click(tab)
    expect(await screen.findByRole('article', { name: /秤事1 flagged proposal/ })).toBeInTheDocument()
    expect(screen.getByRole('article', { name: /聖杯 entry flag/ })).toBeInTheDocument()
  })

  it('an accepted flagged proposal leaves the Flagged tab, shows under accepted and the counts follow without a reload', async () => {
    let status: 'flagged' | 'accepted' = 'flagged'
    const out = () => proposalsOut([proposal(1, { status, key: '秤事1' })])
    vi.spyOn(api, 'getProposals').mockImplementation(async () => out())
    vi.spyOn(api, 'getEntryFlags').mockResolvedValue([])
    vi.spyOn(api, 'acceptProposal').mockImplementation(async () => { status = 'accepted'; return proposal(1, { status: 'accepted', key: '秤事1' }) })
    render(<MemoryRouter><SetupPage slug="s" /></MemoryRouter>)
    const flaggedTab = await screen.findByRole('tab', { name: /flagged/i })
    const glossaryTab = screen.getByRole('tab', { name: /glossary/i })
    expect(await within(flaggedTab).findByText('1')).toBeInTheDocument()
    expect(within(glossaryTab).getByText('0')).toBeInTheDocument()
    await userEvent.click(flaggedTab)
    await userEvent.click(await screen.findByRole('button', { name: 'Accept' }))
    expect(await screen.findByText('Nothing flagged.')).toBeInTheDocument()
    expect(within(flaggedTab).getByText('0')).toBeInTheDocument()
    expect(within(glossaryTab).getByText('0')).toBeInTheDocument()
    await userEvent.click(glossaryTab)
    expect(await screen.findByRole('button', { name: /accepted 1/i })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /accepted 1/i }))
    expect(await screen.findByRole('heading', { level: 3, name: '秤事1' })).toBeInTheDocument()
  })

  it('retains a when-note across tabs and updates the badge after rollback', async () => {
    const form = { id: 10, entry_id: 1, source_term: '秤事', main_form: 'Hakarigoto', text: 'ritual', when_note: '', status: 'pending' as const, origin: 'draft', line_id: 42, reason: 'Context', draft_note: '' }
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([], { pending_by_kind: { glossary: 1, character: 0, style_guide: 0 }, total: 1 }))
    const pending = vi.spyOn(api, 'getPendingForms').mockResolvedValue([form])
    vi.spyOn(api, 'removeGlossaryForm').mockImplementation(async () => { pending.mockResolvedValue([]) })
    render(<MemoryRouter><SetupPage slug="s" /></MemoryRouter>)
    const tab = await screen.findByRole('tab', { name: /forms/i })
    await userEvent.click(tab)
    const when = await screen.findByLabelText('When should this form be used?')
    await userEvent.type(when, 'Keep this text')
    await userEvent.click(screen.getByRole('tab', { name: /characters/i }))
    await userEvent.click(tab)
    expect(screen.getByLabelText('When should this form be used?')).toHaveValue('Keep this text')
    await userEvent.click(screen.getByRole('button', { name: 'Roll back' }))
    expect(await within(tab).findByText('0')).toBeInTheDocument()
  })

  it('switching to Characters keeps the old rows, busy, until that kind loads and then lists its rows', async () => {
    const p1 = proposal(1, { status: 'pending', key: 'Glossary1' })
    const c1 = characterProposal(2, { status: 'pending', key: '愛乃亜' })
    let resolveCharacters: (val: any) => void
    const charactersPromise = new Promise((resolve) => {
      resolveCharacters = resolve
    })

    vi.spyOn(api, 'getProposals').mockImplementation((slug, kind) => {
      if (kind === 'character') {
        return charactersPromise as any
      }
      return Promise.resolve(
        proposalsOut([p1], {
          pending_by_kind: { glossary: 1, character: 1, style_guide: 0 },
          total: 2,
        }),
      )
    })

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    const queue = await screen.findByRole('region', { name: 'Queue' })
    expect(within(queue).getByText('Glossary1')).toBeInTheDocument()

    const charTab = screen.getByRole('tab', { name: /characters/i })
    fireEvent.click(charTab)

    // The old glossary row stays, busy, while characters are loading: no empty list, no dropped detail pane
    expect(within(queue).getByText('Glossary1')).toBeInTheDocument()
    expect(within(queue).queryByText('No proposals')).toBeNull()
    expect(screen.getByRole('heading', { level: 3, name: 'Glossary1' })).toBeInTheDocument()
    expect(screen.getByRole('tabpanel')).toHaveAttribute('aria-busy', 'true')
    expect(api.getProposals).toHaveBeenCalledWith('s', 'character')

    // Resolve characters fetch
    await act(async () => {
      resolveCharacters!(
        proposalsOut([c1], {
          pending_by_kind: { glossary: 1, character: 1, style_guide: 0 },
          total: 2,
        }),
      )
    })

    expect(within(queue).getByText('愛乃亜')).toBeInTheDocument()
    expect(within(queue).queryByText('Glossary1')).toBeNull()
    expect(screen.getByRole('heading', { level: 3, name: '愛乃亜' })).toBeInTheDocument()
    expect(screen.getByRole('tabpanel')).toHaveAttribute('aria-busy', 'false')
  })

  it('a flagged character proposal waits in the Characters Pending queue with its reason, and accepting it clears the badge', async () => {
    const flagged = characterProposal(1, {
      status: 'flagged',
      key: '自称Ｍな女の子',
      note: 'Feminine endings. (Flagged by the name check: name reading conflicts with 女の子 = Girl)',
    })
    const waiting = { glossary: 0, character: 0, style_guide: 0 }
    const flaggedOne = { glossary: 0, character: 1, style_guide: 0 }
    vi.spyOn(api, 'getProposals').mockImplementation((_slug, kind) =>
      Promise.resolve(
        kind === 'character'
          ? proposalsOut([flagged])
          : proposalsOut([], { pending_by_kind: waiting, flagged_by_kind: flaggedOne, total: 1 }),
      ),
    )
    vi.spyOn(api, 'acceptProposal').mockResolvedValue({ ...flagged, status: 'accepted' })

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    const charTab = await screen.findByRole('tab', { name: /characters/i })
    expect(await within(charTab).findByText('1')).toBeInTheDocument()
    fireEvent.click(charTab)

    const queue = await screen.findByRole('region', { name: 'Queue' })
    expect(await within(queue).findByText('自称Ｍな女の子')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /pending 1/i })).toBeInTheDocument()
    expect(screen.getByText(/Flagged by the name check/)).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Accept' }))

    expect(within(charTab).getByText('0')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Reject remaining/ })).toBeDisabled()
  })

  it('accepting a character lowers the Characters badge only', async () => {
    const c1 = characterProposal(1, { status: 'pending', key: '愛乃亜' })
    vi.spyOn(api, 'getProposals').mockImplementation((slug, kind) => {
      if (kind === 'character') {
        return Promise.resolve(
          proposalsOut([c1], {
            pending_by_kind: { glossary: 2, character: 1, style_guide: 0 },
            total: 3,
          }),
        )
      }
      return Promise.resolve(
        proposalsOut([], {
          pending_by_kind: { glossary: 2, character: 1, style_guide: 0 },
          total: 3,
        }),
      )
    })

    vi.spyOn(api, 'acceptProposal').mockResolvedValue({
      ...c1,
      status: 'accepted',
    })

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    const charTab = await screen.findByRole('tab', { name: /characters/i })
    fireEvent.click(charTab)

    expect(await screen.findByRole('heading', { level: 3, name: '愛乃亜' })).toBeInTheDocument()

    const glossaryTab = screen.getByRole('tab', { name: /glossary/i })
    expect(within(glossaryTab).getByText('2')).toBeInTheDocument()
    expect(within(charTab).getByText('1')).toBeInTheDocument()

    const acceptBtn = screen.getByRole('button', { name: 'Accept' })
    await userEvent.click(acceptBtn)

    // Character badge decreased from 1 to 0; glossary badge unchanged at 2
    expect(within(charTab).getByText('0')).toBeInTheDocument()
    expect(within(glossaryTab).getByText('2')).toBeInTheDocument()
  })

  it('Accept all N counts glossary and characters, not the style guide', async () => {
    const p1 = proposal(1, { status: 'pending', key: 'Glossary1' })
    vi.spyOn(api, 'getProposals').mockResolvedValue(
      proposalsOut([p1], {
        pending_by_kind: { glossary: 3, character: 2, style_guide: 1 },
        total: 6,
      }),
    )

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    expect(await screen.findByRole('region', { name: 'Queue' })).toBeInTheDocument()

    // Accept all should be 3 + 2 = 5, not including the 1 style guide
    expect(screen.getByRole('button', { name: 'Accept all 5' })).toBeInTheDocument()
    // Reject remaining uses all pending: 3 + 2 + 1 = 6
    const rejectBtn = screen.getByRole('button', { name: 'Reject remaining' })
    expect(rejectBtn).toBeEnabled()
  })

  it('a refused character accept shows the message and keeps the row pending', async () => {
    const c1 = characterProposal(1, { status: 'pending', key: '愛乃亜' })
    vi.spyOn(api, 'getProposals').mockImplementation((slug, kind) => {
      if (kind === 'character') {
        return Promise.resolve(
          proposalsOut([c1], {
            pending_by_kind: { glossary: 0, character: 1, style_guide: 0 },
            total: 1,
          }),
        )
      }
      return Promise.resolve(
        proposalsOut([], {
          pending_by_kind: { glossary: 0, character: 1, style_guide: 0 },
          total: 1,
        }),
      )
    })

    const accept = vi.spyOn(api, 'acceptProposal').mockRejectedValue(
      new ApiError(409, { detail: '"愛乃亜" already has a speaking style' }),
    )

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    const charTab = await screen.findByRole('tab', { name: /characters/i })
    fireEvent.click(charTab)

    expect(await screen.findByRole('heading', { level: 3, name: '愛乃亜' })).toBeInTheDocument()

    await userEvent.type(screen.getByLabelText('Speaking style'), ' Edited.')

    const acceptBtn = screen.getByRole('button', { name: 'Accept' })
    await userEvent.click(acceptBtn)

    // Error is shown in the detail pane
    expect(
      screen.getByText('"愛乃亜" already has a speaking style'),
    ).toBeInTheDocument()

    // The owner's typed text is still in the field, and it is what was sent
    expect(screen.getByLabelText('Speaking style')).toHaveValue('Brisk and teasing. Edited.')
    expect(accept).toHaveBeenCalledWith('s', 1, { style: 'Brisk and teasing. Edited.' })

    // Row is still pending in the queue
    const queue = screen.getByRole('region', { name: 'Queue' })
    expect(within(queue).getByText('愛乃亜')).toBeInTheDocument()
    expect(within(charTab).getByText('1')).toBeInTheDocument()
  })

  it('shows the empty state only when no kind has proposals and there is no job', async () => {
    // When total is 0 and no job: empty state shows
    vi.spyOn(api, 'getProposals').mockResolvedValue(
      proposalsOut([], {
        total: 0,
        job: null,
      }),
    )

    const { unmount } = render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    expect(await screen.findByText('No proposals yet.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Scan' })).toBeInTheDocument()

    unmount()

    // When total is > 0 (e.g. active tab has 0 items but another kind has 1):
    // Empty state is NOT shown; instead tabs and list's "No proposals" are rendered
    vi.spyOn(api, 'getProposals').mockResolvedValue(
      proposalsOut([], {
        total: 1,
        pending_by_kind: { glossary: 0, character: 1, style_guide: 0 },
        job: null,
      }),
    )

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    expect(await screen.findByRole('tablist', { name: 'Reference tabs' })).toBeInTheDocument()
    expect(screen.queryByText('No proposals yet.')).toBeNull()
    const queue = screen.getByRole('region', { name: 'Queue' })
    expect(within(queue).getByText('No proposals')).toBeInTheDocument()
    expect(screen.getByRole('tabpanel')).toHaveClass('grid-cols-1')
    expect(screen.getByRole('tabpanel')).not.toHaveClass('xl:grid-cols-[380px_minmax(0,1fr)]')
  })

  it('a style guide row opens the guide detail and Accept sends the text', async () => {
    const s1 = styleGuideProposal(1, {
      status: 'pending',
      payload: {
        text: 'New proposed guide',
        based_on: 'Current guide',
        sample_line_ids: [],
      },
    })

    vi.spyOn(api, 'getProposals').mockImplementation((slug, kind) => {
      if (kind === 'style_guide') {
        return Promise.resolve(
          proposalsOut([s1], {
            pending_by_kind: { glossary: 0, character: 0, style_guide: 1 },
            total: 1,
          }),
        )
      }
      return Promise.resolve(
        proposalsOut([], {
          pending_by_kind: { glossary: 0, character: 0, style_guide: 1 },
          total: 1,
        }),
      )
    })

    const accept = vi.spyOn(api, 'acceptProposal').mockResolvedValue({
      ...s1,
      status: 'accepted',
    })

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    const styleTab = await screen.findByRole('tab', { name: /style guide/i })
    fireEvent.click(styleTab)

    expect(await screen.findByRole('heading', { level: 3, name: 'Style guide' })).toBeInTheDocument()
    expect(screen.getByRole('textbox', { name: 'Current guide' })).toBeInTheDocument()

    const proposedTextarea = screen.getByRole('textbox', { name: 'Proposed guide' })
    expect(proposedTextarea).toHaveValue('New proposed guide')

    // Edit the text
    await userEvent.clear(proposedTextarea)
    await userEvent.type(proposedTextarea, 'Updated guide text')

    const acceptBtn = screen.getByRole('button', { name: 'Accept' })
    await userEvent.click(acceptBtn)

    expect(accept).toHaveBeenCalledWith('s', 1, {
      text: 'Updated guide text',
    })
  })

  it('an Accept all that resolves after a switch to Characters shows the Characters response, never the Glossary rows', async () => {
    const g1 = proposal(1, { key: 'Glossary1' })
    const c1 = characterProposal(2, { key: '愛乃亜' })
    const kinds = { glossary: 1, character: 1, style_guide: 0 }
    const characterReplies = [
      proposalsOut([c1], { pending_by_kind: kinds, total: 2 }),
      proposalsOut([c1], { pending_by_kind: { ...kinds, glossary: 0 }, total: 2 }),
    ]
    let characterCalls = 0
    vi.spyOn(api, 'getProposals').mockImplementation((_slug, kind) => {
      if (kind === 'character') {
        return Promise.resolve(characterReplies[Math.min(characterCalls++, 1)])
      }
      return Promise.resolve(proposalsOut([g1], { pending_by_kind: kinds, total: 2 }))
    })
    const acceptAll = deferred<{ accepted: number; skipped: number }>()
    vi.spyOn(api, 'acceptAllProposals').mockReturnValue(acceptAll.promise)

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await screen.findByRole('region', { name: 'Queue' })
    fireEvent.click(screen.getByRole('button', { name: 'Accept all 2' }))
    fireEvent.click(screen.getByRole('tab', { name: /characters/i }))
    expect(await screen.findByRole('heading', { level: 3, name: '愛乃亜' })).toBeInTheDocument()

    await act(async () => {
      acceptAll.resolve({ accepted: 1, skipped: 0 })
    })

    const queue = screen.getByRole('region', { name: 'Queue' })
    expect(within(queue).getByText('愛乃亜')).toBeInTheDocument()
    expect(within(queue).queryByText('Glossary1')).toBeNull()
    // the badges come from the newest response, which says the Glossary is done
    expect(within(screen.getByRole('tab', { name: /glossary/i })).getByText('0')).toBeInTheDocument()
    expect(within(screen.getByRole('tab', { name: /characters/i })).getByText('1')).toBeInTheDocument()
  })

  it('an Accept on a glossary row that resolves after a switch to Characters leaves the Glossary badge at its real count', async () => {
    const g1 = proposal(1, { key: 'Glossary1' })
    const g2 = proposal(2, { key: 'Glossary2' })
    const characters = [3, 4, 5].map((id) => characterProposal(id, { key: `愛乃亜${id}` }))
    let characterCalls = 0
    vi.spyOn(api, 'getProposals').mockImplementation((_slug, kind) => {
      if (kind === 'character') {
        // the first reply predates the accept, the second follows it
        const glossary = characterCalls++ === 0 ? 2 : 1
        return Promise.resolve(
          proposalsOut(characters, {
            pending_by_kind: { glossary, character: 3, style_guide: 0 },
            total: 5,
          }),
        )
      }
      return Promise.resolve(proposalsOut([g1, g2]))
    })
    const accept = deferred<typeof g1>()
    vi.spyOn(api, 'acceptProposal').mockReturnValue(accept.promise)

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await screen.findByRole('region', { name: 'Queue' })
    fireEvent.click(screen.getByRole('button', { name: 'Accept' }))
    fireEvent.click(screen.getByRole('tab', { name: /characters/i }))
    expect(await screen.findByRole('heading', { level: 3, name: '愛乃亜3' })).toBeInTheDocument()

    await act(async () => {
      accept.resolve({ ...g1, status: 'accepted' })
    })

    expect(within(screen.getByRole('tab', { name: /glossary/i })).getByText('1')).toBeInTheDocument()
    expect(within(screen.getByRole('tab', { name: /characters/i })).getByText('3')).toBeInTheDocument()
    const queue = screen.getByRole('region', { name: 'Queue' })
    expect(within(queue).getByText('愛乃亜3')).toBeInTheDocument()
    expect(within(queue).queryByText('Glossary2')).toBeNull()
  })

  it('a slow Characters response that arrives after the owner moved on to Style guide is ignored', async () => {
    const g1 = proposal(1, { key: 'Glossary1' })
    const c1 = characterProposal(2, { key: '愛乃亜' })
    const s1 = styleGuideProposal(3)
    const slowCharacters = deferred<ProposalsOut>()
    vi.spyOn(api, 'getProposals').mockImplementation((_slug, kind) => {
      if (kind === 'character') return slowCharacters.promise
      if (kind === 'style_guide') return Promise.resolve(proposalsOut([s1]))
      return Promise.resolve(proposalsOut([g1]))
    })

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await screen.findByRole('region', { name: 'Queue' })
    fireEvent.click(screen.getByRole('tab', { name: /characters/i }))
    fireEvent.click(screen.getByRole('tab', { name: /style guide/i }))
    expect(await screen.findByRole('heading', { level: 3, name: 'Style guide' })).toBeInTheDocument()

    await act(async () => {
      slowCharacters.resolve(proposalsOut([c1]))
    })

    const queue = screen.getByRole('region', { name: 'Queue' })
    expect(within(queue).queryByText('愛乃亜')).toBeNull()
    expect(screen.getByRole('heading', { level: 3, name: 'Style guide' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /style guide/i })).toHaveAttribute('aria-selected', 'true')
  })

  it('a failed load after a tab switch shows an alert, and Retry loads the active tab again', async () => {
    const g1 = proposal(1, { key: 'Glossary1' })
    const c1 = characterProposal(2, { key: '愛乃亜' })
    let characterCalls = 0
    vi.spyOn(api, 'getProposals').mockImplementation((_slug, kind) => {
      if (kind === 'character') {
        return characterCalls++ === 0
          ? Promise.reject(new Error('network down'))
          : Promise.resolve(proposalsOut([c1]))
      }
      return Promise.resolve(proposalsOut([g1]))
    })

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await screen.findByRole('region', { name: 'Queue' })
    expect(screen.queryByRole('alert')).toBeNull()
    fireEvent.click(screen.getByRole('tab', { name: /characters/i }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load proposals.')

    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))

    expect(await screen.findByRole('heading', { level: 3, name: '愛乃亜' })).toBeInTheDocument()
    expect(screen.queryByRole('alert')).toBeNull()
    expect(api.getProposals).toHaveBeenLastCalledWith('s', 'character')
  })

  it('the filter chips keep the old counts, busy, while the new tab loads, then show the new ones', async () => {
    const glossary = [1, 2, 3].map((id) => proposal(id, { key: `Glossary${id}` }))
    const slowCharacters = deferred<ProposalsOut>()
    vi.spyOn(api, 'getProposals').mockImplementation((_slug, kind) =>
      kind === 'character' ? slowCharacters.promise : Promise.resolve(proposalsOut(glossary)),
    )

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await screen.findByRole('region', { name: 'Queue' })
    expect(screen.getByRole('button', { name: /pending 3/i })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('tab', { name: /characters/i }))

    expect(screen.getByRole('button', { name: /pending 3/i })).toBeInTheDocument()
    expect(screen.getByRole('tabpanel')).toHaveAttribute('aria-busy', 'true')

    await act(async () => {
      slowCharacters.resolve(proposalsOut([characterProposal(4)]))
    })
    expect(screen.queryByRole('button', { name: /pending 3/i })).toBeNull()
    expect(screen.getByRole('button', { name: /pending 1/i })).toBeInTheDocument()
  })

  it('the tab strip is a whole tablist: ids, aria-controls, roving tabindex and a labelled tabpanel', async () => {
    vi.spyOn(api, 'getProposals').mockImplementation((_slug, kind) =>
      Promise.resolve(
        kind === 'character'
          ? proposalsOut([characterProposal(2)])
          : proposalsOut([proposal(1)]),
      ),
    )

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await screen.findByRole('region', { name: 'Queue' })
    const panel = screen.getByRole('tabpanel')
    expect(panel).toHaveAttribute('id')
    expect(within(panel).getByRole('region', { name: 'Queue' })).toBeInTheDocument()
    expect(within(panel).getByRole('region', { name: 'Proposal detail' })).toBeInTheDocument()

    const tabs = screen.getAllByRole('tab')
    expect(tabs).toHaveLength(6)
    for (const tab of tabs) {
      expect(tab).toHaveAttribute('id')
      expect(tab).toHaveAttribute('aria-controls', panel.id)
    }
    const [glossaryTab, charactersTab] = tabs
    expect(panel).toHaveAttribute('aria-labelledby', glossaryTab.id)
    expect(tabs.map((t) => t.getAttribute('tabindex'))).toEqual(['0', '-1', '-1', '-1', '-1', '-1'])

    fireEvent.click(charactersTab)
    await screen.findByRole('heading', { level: 3, name: '愛乃亜2' })
    expect(screen.getByRole('tabpanel')).toHaveAttribute('aria-labelledby', charactersTab.id)
    expect(tabs.map((t) => t.getAttribute('tabindex'))).toEqual(['-1', '0', '-1', '-1', '-1', '-1'])
  })

  it('arrow keys, Home and End move focus and selection between the tabs and load that kind', async () => {
    vi.spyOn(api, 'getProposals').mockImplementation((_slug, kind) =>
      Promise.resolve(
        kind === 'glossary'
          ? proposalsOut([proposal(1, { key: 'Term1' }), proposal(2, { key: 'Term2' })])
          : kind === 'character'
            ? proposalsOut([characterProposal(3)])
            : proposalsOut([styleGuideProposal(4)]),
      ),
    )

    render(
      <MemoryRouter>
        <SetupPage slug="s" />
      </MemoryRouter>,
    )

    await screen.findByRole('region', { name: 'Queue' })
    const glossaryTab = screen.getByRole('tab', { name: /glossary/i })
    const charactersTab = screen.getByRole('tab', { name: /characters/i })
    const styleTab = screen.getByRole('tab', { name: /style guide/i })
    const auditTab = screen.getByRole('tab', { name: /audit/i })
    const formsTab = screen.getByRole('tab', { name: /forms/i })
    const flaggedTab = screen.getByRole('tab', { name: /flagged/i })
    act(() => glossaryTab.focus())

    await userEvent.keyboard('{ArrowRight}')
    expect(charactersTab).toHaveAttribute('aria-selected', 'true')
    expect(charactersTab).toHaveFocus()
    expect(await screen.findByRole('heading', { level: 3, name: '愛乃亜3' })).toBeInTheDocument()
    expect(api.getProposals).toHaveBeenLastCalledWith('s', 'character')

    await userEvent.keyboard('{ArrowRight}')
    expect(styleTab).toHaveAttribute('aria-selected', 'true')
    expect(styleTab).toHaveFocus()
    expect(await screen.findByRole('heading', { level: 3, name: 'Style guide' })).toBeInTheDocument()

    // The Audit, Forms and Flagged tabs are part of the keyboard tab order and do not load the queue.
    await userEvent.keyboard('{ArrowRight}')
    expect(auditTab).toHaveAttribute('aria-selected', 'true')
    expect(auditTab).toHaveFocus()
    await userEvent.keyboard('{ArrowRight}')
    expect(formsTab).toHaveAttribute('aria-selected', 'true')
    expect(formsTab).toHaveFocus()
    await userEvent.keyboard('{ArrowRight}')
    expect(flaggedTab).toHaveAttribute('aria-selected', 'true')
    await userEvent.keyboard('{ArrowRight}')
    expect(glossaryTab).toHaveAttribute('aria-selected', 'true')
    await userEvent.keyboard('{ArrowLeft}')
    expect(flaggedTab).toHaveAttribute('aria-selected', 'true')
    await userEvent.keyboard('{Home}')
    expect(glossaryTab).toHaveAttribute('aria-selected', 'true')
    expect(glossaryTab).toHaveFocus()
    await userEvent.keyboard('{End}')
    expect(flaggedTab).toHaveAttribute('aria-selected', 'true')
    expect(flaggedTab).toHaveFocus()

    // J and K still move the row selection from a focused tab
    await userEvent.keyboard('{Home}')
    expect(await screen.findByRole('heading', { level: 3, name: 'Term1' })).toBeInTheDocument()
    await userEvent.keyboard('j')
    expect(screen.getByRole('heading', { level: 3, name: 'Term2' })).toBeInTheDocument()
  })

  it('has an Audit tab whose badge is the waiting count', async () => {
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([proposal(1)]))
    vi.spyOn(api, 'getAudit').mockResolvedValue({ ...noAudit, counts: { ...noAudit.counts, waiting: 3 } })
    render(<MemoryRouter><SetupPage slug="dc5" /></MemoryRouter>)
    const tab = await screen.findByRole('tab', { name: /audit/i })
    expect(await within(tab).findByText('3')).toBeInTheDocument()
  })

  it('Audit terms starts the audit and opens the Audit tab', async () => {
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([proposal(1)], { job: prepareJob({ status: 'done' }) }))
    const start = vi.spyOn(api, 'startAudit').mockResolvedValue({ id: 9 })
    render(<MemoryRouter><SetupPage slug="dc5" /></MemoryRouter>)
    const button = await screen.findByRole('button', { name: 'Audit terms' })
    await vi.waitFor(() => expect(api.getAudit).toHaveBeenCalledTimes(1))
    await userEvent.click(button)
    expect(start).toHaveBeenCalledWith('dc5')
    expect(screen.getByRole('tab', { name: /audit/i })).toHaveAttribute('aria-selected', 'true')
    await vi.waitFor(() => expect(api.getAudit).toHaveBeenCalledTimes(2))
    expect(api.getAudit).toHaveBeenCalledWith('dc5')
  })

  it('a refused start shows the server reason and stays on the tab', async () => {
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([proposal(1)], { job: prepareJob({ status: 'done' }) }))
    vi.spyOn(api, 'startAudit').mockRejectedValue(new ApiError(409, { detail: 'a run is already active' }))
    render(<MemoryRouter><SetupPage slug="dc5" /></MemoryRouter>)
    await userEvent.click(await screen.findByRole('button', { name: 'Audit terms' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('a run is already active')
    expect(screen.getByRole('tab', { name: /glossary/i })).toHaveAttribute('aria-selected', 'true')
  })

  it('a start that fails without a reason shows the fallback message', async () => {
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([proposal(1)], { job: prepareJob({ status: 'done' }) }))
    vi.spyOn(api, 'startAudit').mockRejectedValue('unreadable failure')
    render(<MemoryRouter><SetupPage slug="dc5" /></MemoryRouter>)
    await userEvent.click(await screen.findByRole('button', { name: 'Audit terms' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not start the term audit.')
  })

  it('a running audit disables Rescan, Ask declined terms again and Audit terms', async () => {
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([proposal(1)], { job: prepareJob({ status: 'done' }) }))
    vi.spyOn(api, 'getAudit').mockResolvedValue({ ...noAudit, job: { ...prepareJob({ status: 'running' }), summary: {} } })
    render(<MemoryRouter><SetupPage slug="dc5" /></MemoryRouter>)
    await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Rescan' })).toBeDisabled())
    expect(screen.getByRole('button', { name: 'Ask declined terms again' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Auditing terms' })).toBeDisabled()
  })

  it('the empty Reference state offers Audit terms and the Audit tab', async () => {
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([], { job: null }))
    vi.spyOn(api, 'getAudit').mockResolvedValue({ ...noAudit, counts: { ...noAudit.counts, waiting: 2 } })
    const start = vi.spyOn(api, 'startAudit').mockResolvedValue({ id: 9 })
    render(<MemoryRouter><SetupPage slug="dc5" /></MemoryRouter>)
    const header = await screen.findByRole('banner')
    const audit = within(header).getByRole('button', { name: 'Audit terms' })
    expect(within(header).getByRole('button', { name: 'Scan' }).parentElement).toBe(audit.parentElement)
    const tab = screen.getByRole('tab', { name: /audit/i })
    expect(await within(tab).findByText('2')).toBeInTheDocument()
    await userEvent.click(audit)
    expect(start).toHaveBeenCalledWith('dc5')
    expect(tab).toHaveAttribute('aria-selected', 'true')
  })

  it('a running audit disables Scan on the empty Reference state too', async () => {
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([], { job: null }))
    vi.spyOn(api, 'getAudit').mockResolvedValue({ ...noAudit, job: { ...prepareJob({ status: 'running' }), summary: {} } })
    render(<MemoryRouter><SetupPage slug="dc5" /></MemoryRouter>)
    await screen.findByText('No proposals yet.')
    await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Scan' })).toBeDisabled())
    expect(screen.getByRole('button', { name: 'Auditing terms' })).toBeDisabled()
  })

  it('the own tabs are not rebuilt when the first proposals arrive', async () => {
    const reads = vi.spyOn(api, 'getProposals')
    reads.mockResolvedValueOnce(proposalsOut([], { job: null }))
    reads.mockResolvedValue(proposalsOut([proposal(1, { key: 'Term1' })]))
    vi.spyOn(api, 'startPrepare').mockResolvedValue({ id: 3 } as never)
    render(<MemoryRouter><SetupPage slug="s" /></MemoryRouter>)
    await screen.findByText('No proposals yet.')
    await vi.waitFor(() => expect(api.getAudit).toHaveBeenCalledTimes(1))
    expect(api.getPendingForms).toHaveBeenCalledTimes(1)

    await userEvent.click(screen.getByRole('button', { name: 'Scan' }))
    expect(await screen.findByRole('heading', { level: 3, name: 'Term1' })).toBeInTheDocument()
    expect(api.getAudit).toHaveBeenCalledTimes(1)
    expect(api.getPendingForms).toHaveBeenCalledTimes(1)
  })
})
