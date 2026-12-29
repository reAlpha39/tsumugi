import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, Outlet, RouterProvider } from 'react-router'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import * as api from '../services/api'
import { prepareJob } from '../test/factories'
import type { AuditOut, ReferenceState } from '../types'
import { ReferencePage } from './ReferencePage'
import { findToast, mountToaster, toastTone } from '../test/toast'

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

vi.mock('../components/reference/GlossaryTab', () => ({ GlossaryTab: () => <div /> }))
vi.mock('../components/reference/CharactersTab', () => ({ CharactersTab: () => <div data-testid="characters-tab" /> }))
vi.mock('../components/reference/AuditTab', () => ({ AuditTab: () => <div data-testid="audit-tab" /> }))
vi.mock('../components/reference/RoutesTab', () => ({ RoutesTab: () => <div /> }))

const noAudit: AuditOut = { job: null, counts: { waiting: 0, accepted: 0, declined: 0, rejected: 0 }, items: [] }

function state(over: Partial<ReferenceState> = {}): ReferenceState {
  return {
    job: null,
    audit_job: null,
    tabs: { glossary: 4, characters: 0, style_guide: 1, audit: 3 },
    accept_all: 2,
    reject_all: 2,
    declined: 0,
    ...over,
  }
}

function renderPage(entry = '/p/s/reference', refresh: () => void = () => {}) {
  const router = createMemoryRouter(
    [
      {
        path: '/p/:slug',
        element: <Outlet context={{ refresh }} />,
        children: [{ path: 'reference', element: <ReferencePage slug="s" /> }],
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
    vi.spyOn(api, 'getAudit').mockResolvedValue(noAudit)
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  test('renders the five tabs with their counts; a count above 0 is ochre, and Routes has none', async () => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    renderPage()
    const glossary = await screen.findByRole('tab', { name: /Glossary/ })
    expect(within(glossary).getByText('4')).toHaveClass('bg-ochre-tint')
    expect(within(screen.getByRole('tab', { name: /Characters/ })).getByText('0')).not.toHaveClass('bg-ochre-tint')
    expect(within(screen.getByRole('tab', { name: /Style guide/ })).getByText('1')).toHaveClass('bg-ochre-tint')
    expect(within(screen.getByRole('tab', { name: /Audit/ })).getByText('3')).toHaveClass('bg-ochre-tint')
    expect(screen.getByRole('tab', { name: 'Routes' })).toHaveTextContent(/^Routes$/)
    expect(screen.getAllByRole('tab')).toHaveLength(5)
  })

  test('?tab=audit opens the Audit tab; clicking Characters writes tab=characters to the URL', async () => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    const router = renderPage('/p/s/reference?tab=audit')
    expect(await screen.findByRole('tab', { name: /Audit/, selected: true })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('tab', { name: /Characters/ }))
    expect(router.state.location.search).toBe('?tab=characters')
    expect(screen.getByRole('tab', { name: /Characters/, selected: true })).toBeInTheDocument()
  })

  test('the Characters tab renders the Characters list, not the proposal queue', async () => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    renderPage('/p/s/reference?tab=characters')
    expect(await screen.findByTestId('characters-tab')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Make dirty' })).not.toBeInTheDocument()
  })

  test('the Style guide tab renders the Style guide tab, and the other tabs do not', async () => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    renderPage('/p/s/reference?tab=style-guide')
    expect(await screen.findByTestId('style-guide-tab')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('tab', { name: /Characters/ }))
    expect(screen.queryByTestId('style-guide-tab')).toBeNull()
  })

  test('the Audit tab renders the Audit tab, and Audit terms starts the audit and opens it', async () => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    vi.spyOn(api, 'startAudit').mockResolvedValue({ id: 1 } as Awaited<ReturnType<typeof api.startAudit>>)
    const router = renderPage()
    await screen.findByRole('tab', { name: /Glossary/, selected: true })
    expect(screen.queryByTestId('audit-tab')).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Audit terms' }))
    expect(await screen.findByTestId('audit-tab')).toBeInTheDocument()
    expect(api.startAudit).toHaveBeenCalledWith('s')
    expect(router.state.location.search).toBe('?tab=audit')
  })

  test('arrow, Home and End keys move between tabs', async () => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    const router = renderPage()
    const glossary = await screen.findByRole('tab', { name: /Glossary/ })
    glossary.focus()
    await userEvent.keyboard('{ArrowRight}')
    expect(router.state.location.search).toBe('?tab=characters')
    await userEvent.keyboard('{End}')
    expect(router.state.location.search).toBe('?tab=routes')
    await userEvent.keyboard('{Home}')
    expect(router.state.location.search).toBe('')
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

  test('a state read slower than two poll ticks still lands; an older reply does not overwrite a newer one', async () => {
    vi.useFakeTimers()
    const running = (glossary: number) => state({ job: prepareJob({ status: 'running' }), tabs: { glossary, characters: 0, style_guide: 1, audit: 3 } })
    const replies: ((s: ReferenceState) => void)[] = []
    vi.spyOn(api, 'getReferenceState').mockImplementation(() => new Promise((r) => replies.push(r)))
    renderPage()
    await act(() => vi.advanceTimersByTimeAsync(0))
    await act(async () => replies[0](running(4)))
    for (let i = 0; i < 3; i++) await act(() => vi.advanceTimersByTimeAsync(2000))
    expect(replies).toHaveLength(4)
    const count = () => within(screen.getByRole('tab', { name: /Glossary/ })).getByText(/^\d+$/).textContent
    await act(async () => replies[1](running(7)))
    expect(count()).toBe('7')
    await act(async () => replies[3](running(9)))
    expect(count()).toBe('9')
    await act(async () => replies[2](running(5)))
    expect(count()).toBe('9')
  })

  test('a write refreshes the shell so the nav badge follows', async () => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    vi.spyOn(api, 'rejectRemaining').mockResolvedValue({ rejected: 2 } as never)
    const refresh = vi.fn()
    renderPage('/p/s/reference', refresh)
    await screen.findByRole('tab', { name: /Glossary/ })
    refresh.mockClear()
    await userEvent.click(screen.getByRole('button', { name: 'More' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: /Reject all waiting/ }))
    expect(api.rejectRemaining).toHaveBeenCalledWith('s')
    expect(refresh).toHaveBeenCalled()
    expect(await findToast()).toHaveTextContent('Waiting proposals rejected.')
  })

  test('Accept all waiting reports what it did and a failure shows the server detail', async () => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    vi.spyOn(api, 'acceptAllProposals').mockResolvedValueOnce({ accepted: 3, skipped: 1 } as never)
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Accept all waiting' }))
    expect(await findToast()).toHaveTextContent('3 accepted, 1 skipped.')
    expect(toastTone()).toBe('success')

    vi.spyOn(api, 'acceptAllProposals').mockRejectedValueOnce(new api.ApiError(409, { detail: 'A run is going' }))
    await userEvent.click(screen.getByRole('button', { name: 'Accept all waiting' }))
    expect(await findToast()).toHaveTextContent('A run is going')
  })

  test.each([
    [{ accepted: 2, skipped: 0 }, '2 accepted.', 'success'],
    [{ accepted: 0, skipped: 4 }, '4 skipped.', 'info'],
    [{ accepted: 0, skipped: 0 }, 'Nothing was waiting.', 'info'],
  ] as const)('Accept all waiting answering %j says only what is not zero', async (answer, text, tone) => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    vi.spyOn(api, 'acceptAllProposals').mockResolvedValue(answer as never)
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Accept all waiting' }))
    expect((await findToast()).textContent).toBe(text)
    expect(toastTone()).toBe(tone)
  })

  test('with an open edit, switching tab asks before leaving; Stay keeps the tab, Discard switches', async () => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    const router = renderPage('/p/s/reference?tab=style-guide')
    await userEvent.click(await screen.findByRole('button', { name: 'Make dirty' }))
    await userEvent.click(screen.getByRole('tab', { name: /Characters/ }))
    const dialog = await screen.findByRole('alertdialog')
    expect(router.state.location.search).toBe('?tab=style-guide')
    await userEvent.click(within(dialog).getByRole('button', { name: /Stay/ }))
    expect(screen.queryByRole('alertdialog')).toBeNull()
    expect(router.state.location.search).toBe('?tab=style-guide')

    await userEvent.click(screen.getByRole('tab', { name: /Characters/ }))
    await userEvent.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: /Discard/ }))
    expect(router.state.location.search).toBe('?tab=characters')
  })

  test('after Stay, a later item write keeps the tab the user stayed on', async () => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    const router = renderPage('/p/s/reference?tab=style-guide')
    await userEvent.click(await screen.findByRole('button', { name: 'Make dirty' }))
    await userEvent.click(screen.getByRole('button', { name: 'Go to characters' }))
    await userEvent.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: /Stay/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Save and pick' }))
    expect(router.state.location.search).toBe('?tab=style-guide&item=x')
  })

  test('a tab that clears dirty and navigates in the same handler is not asked', async () => {
    vi.spyOn(api, 'getReferenceState').mockResolvedValue(state())
    const router = renderPage('/p/s/reference?tab=style-guide')
    await userEvent.click(await screen.findByRole('button', { name: 'Make dirty' }))
    await userEvent.click(screen.getByRole('button', { name: 'Save and leave' }))
    expect(screen.queryByRole('alertdialog')).toBeNull()
    expect(router.state.location.search).toBe('?tab=glossary')
    expect(screen.getByRole('tab', { name: /Glossary/, selected: true })).toBeInTheDocument()
  })
})

beforeEach(mountToaster)
