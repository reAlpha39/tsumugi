import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '../../services/api'
import { ApiError } from '../../services/api'
import { proposal } from '../../test/factories'
import type { EntryFlag, GlossaryProposal } from '../../types'
import { FlaggedItems } from './FlaggedItems'

const judged = (reason: string) => ({ verdict: 'flag', reason, runner: 'judge-runner' })
const flaggedProposal = (id: number, reason = 'The English reads as a name, not a term'): GlossaryProposal => {
  const base = proposal(id, { status: 'flagged', key: `秤事${id}` })
  return { ...base, payload: { ...base.payload, kind: 'flexible' as const, judged: judged(reason) } }
}
const flag: EntryFlag = {
  id: 5, entry_id: 1, source_term: '聖杯', main_form: 'Grail', text: 'the Cup',
  reason: 'entry already has 4 forms', line_id: 77, created_at: '2026-11-06T00:00:00',
}

function mount(proposals: GlossaryProposal[] = [], onProposalsChange = vi.fn().mockResolvedValue(undefined), onFlagCount = vi.fn()) {
  render(<MemoryRouter><FlaggedItems slug="dc5" proposals={proposals} onFlagCount={onFlagCount} onProposalsChange={onProposalsChange} /></MemoryRouter>)
  return { onFlagCount, onProposalsChange }
}

describe('FlaggedItems', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    vi.spyOn(api, 'getEntryFlags').mockResolvedValue([])
  })

  it('shows an empty state when nothing is flagged', async () => {
    const { onFlagCount } = mount()
    expect(await screen.findByText('Nothing flagged.')).toBeInTheDocument()
    expect(onFlagCount).toHaveBeenLastCalledWith(0)
  })

  it('lists a flagged proposal with term, English, kind and the judge reason', async () => {
    mount([flaggedProposal(1)])
    const card = await screen.findByRole('article', { name: /秤事1 flagged proposal/ })
    expect(within(card).getByText('Hakarigoto')).toBeInTheDocument()
    expect(within(card).getByText('Flexible')).toBeInTheDocument()
    expect(within(card).getByText('The English reads as a name, not a term')).toBeInTheDocument()
    expect(screen.queryByText('Nothing flagged.')).not.toBeInTheDocument()
  })

  it('shows the check that flagged an edit, the English the judge proposed as a suggestion and its own reason', async () => {
    const base = flaggedProposal(2)
    const gated = { ...base, payload: { ...base.payload, judged: { verdict: 'flag', reason: 'Should be lowercase', runner: 'judge-runner', gate: 'edited English appears in no translated sample', english: 'sports festival faction' } } }
    mount([gated])
    const card = await screen.findByRole('article', { name: /秤事2 flagged proposal/ })
    expect(within(card).getByText('Why it was flagged')).toBeInTheDocument()
    expect(within(card).getByText('edited English appears in no translated sample')).toBeInTheDocument()
    expect(within(card).getByText('The judge suggests')).toBeInTheDocument()
    expect(within(card).getByText('sports festival faction')).toBeInTheDocument()
    expect(within(card).queryByText('The judge proposed')).not.toBeInTheDocument()
    expect(within(card).getByText("The judge's reason")).toBeInTheDocument()
    expect(within(card).getByText('Should be lowercase')).toBeInTheDocument()
    expect(within(card).queryByText('Why the judge flagged it')).not.toBeInTheDocument()
  })

  const withJudged = (id: number, extra: Record<string, unknown>): GlossaryProposal => {
    const base = flaggedProposal(id)
    return { ...base, payload: { ...base.payload, judged: { ...judged('Drop the honorific'), ...extra } } } as GlossaryProposal
  }

  it('shows the judge suggestion and accepts with exactly those fields', async () => {
    const suggest = { english: 'Mr. Boyfriend', kind: 'flexible', category: 'other' }
    const accept = vi.spyOn(api, 'acceptProposal').mockResolvedValue({ ...flaggedProposal(3), status: 'accepted' })
    mount([withJudged(3, { suggest })])
    const card = await screen.findByRole('article', { name: /秤事3/ })
    expect(within(card).getByText('The judge suggests')).toBeInTheDocument()
    expect(within(card).getByText('Mr. Boyfriend · Flexible · other')).toBeInTheDocument()
    await userEvent.click(within(card).getByRole('button', { name: 'Accept suggestion' }))
    expect(accept).toHaveBeenCalledWith('dc5', 3, suggest)
  })

  it('shows a kind-only suggestion as the kind alone', async () => {
    mount([withJudged(4, { suggest: { kind: 'flexible' } })])
    const card = await screen.findByRole('article', { name: /秤事4/ })
    const row = within(card).getByText('The judge suggests').parentElement as HTMLElement
    expect(within(row).getByText('Flexible')).toBeInTheDocument()
  })

  it('shows an entry note suggestion as Note: text', async () => {
    mount([withJudged(5, { suggest: { entry_note: 'Used as a nickname' } })])
    const card = await screen.findByRole('article', { name: /秤事5/ })
    expect(within(card).getByText('Note: Used as a nickname')).toBeInTheDocument()
  })

  it('reads an older flag with only judged.english as the suggestion', async () => {
    const accept = vi.spyOn(api, 'acceptProposal').mockResolvedValue({ ...flaggedProposal(6), status: 'accepted' })
    mount([withJudged(6, { gate: 'edited English appears in no translated sample', english: 'Boyfriend' })])
    const card = await screen.findByRole('article', { name: /秤事6/ })
    expect(within(card).getByText('edited English appears in no translated sample')).toBeInTheDocument()
    expect(within(card).getByText('Boyfriend')).toBeInTheDocument()
    await userEvent.click(within(card).getByRole('button', { name: 'Accept suggestion' }))
    expect(accept).toHaveBeenCalledWith('dc5', 6, { english: 'Boyfriend' })
  })

  it('shows no suggestion row or button when the judge gave none', async () => {
    mount([flaggedProposal(7)])
    const card = await screen.findByRole('article', { name: /秤事7/ })
    expect(within(card).queryByText('The judge suggests')).not.toBeInTheDocument()
    expect(within(card).queryByRole('button', { name: 'Accept suggestion' })).not.toBeInTheDocument()
    for (const name of ['Accept', 'Edit', 'Reject']) expect(within(card).getByRole('button', { name })).toBeInTheDocument()
  })

  it('accepts a flagged proposal as it stands and tells the page to re-read', async () => {
    const accept = vi.spyOn(api, 'acceptProposal').mockResolvedValue({ ...flaggedProposal(1), status: 'accepted' })
    const { onProposalsChange } = mount([flaggedProposal(1)])
    const card = await screen.findByRole('article', { name: /秤事1/ })
    await userEvent.click(within(card).getByRole('button', { name: 'Accept' }))
    expect(accept).toHaveBeenCalledWith('dc5', 1, undefined)
    expect(onProposalsChange).toHaveBeenCalledTimes(1)
  })

  it('rejects a flagged proposal', async () => {
    const reject = vi.spyOn(api, 'rejectProposal').mockResolvedValue({ ...flaggedProposal(1), status: 'rejected' })
    const { onProposalsChange } = mount([flaggedProposal(1)])
    const card = await screen.findByRole('article', { name: /秤事1/ })
    await userEvent.click(within(card).getByRole('button', { name: 'Reject' }))
    expect(reject).toHaveBeenCalledWith('dc5', 1)
    expect(onProposalsChange).toHaveBeenCalledTimes(1)
  })

  it('edits the fields in the proposal detail and accepts with the edit', async () => {
    const accept = vi.spyOn(api, 'acceptProposal').mockResolvedValue({ ...flaggedProposal(1), status: 'accepted' })
    mount([flaggedProposal(1)])
    const card = await screen.findByRole('article', { name: /秤事1/ })
    await userEvent.click(within(card).getByRole('button', { name: 'Edit' }))
    const detail = await screen.findByRole('region', { name: 'Proposal detail' })
    const english = within(detail).getByLabelText('English')
    await userEvent.clear(english)
    await userEvent.type(english, 'Scale ritual')
    await userEvent.click(within(detail).getByRole('button', { name: 'Accept' }))
    expect(accept).toHaveBeenCalledWith('dc5', 1, expect.objectContaining({ english: 'Scale ritual' }))
  })

  it('shows an entry flag with the form, the reason and a line link, and dismisses it', async () => {
    const get = vi.spyOn(api, 'getEntryFlags').mockResolvedValue([flag, { ...flag, id: 6, reason: "a character's name stays fixed", line_id: null }])
    const dismiss = vi.spyOn(api, 'removeGlossaryForm').mockImplementation(async () => { get.mockResolvedValue([]) })
    const { onFlagCount } = mount()
    const [card] = await screen.findAllByRole('article', { name: /聖杯 entry flag/ })
    expect(within(card).getByText('Main form: Grail')).toBeInTheDocument()
    expect(within(card).getByText('the Cup')).toBeInTheDocument()
    expect(within(card).getByText('entry already has 4 forms')).toBeInTheDocument()
    expect(within(card).getByRole('link', { name: '#77' })).toHaveAttribute('href', '/p/dc5/lines?line=77')
    expect(screen.getByText("a character's name stays fixed")).toBeInTheDocument()
    expect(onFlagCount).toHaveBeenLastCalledWith(2)
    await userEvent.click(within(card).getByRole('button', { name: 'Dismiss' }))
    expect(dismiss).toHaveBeenCalledWith('dc5', 5)
    expect(await screen.findByText('Nothing flagged.')).toBeInTheDocument()
    expect(onFlagCount).toHaveBeenLastCalledWith(0)
  })

  it('refreshes the list, with no error left behind, when the flag was already dismissed elsewhere', async () => {
    const get = vi.spyOn(api, 'getEntryFlags').mockResolvedValue([flag])
    vi.spyOn(api, 'removeGlossaryForm').mockImplementation(async () => {
      get.mockResolvedValue([])
      throw new ApiError(404, { detail: 'form not found' })
    })
    mount()
    await userEvent.click(await screen.findByRole('button', { name: 'Dismiss' }))
    expect(await screen.findByText('Nothing flagged.')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows the message and re-reads when a proposal was settled elsewhere (409)', async () => {
    vi.spyOn(api, 'acceptProposal').mockRejectedValue(new ApiError(409, { detail: 'proposal is already accepted' }))
    const { onProposalsChange } = mount([flaggedProposal(1)])
    await userEvent.click(await screen.findByRole('button', { name: 'Accept' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('proposal is already accepted')
    expect(onProposalsChange).toHaveBeenCalledTimes(1)
  })

  it('keeps the flagged proposals visible above a load error and clears it on retry', async () => {
    const get = vi.spyOn(api, 'getEntryFlags').mockRejectedValue(new Error('boom'))
    mount([flaggedProposal(1)])
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load flagged items.')
    expect(screen.getByRole('article', { name: /秤事1/ })).toBeInTheDocument()
    expect(screen.queryByText('Nothing flagged.')).not.toBeInTheDocument()
    get.mockResolvedValue([flag])
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByRole('article', { name: /聖杯 entry flag/ })).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('says the list could not be refreshed, not that the accept failed, when only the reload fails', async () => {
    const get = vi.spyOn(api, 'getEntryFlags').mockResolvedValue([])
    vi.spyOn(api, 'acceptProposal').mockImplementation(async () => {
      get.mockRejectedValue(new Error('boom'))
      return { ...flaggedProposal(1), status: 'accepted' }
    })
    mount([flaggedProposal(1)])
    await userEvent.click(await screen.findByRole('button', { name: 'Accept' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not refresh the list.')
    expect(screen.queryByText('Could not accept proposal.')).not.toBeInTheDocument()
  })

  it('wraps a 300-character reason and a long term inside the card', async () => {
    const long = 'x'.repeat(300)
    mount([flaggedProposal(1, long)])
    expect((await screen.findByText(long)).className).toMatch(/overflow-wrap:anywhere/)
    expect(screen.getByRole('heading', { name: '秤事1' }).className).toMatch(/overflow-wrap:anywhere/)
  })
})
