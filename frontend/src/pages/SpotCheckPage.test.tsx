import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '../services/api'
import { deferred } from '../test/deferred'
import { detail, line, spotCheck, spotItem } from '../test/factories'
import type { SpotItem } from '../types'
import { SpotCheckPage } from './SpotCheckPage'
import { findToast, mountToaster, toastTone } from '../test/toast'

describe('SpotCheckPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    vi.spyOn(api, 'getLineDetail').mockImplementation(async (_slug, id) => detail(id))
    vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [] })
  })

  it('shows Start a sample when there is no sample', async () => {
    vi.spyOn(api, 'getSpotCheck').mockResolvedValue({ pool: 50, sample: null })
    const start = vi.spyOn(api, 'startSpotSample').mockResolvedValue(spotCheck([spotItem(1), spotItem(2)]))

    render(
      <MemoryRouter>
        <SpotCheckPage slug="s" />
      </MemoryRouter>,
    )

    expect(await screen.findByRole('heading', { level: 2, name: 'No sample yet' })).toBeInTheDocument()
    expect(screen.getByText('50 lines waiting to be sampled')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Start a sample' }))
    expect(start).toHaveBeenCalledWith('s')
    expect(await screen.findByRole('region', { name: 'Queue' })).toBeInTheDocument()
    expect(await findToast()).toHaveTextContent('Sample started.')
  })

  it('says nothing to spot-check when the pool is empty', async () => {
    vi.spyOn(api, 'getSpotCheck').mockResolvedValue({ pool: 0, sample: null })

    render(
      <MemoryRouter>
        <SpotCheckPage slug="s" />
      </MemoryRouter>,
    )

    expect(await screen.findByRole('heading', { level: 2, name: 'Nothing to spot-check yet' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /start a sample/i })).toBeNull()
    expect(screen.getByRole('link', { name: 'Go to Pipeline' })).toHaveAttribute('href', '/p/s/pipeline')
  })

  it('a filter with no lines says so, and the other side says no line is selected', async () => {
    vi.spyOn(api, 'getSpotCheck').mockResolvedValue(spotCheck([spotItem(1, 'good')]))
    render(
      <MemoryRouter>
        <SpotCheckPage slug="s" />
      </MemoryRouter>,
    )

    const queue = await screen.findByRole('region', { name: 'Queue' })
    expect(queue).toHaveTextContent('Nothing left to check.')
    expect(screen.queryByText('No line selected.')).toBeNull() // the judged line stays open
    await userEvent.click(screen.getByRole('button', { name: /^Sent back/ }))
    expect(queue).toHaveTextContent('No lines sent back.')
    expect(screen.getByText('No line selected.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /^Looks good/ }))
    expect(within(queue).getAllByRole('listitem')).toHaveLength(1)
    expect(queue).not.toHaveTextContent('No lines')
  })

  it('a sample with every line sent back says none looked good', async () => {
    vi.spyOn(api, 'getSpotCheck').mockResolvedValue(spotCheck([spotItem(1, 'back')]))
    render(
      <MemoryRouter>
        <SpotCheckPage slug="s" />
      </MemoryRouter>,
    )
    const queue = await screen.findByRole('region', { name: 'Queue' })
    await userEvent.click(screen.getByRole('button', { name: /^Looks good \d/ }))
    expect(queue).toHaveTextContent('No lines marked good.')
  })

  it('lists only lines still to check by default; the Looks good chip lists the judged ones', async () => {
    const sample = spotCheck([
      spotItem(1, null, { line: line(1, { source: 'Line 1 to check' }) }),
      spotItem(2, 'good', { line: line(2, { source: 'Line 2 looks good' }) }),
    ])
    vi.spyOn(api, 'getSpotCheck').mockResolvedValue(sample)

    render(
      <MemoryRouter>
        <SpotCheckPage slug="s" />
      </MemoryRouter>,
    )

    const queue = await screen.findByRole('region', { name: 'Queue' })
    expect(screen.getByText('Audit a random sample of auto-accepted lines. G looks good, S sends back, J / K next, previous.')).toBeInTheDocument()
    expect(within(queue).getByText('Line 1 to check')).toBeInTheDocument()
    expect(within(queue).queryByText('Line 2 looks good')).toBeNull()

    const filterGroup = screen.getByRole('group', { name: 'Filter by verdict' })
    const looksGoodChip = within(filterGroup).getByRole('button', { name: /looks good/i })
    await userEvent.click(looksGoodChip)

    expect(within(queue).queryByText('Line 1 to check')).toBeNull()
    expect(within(queue).getByText('Line 2 looks good')).toBeInTheDocument()
  })

  it('G judges the line good and moves to the next line still to check', async () => {
    const sample = spotCheck([spotItem(1), spotItem(2)])
    vi.spyOn(api, 'getSpotCheck').mockResolvedValue(sample)
    const judge = vi.spyOn(api, 'judgeLine').mockResolvedValue({
      ...spotItem(1, 'good'),
      line: line(1, { status: 'approved' }),
    })

    render(
      <MemoryRouter>
        <SpotCheckPage slug="s" />
      </MemoryRouter>,
    )

    await screen.findByRole('region', { name: 'Queue' })
    await waitFor(() => expect(api.getLineDetail).toHaveBeenCalledWith('s', 1))

    await userEvent.keyboard('g')
    expect(judge).toHaveBeenCalledWith('s', 1, 'good', null)
    expect(await findToast()).toHaveTextContent('Marked as good.')

    await waitFor(() => expect(api.getLineDetail).toHaveBeenLastCalledWith('s', 2))
    expect(screen.getByRole('button', { name: /to check 1/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /looks good 1/i })).toBeInTheDocument()
  })

  it('S sends the typed reason', async () => {
    const sample = spotCheck([spotItem(1)])
    vi.spyOn(api, 'getSpotCheck').mockResolvedValue(sample)
    const judge = vi.spyOn(api, 'judgeLine').mockResolvedValue({
      ...spotItem(1, 'back', { reason: 'Awkward phrasing' }),
      line: line(1, { status: 'drafted' }),
    })

    render(
      <MemoryRouter>
        <SpotCheckPage slug="s" />
      </MemoryRouter>,
    )

    const input = await screen.findByRole('textbox', { name: /reason for sending back/i })
    await userEvent.type(input, 'Awkward phrasing')
    expect(judge).not.toHaveBeenCalled()

    await userEvent.click(screen.getByRole('button', { name: 'Send back' }))
    expect(judge).toHaveBeenCalledWith('s', 1, 'back', 'Awkward phrasing')
    expect(await findToast()).toHaveTextContent('Sent back.')
  })

  it('G and S are plain letters in the reason box', async () => {
    const sample = spotCheck([spotItem(1)])
    vi.spyOn(api, 'getSpotCheck').mockResolvedValue(sample)
    const judge = vi.spyOn(api, 'judgeLine')

    render(
      <MemoryRouter>
        <SpotCheckPage slug="s" />
      </MemoryRouter>,
    )

    const input = await screen.findByRole('textbox', { name: /reason for sending back/i })
    await userEvent.type(input, 'gs')
    expect(judge).not.toHaveBeenCalled()
    expect(input).toHaveValue('gs')
  })

  it('a second G while the first verdict is in flight is ignored', async () => {
    const d = deferred<SpotItem>()
    const sample = spotCheck([spotItem(1), spotItem(2)])
    vi.spyOn(api, 'getSpotCheck').mockResolvedValue(sample)
    const judge = vi.spyOn(api, 'judgeLine').mockReturnValue(d.promise)

    render(
      <MemoryRouter>
        <SpotCheckPage slug="s" />
      </MemoryRouter>,
    )

    await screen.findByRole('region', { name: 'Queue' })
    await userEvent.keyboard('g')
    expect(judge).toHaveBeenCalledTimes(1)

    await userEvent.keyboard('g')
    expect(judge).toHaveBeenCalledTimes(1)

    d.resolve({ ...spotItem(1, 'good'), line: line(1) })
    await waitFor(() => expect(api.getLineDetail).toHaveBeenLastCalledWith('s', 2))
  })

  it('a verdict can be changed', async () => {
    const sample = spotCheck([
      spotItem(1, 'good', { line: line(1, { source: 'Good line' }) }),
    ])
    vi.spyOn(api, 'getSpotCheck').mockResolvedValue(sample)
    const judge = vi.spyOn(api, 'judgeLine').mockResolvedValue({
      ...spotItem(1, 'back'),
      line: line(1, { status: 'drafted' }),
    })

    render(
      <MemoryRouter>
        <SpotCheckPage slug="s" />
      </MemoryRouter>,
    )

    const filterGroup = await screen.findByRole('group', { name: 'Filter by verdict' })
    await userEvent.click(within(filterGroup).getByRole('button', { name: /looks good/i }))
    await userEvent.click(screen.getByRole('button', { name: /good line/i }))
    await userEvent.keyboard('s')

    expect(judge).toHaveBeenCalledWith('s', 1, 'back', null)
  })

  it('a 409 shows the reason and refetches the sample', async () => {
    const sample = spotCheck([spotItem(1)])
    const getCheck = vi.spyOn(api, 'getSpotCheck').mockResolvedValue(sample)
    vi.spyOn(api, 'judgeLine').mockRejectedValue(new api.ApiError(409, { detail: 'Line was modified elsewhere' }))

    render(
      <MemoryRouter>
        <SpotCheckPage slug="s" />
      </MemoryRouter>,
    )

    await screen.findByRole('region', { name: 'Queue' })
    await userEvent.keyboard('g')

    expect(await findToast()).toHaveTextContent('Line was modified elsewhere')
    expect(getCheck).toHaveBeenCalledTimes(2)
  })

  it('shows the finished banner and Next sample when nothing is left to check', async () => {
    const sample = spotCheck([spotItem(1, 'good'), spotItem(2, 'back')])
    vi.spyOn(api, 'getSpotCheck').mockResolvedValue(sample)
    const start = vi.spyOn(api, 'startSpotSample').mockResolvedValue(spotCheck([spotItem(3), spotItem(4)]))

    render(
      <MemoryRouter>
        <SpotCheckPage slug="s" />
      </MemoryRouter>,
    )

    expect(await screen.findByText('All 2 judged: 1 looks good, 1 sent back.')).toBeInTheDocument()
    const nextBtn = screen.getByRole('button', { name: 'Next sample' })
    expect(nextBtn.className).toContain('bg-indigo-solid')

    await userEvent.click(nextBtn)
    expect(start).toHaveBeenCalledWith('s')
  })

  it('says nothing is left to sample when Next sample finds no accepted lines', async () => {
    vi.spyOn(api, 'getSpotCheck').mockResolvedValue(spotCheck([spotItem(1, 'good'), spotItem(2, 'back')]))
    vi.spyOn(api, 'startSpotSample').mockRejectedValue(new api.ApiError(409, { detail: 'no accepted lines to sample' }))

    render(
      <MemoryRouter>
        <SpotCheckPage slug="s" />
      </MemoryRouter>,
    )

    await userEvent.click(await screen.findByRole('button', { name: 'Next sample' }))

    expect(await findToast()).toHaveTextContent('Nothing left to sample')
    expect(toastTone()).toBe('info')
    expect(screen.getByText('All 2 judged: 1 looks good, 1 sent back.')).toBeInTheDocument()
  })

  it('keeps the generic message when starting a sample fails for another reason', async () => {
    vi.spyOn(api, 'getSpotCheck').mockResolvedValue(spotCheck([spotItem(1, 'good')]))
    vi.spyOn(api, 'startSpotSample').mockRejectedValue(new api.ApiError(500, { detail: 'boom' }))

    render(
      <MemoryRouter>
        <SpotCheckPage slug="s" />
      </MemoryRouter>,
    )

    await userEvent.click(await screen.findByRole('button', { name: 'Next sample' }))

    expect(await findToast()).toHaveTextContent('Could not start a sample.')
  })

  it('shows the nothing-left message on the empty state when Start a sample is refused', async () => {
    vi.spyOn(api, 'getSpotCheck').mockResolvedValue({ pool: 3, sample: null })
    vi.spyOn(api, 'startSpotSample').mockRejectedValue(new api.ApiError(409, { detail: 'no accepted lines to sample' }))

    render(
      <MemoryRouter>
        <SpotCheckPage slug="s" />
      </MemoryRouter>,
    )

    await userEvent.click(await screen.findByRole('button', { name: 'Start a sample' }))

    expect(await findToast()).toHaveTextContent('Nothing left to sample')
  })

  it('J and K move the selection', async () => {
    const sample = spotCheck([
      spotItem(1, null, { line: line(1, { source: 'Line 1' }) }),
      spotItem(2, null, { line: line(2, { source: 'Line 2' }) }),
    ])
    vi.spyOn(api, 'getSpotCheck').mockResolvedValue(sample)

    render(
      <MemoryRouter>
        <SpotCheckPage slug="s" />
      </MemoryRouter>,
    )

    await screen.findByRole('region', { name: 'Queue' })
    await waitFor(() => expect(api.getLineDetail).toHaveBeenCalledWith('s', 1))

    await userEvent.keyboard('j')
    await waitFor(() => expect(api.getLineDetail).toHaveBeenLastCalledWith('s', 2))

    await userEvent.keyboard('k')
    await waitFor(() => expect(api.getLineDetail).toHaveBeenLastCalledWith('s', 1))
  })

  it('switching to an empty filter clears selection so stale detail is not shown', async () => {
    const sample = spotCheck([spotItem(1, null, { line: line(1, { source: 'Line 1' }) })])
    vi.spyOn(api, 'getSpotCheck').mockResolvedValue(sample)

    render(
      <MemoryRouter>
        <SpotCheckPage slug="s" />
      </MemoryRouter>,
    )

    await screen.findByRole('region', { name: 'Queue' })
    const filterGroup = screen.getByRole('group', { name: 'Filter by verdict' })
    await userEvent.click(within(filterGroup).getByRole('button', { name: /sent back/i }))

    expect(screen.queryByRole('heading', { level: 2, name: /line 1/i })).not.toBeInTheDocument()
  })

  it('changing a verdict in Looks good moves selection to the next item in that filter', async () => {
    const sample = spotCheck([
      spotItem(1, 'good', { line: line(1, { source: 'Good line 1' }) }),
      spotItem(2, 'good', { line: line(2, { source: 'Good line 2' }) }),
    ])
    vi.spyOn(api, 'getSpotCheck').mockResolvedValue(sample)
    vi.spyOn(api, 'judgeLine').mockResolvedValue({
      ...spotItem(1, 'back'),
      line: line(1, { status: 'drafted' }),
    })

    render(
      <MemoryRouter>
        <SpotCheckPage slug="s" />
      </MemoryRouter>,
    )

    const filterGroup = await screen.findByRole('group', { name: 'Filter by verdict' })
    await userEvent.click(within(filterGroup).getByRole('button', { name: /looks good/i }))
    await userEvent.click(screen.getByRole('button', { name: /good line 1/i }))

    await userEvent.keyboard('s')
    await waitFor(() => expect(api.getLineDetail).toHaveBeenLastCalledWith('s', 2))
  })
})

beforeEach(mountToaster)
