import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, Link, Outlet, RouterProvider } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import { entry, pendingForm } from '../components/reference/entryFixtures'
import { referencePath } from '../components/reference/referenceUrl'
import * as api from '../services/api'
import { deferred } from '../test/deferred'
import { proposal, referenceState } from '../test/factories'
import { findToast, mountToaster } from '../test/toast'
import { serveWaiting } from '../test/waiting'
import type { Proposal } from '../types'
import { ReferencePage } from './ReferencePage'

// The real pages, unlike ReferencePage.test.tsx: a write that ends when its page is no longer the open one.

const term = proposal(6, { key: '灯守り' })
const accepted = { ...term, status: 'accepted' as const, payload: { ...term.payload, live: { entry: entry({ id: 12 }) } } } as Proposal

beforeEach(() => {
  vi.restoreAllMocks()
  mountToaster()
  serveWaiting({ proposals: [term] }).getStyleGuideHistory.mockResolvedValue({ style_guide: 'Keep honorifics.', cut: 10000, items: [] })
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] } as unknown as Awaited<ReturnType<typeof api.getLines>>)
  vi.spyOn(api, 'getReferenceState').mockResolvedValue(referenceState())
})

const goTo = (label: string) => userEvent.click(within(screen.getByRole('navigation')).getByRole('link', { name: label }))

function renderPages(item: string) {
  const refresh = vi.fn()
  const shell = (
    <>
      <nav>
        <Link to={referencePath('s', 'home')}>Reference</Link>
        <Link to={referencePath('s', 'style-guide')}>Style guide</Link>
        <Link to={referencePath('s', 'audit')}>Audit</Link>
      </nav>
      <Outlet context={{ refresh }} />
    </>
  )
  const router = createMemoryRouter(
    [{ path: '/p/:slug', element: shell, children: [{ path: 'reference', element: <ReferencePage slug="s" /> }] }],
    { initialEntries: [`/p/s/reference?tab=glossary&item=${item}`] },
  )
  render(<RouterProvider router={router} />)
  return { refresh, address: () => router.state.location.search }
}

/** Glossary with an Accept the server has not answered yet; `land` lets the answer in and waits until the page has dealt with it. */
async function acceptSlowly() {
  const answer = deferred<Proposal>()
  vi.spyOn(api, 'acceptProposal').mockReturnValue(answer.promise)
  const { refresh, address } = renderPages('p6')
  await userEvent.click(await screen.findByRole('button', { name: 'Accept' }))
  expect(api.acceptProposal).toHaveBeenCalledOnce()
  return {
    address,
    land: async () => {
      refresh.mockClear() // the move itself also re-reads the project
      await act(async () => answer.resolve(accepted))
      expect(await findToast()).toHaveTextContent('Accepted.')
      await waitFor(() => expect(refresh).toHaveBeenCalled()) // the counts follow, wherever the user is
    },
  }
}

test('an Accept that lands after a click on Reference leaves the user there', async () => {
  const { address, land } = await acceptSlowly()
  await goTo('Reference')
  await land()
  expect(address()).toBe('')
  expect(screen.getByRole('heading', { level: 1, name: 'Reference' })).toBeInTheDocument()
})

test('an Accept that lands while the user types on another page keeps the text and the question about it', async () => {
  const { address, land } = await acceptSlowly()
  await goTo('Style guide')
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  const box = screen.getByRole('textbox', { name: 'Style guide' })
  await userEvent.type(box, ' Use contractions.')
  await land()
  expect(address()).toBe('?tab=style-guide')
  expect(box).toBeInTheDocument()
  expect(box).toHaveValue('Keep honorifics. Use contractions.')
  await goTo('Audit')
  expect(await screen.findByRole('alertdialog')).toBeInTheDocument()
  expect(address()).toBe('?tab=style-guide')
})

test('keeping one new form moves on without a question, and the when-note typed for another still asks', async () => {
  const [patron, customer] = [pendingForm(92, 'patron'), pendingForm(93, 'customer')]
  serveWaiting({ forms: [patron, customer] }).getGlossary.mockResolvedValue([entry({ kind: 'flexible' })])
  vi.spyOn(api, 'keepGlossaryForm').mockImplementation(async () => {
    vi.mocked(api.getPendingForms).mockResolvedValue([customer])
    return {} as never
  })
  const { address } = renderPages('f92')
  await screen.findByRole('button', { name: 'Edit' })
  const notes = () => screen.getAllByRole('textbox', { name: /When should this form be used/ })
  await userEvent.type(notes()[0], 'in a shop')
  await userEvent.type(notes()[1], 'at a till')
  await userEvent.click(screen.getAllByRole('button', { name: 'Keep' })[0])
  await waitFor(() => expect(notes()).toHaveLength(1))
  expect(address()).toBe('?tab=glossary&item=e7')
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
  expect(notes()[0]).toHaveValue('at a till')
  await goTo('Audit')
  expect(await screen.findByRole('alertdialog')).toBeInTheDocument()
  expect(address()).toBe('?tab=glossary&item=e7')
})
