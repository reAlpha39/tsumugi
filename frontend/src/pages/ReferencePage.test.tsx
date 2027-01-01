import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { createMemoryRouter, Link, Outlet, RouterProvider, useParams } from 'react-router'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { AssistantContext, useAssistant } from '../components/assistant/assistantContext'
import { REFERENCE_PAGES } from '../components/reference/referencePages'
import { referencePath } from '../components/reference/referenceUrl'
import * as api from '../services/api'
import { deferred } from '../test/deferred'
import { prepareJob, proposal, referenceHome, referenceState } from '../test/factories'
import type { ReferenceHomeData, ReferenceState } from '../types'
import { ReferencePage } from './ReferencePage'
import { findToast, mountToaster, toastTone } from '../test/toast'
import { serveWaiting } from '../test/waiting'

vi.mock('../components/reference/StyleGuideTab', async () => {
  const { useNavigate } = await import('react-router')
  const { useReferenceUrl } = await import('../components/reference/referenceUrl')
  return {
    StyleGuideTab: ({ onDirtyChange }: { onDirtyChange: (dirty: boolean) => void }) => {
      const navigate = useNavigate()
      const url = useReferenceUrl()
      return (
        <div data-testid="style-guide-tab">
          <button onClick={() => onDirtyChange(true)}>Make dirty</button>
          <button onClick={() => url.setTab('characters')}>Go to characters</button>
          <button
            onClick={() => {
              onDirtyChange(false)
              url.setItem('x')
            }}
          >
            Save and pick
          </button>
          <button
            onClick={() => {
              onDirtyChange(false)
              navigate('?tab=glossary')
            }}
          >
            Save and leave
          </button>
        </div>
      )
    },
  }
})

vi.mock('../components/reference/GlossaryTab', () => ({ GlossaryTab: () => <div data-testid="glossary-tab" /> }))
vi.mock('../components/reference/CharactersTab', () => ({ CharactersTab: () => <div data-testid="characters-tab" /> }))
vi.mock('../components/reference/AuditTab', () => ({ AuditTab: () => <div data-testid="audit-tab" /> }))
vi.mock('../components/reference/RoutesTab', () => ({ RoutesTab: () => <div data-testid="routes-tab"><h1>Routes</h1></div> })) // draws its own title

function state(over: Partial<ReferenceState> = {}): ReferenceState {
  return referenceState({ tabs: { glossary: 4, characters: 0, style_guide: 1, audit: 3 }, accept_all: 2, reject_all: 2, ...over })
}

/** The page beside the links the sidebar has, and a button for what the assistant does. */
function Shell({ refresh }: { refresh: () => void }) {
  const [changes, setChanges] = useState(0)
  const assistant = useAssistant()
  return (
    <AssistantContext value={{ ...assistant, changes }}>
      <nav>
        <Link to={referencePath('s', 'home')}>Reference</Link>
        {REFERENCE_PAGES.map(({ key, label }) => <Link key={key} to={referencePath('s', key)}>{label}</Link>)}
      </nav>
      <button onClick={() => setChanges((n) => n + 1)}>Assistant change</button>
      <Outlet context={{ refresh }} />
    </AssistantContext>
  )
}

const goTo = (label: string) =>
  userEvent.click(within(screen.getByRole('navigation')).getByRole('link', { name: label }))
const title = () => screen.getByRole('heading', { level: 1 }).textContent

// Without a key, as `WithSlug` in App.tsx: the page stays when the project changes.
function Page() {
  return <ReferencePage slug={useParams().slug!} />
}

function renderPage(entry = '/p/s/reference', refresh: () => void = () => {}) {
  const router = createMemoryRouter(
    [
      {
        path: '/p/:slug',
        element: <Shell refresh={refresh} />,
        children: [{ path: 'reference', element: <Page /> }],
      },
    ],
    { initialEntries: [entry] },
  )
  render(<RouterProvider router={router} />)
  return router
}

describe('ReferencePage', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    serveWaiting()
    vi.spyOn(api, 'getReferenceHome').mockResolvedValue(referenceHome())
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  test.each([
    ['', 'Reference', null],
    ['?tab=glossary', 'Glossary', 'glossary-tab'],
    ['?tab=characters', 'Characters', 'characters-tab'],
    ['?tab=style-guide', 'Style guide', 'style-guide-tab'],
    ['?tab=audit', 'Audit', 'audit-tab'],
    ['?tab=routes', 'Routes', 'routes-tab'],
  ])('the address %s has the title %s and only its own page, without tabs', async (search, name, page) => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    renderPage(`/p/s/reference${search}`)
    expect(await screen.findByRole('heading', { level: 1, name })).toBeInTheDocument()
    expect(screen.queryAllByTestId(/-tab$/).map((el) => el.dataset.testid)).toEqual(page ? [page] : [])
    expect(screen.queryByRole('tablist')).toBeNull()
    expect(screen.queryByRole('tab')).toBeNull()
  })

  test('a sidebar link opens its page and leaves the one before', async () => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    const router = renderPage('/p/s/reference?tab=audit')
    expect(await screen.findByTestId('audit-tab')).toBeInTheDocument()
    await goTo('Characters')
    expect(router.state.location.search).toBe('?tab=characters')
    expect(title()).toBe('Characters')
    expect(screen.getByTestId('characters-tab')).toBeInTheDocument()
    expect(screen.queryByTestId('audit-tab')).toBeNull()
  })

  test('the run buttons and the menu are on Reference only', async () => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    renderPage()
    const names = ['Audit terms', 'Accept 2 waiting', 'Run Reference', 'More']
    expect(await screen.findByRole('button', { name: 'Accept 2 waiting' })).toBeInTheDocument()
    for (const name of names) expect(screen.getByRole('button', { name })).toBeInTheDocument()
    for (const { label } of REFERENCE_PAGES) {
      await goTo(label)
      expect(title()).toBe(label)
      for (const name of names) expect(screen.queryByRole('button', { name })).toBeNull()
    }
  })

  test('a run shows its pill on the pages it works on', async () => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state({ job: prepareJob({ status: 'running', finished_at: null }) }))
    renderPage('/p/s/reference?tab=glossary')
    await userEvent.click(await screen.findByRole('link', { name: 'Running' }))
    expect(title()).toBe('Reference')
    expect(screen.getByText('Running')).toBeInTheDocument()
    await goTo('Audit')
    expect(screen.queryByText('Running')).toBeNull()
    await goTo('Routes')
    expect(screen.queryByText('Running')).toBeNull()
  })

  test('Audit terms starts the audit and leaves the address alone', async () => {
    vi.spyOn(api, 'getReferenceState')
      .mockResolvedValueOnce(state())
      .mockResolvedValue(state({ audit_job: prepareJob({ status: 'queued', started_at: null, finished_at: null }) }))
    vi.spyOn(api, 'startAudit').mockResolvedValue({ id: 1 } as Awaited<ReturnType<typeof api.startAudit>>)
    const router = renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Audit terms' }))
    expect(await screen.findByText('Auditing')).toBeInTheDocument()
    expect(api.startAudit).toHaveBeenCalledWith('s')
    expect(router.state.location.pathname + router.state.location.search).toBe('/p/s/reference')
    expect(title()).toBe('Reference')
  })

  test('a move to another page reads the state and the project again, and new counts refresh the shell once more', async () => {
    const get = vi
      .spyOn(api, 'getReferenceState')
      .mockResolvedValueOnce(state())
      .mockResolvedValue(state({ tabs: { glossary: 4, characters: 0, style_guide: 1, audit: 5 } }))
    const refresh = vi.fn()
    renderPage('/p/s/reference?tab=glossary', refresh)
    await waitFor(() => expect(refresh).toHaveBeenCalled())
    expect(get).toHaveBeenCalledTimes(1)
    refresh.mockClear()
    await goTo('Audit')
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(2)) // the move, then the new counts
    expect(get).toHaveBeenCalledTimes(2)
  })

  test('the first load refreshes the shell once, and so does a move that brings the same counts', async () => {
    const get = vi.spyOn(api, 'getReferenceState').mockImplementation(async () => state())
    const refresh = vi.fn()
    renderPage('/p/s/reference', refresh)
    await screen.findByRole('button', { name: 'Accept 2 waiting' })
    await act(async () => {})
    expect(refresh).toHaveBeenCalledTimes(1)
    await goTo('Audit')
    await waitFor(() => expect(get).toHaveBeenCalledTimes(2))
    await act(async () => {})
    expect(refresh).toHaveBeenCalledTimes(2)
  })

  const cardTitles = () => screen.queryAllByRole('heading', { level: 2 }).map((h) => h.textContent)

  test('Reference has its cards, with their titles while the state loads, and no other page has them', async () => {
    vi.spyOn(api, 'getReferenceState').mockReturnValue(new Promise(() => {}))
    renderPage()
    expect(cardTitles()).toEqual(['Decisions', 'In use now', 'Last Reference run', 'Last term audit', 'Missing details'])
    await goTo('Glossary')
    expect(cardTitles()).toEqual([])
  })

  test('a state that fails to load shows no cards', async () => {
    vi.spyOn(api, 'getReferenceState').mockRejectedValue(new Error('down'))
    renderPage()
    await screen.findByText('Could not load Reference.')
    expect(cardTitles()).toEqual([])
  })

  test.each([['', 'Reference'], ['?tab=glossary', 'Glossary']])('a state that fails to load says so under the title (%s)', async (search, name) => {
    vi.spyOn(api, 'getReferenceState').mockRejectedValue(new Error('down'))
    renderPage(`/p/s/reference${search}`)
    const notice = await screen.findByText('Could not load Reference.')
    expect(screen.getByRole('heading', { level: 1, name }).compareDocumentPosition(notice)).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
  })

  test('while a run is active the state is read again every 2 seconds and stops when it ends', async () => {
    vi.useFakeTimers()
    const running = state({ job: prepareJob({ status: 'running' }) })
    const get = vi
      .spyOn(api, 'getReferenceState')
      .mockResolvedValueOnce(running)
      .mockResolvedValueOnce(running)
      .mockResolvedValue(state())
    renderPage()
    await act(() => vi.advanceTimersByTimeAsync(0))
    expect(get).toHaveBeenCalledTimes(1)
    await act(() => vi.advanceTimersByTimeAsync(2000))
    expect(get).toHaveBeenCalledTimes(2)
    await act(() => vi.advanceTimersByTimeAsync(2000))
    expect(get).toHaveBeenCalledTimes(3)
    await act(() => vi.advanceTimersByTimeAsync(6000))
    expect(get).toHaveBeenCalledTimes(3)
  })

  test.each(['job', 'audit_job'] as const)('a stopped %s is polled until the server has written its end', async (key) => {
    vi.useFakeTimers()
    const stopping = state({ [key]: prepareJob({ status: 'cancelled', finished_at: null }) })
    const get = vi
      .spyOn(api, 'getReferenceState')
      .mockResolvedValueOnce(stopping)
      .mockResolvedValueOnce(stopping)
      .mockResolvedValue(state({ [key]: prepareJob({ status: 'cancelled' }) }))
    renderPage()
    await act(() => vi.advanceTimersByTimeAsync(0))
    await act(() => vi.advanceTimersByTimeAsync(2000))
    expect(get).toHaveBeenCalledTimes(2)
    expect(screen.getByText('Stopping')).toBeInTheDocument()
    await act(() => vi.advanceTimersByTimeAsync(2000))
    expect(get).toHaveBeenCalledTimes(3)
    expect(screen.queryByText('Stopping')).toBeNull()
    await act(() => vi.advanceTimersByTimeAsync(6000))
    expect(get).toHaveBeenCalledTimes(3)
  })

  test('a state read slower than two poll ticks still lands; an older reply does not overwrite a newer one', async () => {
    vi.useFakeTimers()
    const running = (accept_all: number) => state({ job: prepareJob({ status: 'running' }), accept_all })
    const replies: ((s: ReferenceState) => void)[] = []
    vi.spyOn(api, 'getReferenceState').mockImplementation(() => new Promise((r) => replies.push(r)))
    renderPage()
    await act(() => vi.advanceTimersByTimeAsync(0))
    await act(async () => replies[0](running(4)))
    for (let i = 0; i < 3; i++) await act(() => vi.advanceTimersByTimeAsync(2000))
    expect(replies).toHaveLength(4)
    const accept = () => screen.getByRole('button', { name: /^Accept/ }).textContent
    await act(async () => replies[1](running(7)))
    expect(accept()).toBe('Accept 7 waiting')
    await act(async () => replies[3](running(9)))
    expect(accept()).toBe('Accept 9 waiting')
    await act(async () => replies[2](running(5)))
    expect(accept()).toBe('Accept 9 waiting')
  })

  test('what waits is read again after a header action and an assistant change, but not after an action that failed', async () => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    const reads = vi.mocked(api.getPendingForms)
    renderPage()
    await screen.findByRole('button', { name: 'Accept 2 waiting' })
    await waitFor(() => expect(reads).toHaveBeenCalledTimes(1))

    vi.spyOn(api, 'acceptAllProposals').mockRejectedValueOnce(new Error('down')).mockResolvedValueOnce({ accepted: 0, skipped: 2 } as never)
    await userEvent.click(screen.getByRole('button', { name: 'Accept 2 waiting' }))
    expect(await findToast()).toHaveTextContent('down')
    expect(reads).toHaveBeenCalledTimes(1)

    await userEvent.click(screen.getByRole('button', { name: 'Accept 2 waiting' }))
    await waitFor(() => expect(reads).toHaveBeenCalledTimes(2))

    await userEvent.click(screen.getByRole('button', { name: 'Assistant change' }))
    await waitFor(() => expect(reads).toHaveBeenCalledTimes(3))
  })

  test('a poll that brings the same state does not read again what waits', async () => {
    vi.useFakeTimers()
    const get = vi.spyOn(api, 'getReferenceState').mockResolvedValue(state({ job: prepareJob({ status: 'running' }) }))
    renderPage()
    await act(() => vi.advanceTimersByTimeAsync(0))
    for (let i = 0; i < 2; i++) await act(() => vi.advanceTimersByTimeAsync(2000))
    expect(get).toHaveBeenCalledTimes(3)
    expect(api.getPendingForms).toHaveBeenCalledTimes(1)
  })

  test('a write refreshes the shell so the nav badge follows', async () => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    vi.spyOn(api, 'rejectRemaining').mockResolvedValue({ rejected: 2 } as never)
    const refresh = vi.fn()
    renderPage('/p/s/reference', refresh)
    await screen.findByRole('button', { name: 'Accept 2 waiting' })
    refresh.mockClear()
    await userEvent.click(screen.getByRole('button', { name: 'More' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: /Reject all waiting/ }))
    expect(api.rejectRemaining).toHaveBeenCalledWith('s')
    expect(refresh).toHaveBeenCalled()
    expect(await findToast()).toHaveTextContent('Waiting proposals rejected.')
  })

  test('Accept waiting reports what it did and a failure shows the server detail', async () => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    vi.spyOn(api, 'acceptAllProposals').mockResolvedValueOnce({ accepted: 3, skipped: 1 } as never)
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Accept 2 waiting' }))
    expect(await findToast()).toHaveTextContent('3 accepted, 1 skipped.')
    expect(toastTone()).toBe('success')

    vi.spyOn(api, 'acceptAllProposals').mockRejectedValueOnce(new api.ApiError(409, { detail: 'A run is going' }))
    await userEvent.click(screen.getByRole('button', { name: 'Accept 2 waiting' }))
    expect(await findToast()).toHaveTextContent('A run is going')
  })

  test.each([
    [{ accepted: 2, skipped: 0 }, '2 accepted.', 'success'],
    [{ accepted: 0, skipped: 4 }, '4 skipped.', 'info'],
    [{ accepted: 0, skipped: 0 }, 'Nothing was waiting.', 'info'],
  ] as const)('Accept waiting answering %j says only what is not zero', async (answer, text, tone) => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    vi.spyOn(api, 'acceptAllProposals').mockResolvedValue(answer as never)
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Accept 2 waiting' }))
    expect((await findToast()).textContent).toBe(text)
    expect(toastTone()).toBe(tone)
  })

  test('with an open edit, a sidebar link asks before leaving; Stay keeps the page, Discard goes', async () => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    const router = renderPage('/p/s/reference?tab=style-guide')
    await userEvent.click(await screen.findByRole('button', { name: 'Make dirty' }))
    await goTo('Characters')
    const dialog = await screen.findByRole('alertdialog')
    expect(router.state.location.search).toBe('?tab=style-guide')
    await userEvent.click(within(dialog).getByRole('button', { name: /Stay/ }))
    expect(screen.queryByRole('alertdialog')).toBeNull()
    expect(router.state.location.search).toBe('?tab=style-guide')

    await goTo('Characters')
    await userEvent.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: /Discard/ }))
    expect(router.state.location.search).toBe('?tab=characters')
  })

  test('after Stay, a later item write keeps the page the user stayed on', async () => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    const router = renderPage('/p/s/reference?tab=style-guide')
    await userEvent.click(await screen.findByRole('button', { name: 'Make dirty' }))
    await userEvent.click(screen.getByRole('button', { name: 'Go to characters' }))
    await userEvent.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: /Stay/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Save and pick' }))
    expect(router.state.location.search).toBe('?tab=style-guide&item=x')
  })

  test('a page that clears dirty and navigates in the same handler is not asked', async () => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    const router = renderPage('/p/s/reference?tab=style-guide')
    await userEvent.click(await screen.findByRole('button', { name: 'Make dirty' }))
    await userEvent.click(screen.getByRole('button', { name: 'Save and leave' }))
    expect(screen.queryByRole('alertdialog')).toBeNull()
    expect(router.state.location.search).toBe('?tab=glossary')
    expect(title()).toBe('Glossary')
  })
})

beforeEach(mountToaster)

describe('Reference stays while one of its pages shows', () => {
  const tabs = { glossary: 60, characters: 1, style_guide: 1, audit: 1 }
  const many = Array.from({ length: 60 }, (_, i) => proposal(i + 1, 'glossary', { key: `語${i + 1}` }))
  const added = (japanese: string): ReferenceHomeData =>
    referenceHome({ added: [{ job_id: 3, kind: 'prepare', started_at: '2026-12-28T10:20:00Z', rows: [{ id: 1, page: 'glossary', item: 'e1', japanese, english: 'added', why: 'Why.' }] }] })

  /** How often each read behind Decisions has been made. */
  const reads = () =>
    [api.getReferenceHome, api.getProposals, api.getPendingForms, api.getEntryFlags, api.getSpeakers, api.getCharacters, api.getAudit]
      .map((read) => vi.mocked(read).mock.calls.length)
  const chip = (name: string) => within(screen.getByRole('group', { name: 'Filter decisions' })).getByRole('button', { name })
  const rows = () => within(screen.getByRole('region', { name: 'Decision list' })).queryAllByRole('link')
  // A hidden page is still in the document, so a query by role would not find it either way.
  const decisions = () => document.getElementById('decisions')

  beforeEach(() => {
    vi.restoreAllMocks()
    serveWaiting({ proposals: many })
    vi.spyOn(api, 'getReferenceHome').mockResolvedValue(added('潮見坂'))
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state({ tabs }))
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  test('Back finds the filter and every row again, and reads each once more while they stand', async () => {
    const router = renderPage()
    await userEvent.click(chip('Glossary'))
    await userEvent.click(await screen.findByRole('button', { name: 'Show all 60' }))
    expect(rows()).toHaveLength(61)
    const before = reads()
    expect(before).not.toContain(0)
    await goTo('Glossary')
    expect(decisions()).not.toBeNull()
    expect(screen.queryByRole('region', { name: 'Decision list' })).toBeNull()
    vi.mocked(api.getReferenceHome).mockReturnValue(new Promise(() => {}))
    vi.mocked(api.getProposals).mockReturnValue(new Promise(() => {}))
    await act(() => router.navigate(-1))
    expect(chip('Glossary')).toHaveAttribute('aria-pressed', 'true')
    expect(rows()).toHaveLength(61)
    expect(reads()).toEqual(before.map((n) => n * 2))
  })

  test('nothing is asked while it is hidden, and the next visit asks once', async () => {
    vi.useFakeTimers()
    const running = (glossary: number) => state({ tabs: { ...tabs, glossary }, job: prepareJob({ status: 'running' }) })
    const get = vi.mocked(api.getReferenceState).mockResolvedValue(running(60))
    const router = renderPage()
    await act(() => vi.advanceTimersByTimeAsync(0))
    const before = reads()
    await act(() => router.navigate('?tab=glossary'))
    get.mockResolvedValue(running(61))
    const polls = get.mock.calls.length
    for (let i = 0; i < 2; i++) await act(() => vi.advanceTimersByTimeAsync(2000))
    expect(get.mock.calls.length).toBeGreaterThan(polls + 1)
    expect(reads()).toEqual(before)
    await act(() => router.navigate(-1))
    await act(() => vi.advanceTimersByTimeAsync(0))
    // The proposals are asked per kind: 6 calls a round.
    expect(reads()).toEqual(before.map((n, i) => n + before[i]))
  })

  test('an answer that lands while it is hidden is left, and the next visit reads anew', async () => {
    const first = deferred<ReferenceHomeData>()
    vi.mocked(api.getReferenceHome).mockReturnValueOnce(first.promise)
    const router = renderPage()
    await screen.findByRole('button', { name: 'Accept 2 waiting' })
    await goTo('Glossary')
    await act(async () => first.resolve(added('古い町')))
    await act(() => router.navigate(-1))
    expect(await screen.findByText('潮見坂')).toBeInTheDocument()
    expect(screen.queryByText('古い町')).toBeNull()
  })

  test('a page opened directly has no Reference behind it', async () => {
    renderPage('/p/s/reference?tab=glossary')
    await screen.findByTestId('glossary-tab')
    await act(async () => {})
    expect(decisions()).toBeNull()
    expect(api.getReferenceHome).not.toHaveBeenCalled()
  })

  test('another project starts with All, and has no Reference behind a page opened directly', async () => {
    const router = renderPage()
    await userEvent.click(chip('Glossary'))
    await act(() => router.navigate('/p/t/reference'))
    expect(chip('All')).toHaveAttribute('aria-pressed', 'true')
    await act(() => router.navigate('/p/u/reference?tab=glossary'))
    expect(decisions()).toBeNull()
    expect(api.getReferenceHome).not.toHaveBeenCalledWith('u')
  })
})
