import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import { styleGuideProposal } from '../../test/factories'
import type { ProposalsOut, StyleGuideHistoryOut } from '../../types'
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
