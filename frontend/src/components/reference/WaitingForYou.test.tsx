import { act, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, test } from 'vitest'
import { auditProposal, prepareJob, proposal, proposalsOut, referenceState, styleGuideProposal } from '../../test/factories'
import { deferred } from '../../test/deferred'
import { serveWaiting } from '../../test/waiting'
import type { AuditJob, AuditOut, ProposalsOut, ReferenceCounts, ReferenceState } from '../../types'
import { speakerTag } from './characterFixtures'
import { WaitingForYou } from './WaitingForYou'

const none: ReferenceCounts = { glossary: 0, characters: 0, style_guide: 0, audit: 0 }
const terms = (...ids: number[]) => ids.map((id) => proposal(id, { key: `語${id}` }))
const audits = (...ids: number[]) => ids.map((id) => auditProposal(id, { key: `部室${id}` }))

const ui = (state: ReferenceState | null, changeKey = 0) => (
  <MemoryRouter>
    <WaitingForYou slug="s" state={state} changeKey={changeKey} />
  </MemoryRouter>
)
const waits = (tabs: Partial<ReferenceCounts>, over: Partial<ReferenceState> = {}) => referenceState({ tabs: { ...none, ...tabs }, ...over })
/** Renders and lets the reads land. */
async function show(state: ReferenceState | null) {
  const view = render(ui(state))
  await act(async () => {})
  return { again: async (next: ReferenceState, changeKey = 0) => {
    view.rerender(ui(next, changeKey))
    await act(async () => {})
  } }
}

const card = () => screen.getByRole('heading', { level: 2 }).closest('section')!
const headings = () => screen.queryAllByRole('heading', { level: 3 }).map((h) => h.textContent)
const groupOf = (page: string) => screen.getByRole('heading', { level: 3, name: new RegExp(`^${page} `) }).parentElement!
const rowsOf = (page: string) => within(groupOf(page)).queryAllByRole('listitem').map((li) => within(li).getByRole('link'))
const names = (page: string) => rowsOf(page).map((row) => row.getAttribute('href')!.split('item=')[1])
const bars = (within: Element) => within.querySelector('.shown-late')

describe('the groups', () => {
  test('each page with something waiting has its count, a link and its first rows', async () => {
    serveWaiting({ proposals: terms(1, 2, 3, 4), speakers: [speakerTag('店主', 18), speakerTag('猫', 3)], audit: audits(1, 2, 3, 4, 5, 6, 7) })
    await show(waits({ glossary: 4, characters: 2, audit: 7 }))
    expect(screen.getByRole('heading', { level: 2, name: 'Waiting for you 13' })).toBeInTheDocument()
    expect(headings()).toEqual(['Glossary 4', 'Characters 2', 'Audit 7'])
    for (const [label, tab] of [['Glossary', 'glossary'], ['Characters', 'characters'], ['Audit', 'audit']])
      expect(screen.getByRole('link', { name: label })).toHaveAttribute('href', `/p/s/reference?tab=${tab}`)
    expect(names('Glossary')).toEqual(['p1', 'p2', 'p3', 'p4'])
    expect(rowsOf('Characters')).toHaveLength(2)
    expect(names('Audit')).toEqual(['a1', 'a2', 'a3'])
    expect(screen.getByRole('link', { name: '4 more in Audit' })).toHaveAttribute('href', '/p/s/reference?tab=audit')
    expect(screen.getAllByRole('link', { name: /more in/ })).toHaveLength(1)
  })

  test('nothing waiting says so, without a count or a request', async () => {
    const api = serveWaiting()
    await show(waits({}))
    expect(screen.getByText('Nothing is waiting for you.')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 2 })).toHaveTextContent(/^Waiting for you$/)
    for (const spy of Object.values(api)) expect(spy).not.toHaveBeenCalled()
  })

  test('before the state has loaded the card has its title and bars', async () => {
    serveWaiting()
    await show(null)
    expect(screen.getByRole('heading', { level: 2 })).toHaveTextContent(/^Waiting for you$/)
    expect(bars(card())).not.toBeNull()
    expect(screen.queryByText('Nothing is waiting for you.')).toBeNull()
  })

  test('the count is the one of the server when the rows differ, and "more" never says 0 or less', async () => {
    serveWaiting({ proposals: terms(1, 2, 3, 4, 5), audit: audits(1) })
    await show(waits({ glossary: 2, audit: 6 }))
    expect(headings()).toEqual(['Glossary 2', 'Audit 6'])
    expect(within(groupOf('Glossary')).queryByText(/more in/)).toBeNull()
    expect(within(groupOf('Audit')).getByRole('link', { name: '5 more in Audit' })).toBeInTheDocument()
  })
})

describe('a row', () => {
  test('is one link with a name that reads naturally', async () => {
    serveWaiting({ proposals: [proposal(1, { key: '灯守り', status: 'flagged' })] })
    await show(waits({ glossary: 1 }))
    const row = screen.getByRole('link', { name: '灯守り Hakarigoto Flagged' })
    expect(row).toHaveAttribute('href', '/p/s/reference?tab=glossary&item=p1')
    expect(within(row).getByText('灯守り')).toHaveAttribute('lang', 'ja')
    expect(within(row).getByText('Hakarigoto').closest('[lang]')).toBeNull()
  })

  test('carries a speaker tag whole in its address', async () => {
    serveWaiting({ speakers: [speakerTag('A&B #1', 18)] })
    await show(waits({ characters: 1 }))
    const url = new URL(screen.getByRole<HTMLAnchorElement>('link', { name: 'A&B #1 18 lines Unnamed' }).href)
    expect(url.pathname).toBe('/p/s/reference')
    expect(Object.fromEntries(new URLSearchParams(url.search))).toEqual({ tab: 'characters', item: 'tA&B #1' })
  })

  test('of the style guide opens its page, and its first text is not Japanese', async () => {
    serveWaiting({ proposals: [styleGuideProposal(1)] })
    await show(waits({ style_guide: 1 }))
    expect(screen.getByRole('link', { name: 'Style guide Guide B Proposed' })).toHaveAttribute('href', '/p/s/reference?tab=style-guide')
    expect(card().querySelector('[lang]')).toBeNull()
  })
})

describe('reading', () => {
  const step = (kind: 'batches' | 'judge_terms') => ({ summary: { step: { kind, runner: 'r', count: null } } })
  const running = (over: Parameters<typeof prepareJob>[0] = {}) =>
    prepareJob({ status: 'running', finished_at: null, chunks_done: 1, chunks_total: 5, ...step('batches'), ...over })
  const base = () => waits({ glossary: 1 }, { job: running(), audit_job: running({ id: 2 }) as AuditJob })

  test.each<[string, (s: ReferenceState) => ReferenceState]>([
    ['a count', (s) => ({ ...s, tabs: { ...s.tabs, characters: 1 } })],
    ['the status of the run', (s) => ({ ...s, job: running({ status: 'paused' }) })],
    ['the batch of the run', (s) => ({ ...s, job: running({ chunks_done: 2 }) })],
    ['the step of the run', (s) => ({ ...s, job: running(step('judge_terms')) })],
    // The step stays, so only the tally tells that the Judge flagged a row.
    ['the Judge\'s tally', (s) => ({ ...s, job: running({ summary: { ...step('batches').summary, judge: { asked: 5, flagged: 1 } } }) })],
    ['the style Judge\'s tally', (s) => ({ ...s, job: running({ summary: { ...step('batches').summary, style_judge: { asked: 5, flagged: 1 } } }) })],
    ['the status of the audit', (s) => ({ ...s, audit_job: running({ id: 2, status: 'done' }) as AuditJob })],
    ['the batch of the audit', (s) => ({ ...s, audit_job: running({ id: 2, chunks_done: 2 }) as AuditJob })],
    ['the step of the audit', (s) => ({ ...s, audit_job: running({ id: 2, ...step('judge_terms') }) as AuditJob })],
  ])('happens again when %s changes', async (_name, change) => {
    const api = serveWaiting({ proposals: terms(1) })
    const { again } = await show(base())
    expect(api.getPendingForms).toHaveBeenCalledTimes(1)
    await again(change(base()))
    expect(api.getPendingForms).toHaveBeenCalledTimes(2)
  })

  test('happens again on a change key, and not when a poll brings the same', async () => {
    const api = serveWaiting({ proposals: terms(1) })
    const { again } = await show(base())
    // What a poll may move without touching what waits.
    await again({ ...base(), accept_all: 9, job: running({ summary: { ...step('batches').summary, proposed: 4 } }) })
    expect(api.getPendingForms).toHaveBeenCalledTimes(1)
    await again(base(), 1)
    expect(api.getPendingForms).toHaveBeenCalledTimes(2)
  })

  test('each group shows bars under its heading until its own rows are there', async () => {
    const api = serveWaiting({ proposals: terms(1) })
    const late = deferred<AuditOut>()
    api.getAudit.mockReturnValue(late.promise)
    await show(waits({ glossary: 1, audit: 6 }))
    expect(names('Glossary')).toEqual(['p1'])
    expect(headings()).toEqual(['Glossary 1', 'Audit 6'])
    expect(bars(groupOf('Glossary'))).toBeNull()
    expect(bars(groupOf('Audit'))).not.toBeNull()
    expect(within(groupOf('Audit')).queryByText(/more in/)).toBeNull()
  })

  test('the old rows stay while they are read again, and an older answer that lands last changes nothing', async () => {
    const api = serveWaiting({ proposals: terms(1) })
    const { again } = await show(waits({ glossary: 1 }))
    const [older, newer] = [deferred<ProposalsOut>(), deferred<ProposalsOut>()]
    api.getProposals.mockReturnValueOnce(older.promise).mockReturnValueOnce(newer.promise)
    await again(waits({ glossary: 2 }))
    await again(waits({ glossary: 3 }))
    expect(names('Glossary')).toEqual(['p1'])
    await act(async () => newer.resolve(proposalsOut(terms(1, 2, 3))))
    expect(names('Glossary')).toEqual(['p1', 'p2', 'p3'])
    await act(async () => older.resolve(proposalsOut(terms(1, 2))))
    expect(names('Glossary')).toEqual(['p1', 'p2', 'p3'])
  })

  test('a group that was empty in between starts with bars, not with its old rows', async () => {
    const api = serveWaiting({ proposals: terms(1), audit: audits(1) })
    const { again } = await show(waits({ glossary: 1, audit: 1 }))
    await again(waits({ audit: 1 }))
    expect(headings()).toEqual(['Audit 1'])
    api.getProposals.mockReturnValue(new Promise(() => {}))
    await again(waits({ glossary: 1, audit: 1 }))
    expect(rowsOf('Glossary')).toEqual([])
    expect(bars(groupOf('Glossary'))).not.toBeNull()
  })

  test('a group whose read fails says so and the others show their rows; the next read clears it', async () => {
    const api = serveWaiting({ proposals: terms(1), audit: audits(1) })
    api.getAudit.mockRejectedValueOnce(new Error('down'))
    const { again } = await show(waits({ glossary: 1, audit: 1 }))
    expect(within(groupOf('Audit')).getByText('Could not load.')).toBeInTheDocument()
    expect(bars(groupOf('Audit'))).toBeNull()
    expect(names('Glossary')).toEqual(['p1'])
    expect(screen.getAllByText('Could not load.')).toHaveLength(1)
    await again(waits({ glossary: 1, audit: 1 }), 1)
    expect(screen.queryByText('Could not load.')).toBeNull()
    expect(names('Audit')).toEqual(['a1'])
  })
})
