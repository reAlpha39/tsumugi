import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '../services/api'
import { overview, readiness } from '../test/factories'
import { NeedsYouPage } from './NeedsYouPage'
import { OverviewPage } from './OverviewPage'
import { PatchPage } from './PatchPage'
import { RunPage } from './RunPage'
import { SpotCheckPage } from './SpotCheckPage'

/** `cards`: the headings that stand from the start, where the layout does not depend on the data. */
const PAGES = [
  { title: 'Overview', Page: OverviewPage, read: 'getOverview', error: 'Could not load the overview.', cards: ['Progress', 'Waiting for you', 'Last run', 'Usage', 'Files'] },
  { title: 'Patch', Page: PatchPage, read: 'getReadiness', error: 'Could not load the patch readiness.', cards: ['Game'] },
  { title: 'Triage', Page: NeedsYouPage, read: 'getLines', error: 'Could not load the queue.', cards: [] },
  { title: 'Spot-check', Page: SpotCheckPage, read: 'getSpotCheck', error: 'Could not load the spot-check.', cards: [] },
  { title: 'Pipeline', Page: RunPage, read: 'getLatestJob', error: 'Could not load the run.', cards: [] },
] as const

const never = () => new Promise<never>(() => {})

describe.each(PAGES)('$title before its first read lands', ({ title, Page, read, error, cards }) => {
  beforeEach(() => {
    vi.restoreAllMocks()
    vi.spyOn(api, 'getProject').mockImplementation(never)
    vi.spyOn(api, 'getNeedsCounts').mockImplementation(never)
  })

  it('shows its title and fixed cards, and claims nothing yet', () => {
    vi.spyOn(api, read).mockImplementation(never)

    const { container } = render(<MemoryRouter><Page slug="s" /></MemoryRouter>)

    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(title)
    expect(container.textContent).toBe([title, ...cards].join('')) // no "Not run yet", no "Nothing to triage."
    expect(screen.queryByRole('button')).toBeNull() // no Run, Build or Start a sample that may not apply
    expect(container.querySelector('[aria-busy="true"]')).toBeInTheDocument()
  })

  it('keeps its title over the error when the read fails', async () => {
    vi.spyOn(api, read).mockRejectedValue(new Error('offline'))

    const { container } = render(<MemoryRouter><Page slug="s" /></MemoryRouter>)

    expect(await screen.findByRole('alert')).toHaveTextContent(error)
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(title)
    expect(container.querySelector('[aria-busy="true"]')).toBeNull()
  })
})

describe.each(PAGES.filter(({ cards }) => cards.length > 0))('$title when its data lands', ({ title, Page, read }) => {
  it('keeps its title element and card headings, and drops the bars', async () => {
    vi.restoreAllMocks()
    vi.spyOn(api, 'getProject').mockImplementation(never)
    if (read === 'getOverview') vi.spyOn(api, read).mockResolvedValue(overview())
    else vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness())

    const { container } = render(<MemoryRouter><Page slug="s" /></MemoryRouter>)
    const heading = screen.getByRole('heading', { level: 1, name: title })
    const waiting = screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)
    expect(container.querySelectorAll('.shown-late').length).toBeGreaterThan(0)

    await waitFor(() => expect(container.querySelector('.shown-late')).toBeNull())
    expect(container.querySelector('[aria-busy="true"]')).toBeNull()
    expect(screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)).toEqual(expect.arrayContaining(waiting))
    expect(heading).toBeInTheDocument() // the same element, so nothing jumps and a reader keeps its place
  })
})
