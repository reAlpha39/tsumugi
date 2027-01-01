import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, test, vi, type MockInstance } from 'vitest'
import * as api from '../../services/api'
import { auditProposal, prepareJob, proposal, proposalsOut, referenceHome, referenceState, styleGuideProposal } from '../../test/factories'
import { deferred } from '../../test/deferred'
import { serveWaiting } from '../../test/waiting'
import type { AuditJob, AuditOut, ProposalsOut, ReferenceCounts, ReferenceHomeData, ReferenceState } from '../../types'
import { speakerTag } from './characterFixtures'
import { ReferenceHome } from './ReferenceHome'

const none: ReferenceCounts = { glossary: 0, characters: 0, style_guide: 0, audit: 0 }
const terms = (...ids: number[]) => ids.map((id) => proposal(id, { key: `語${id}` }))
const audits = (...ids: number[]) => ids.map((id) => auditProposal(id, { key: `部室${id}` }))
const added = (japanese: string): ReferenceHomeData =>
  referenceHome({ added: [{ job_id: 3, kind: 'prepare', started_at: '2026-12-28T10:20:00Z', rows: [{ id: 1, page: 'glossary', item: 'e1', japanese, english: 'added', why: 'Why.' }] }] })

const ui = (state: ReferenceState | null, changeKey = 0) => (
  <MemoryRouter>
    <ReferenceHome slug="s" state={state} changeKey={changeKey} />
  </MemoryRouter>
)
const waits = (tabs: Partial<ReferenceCounts>, over: Partial<ReferenceState> = {}) => referenceState({ tabs: { ...none, ...tabs }, ...over })
/** Renders and lets the reads land. */
async function show(state: ReferenceState | null) {
  const view = render(ui(state))
  await act(async () => {})
  return { again: async (next: ReferenceState | null, changeKey = 0) => {
    view.rerender(ui(next, changeKey))
    await act(async () => {})
  } }
}

const list = () => screen.getByRole('region', { name: 'Decision list' })
const headings = () => within(list()).queryAllByRole('heading', { level: 3 }).map((h) => h.textContent)
const rows = () => within(list()).queryAllByRole('link')
/** The `item` of each row, in order. */
const items = () => rows().map((row) => new URL(row.getAttribute('href')!, 'http://x').searchParams.get('item'))
const card = (name: string) => screen.getByRole('heading', { level: 2, name }).closest('section')!
const bars = (within: Element) => within.querySelector('.shown-late')

let home: MockInstance<typeof api.getReferenceHome>
beforeEach(() => {
  vi.restoreAllMocks()
  home = vi.spyOn(api, 'getReferenceHome').mockResolvedValue(referenceHome())
})

test('Decisions comes first, then the cards of the right column', async () => {
  serveWaiting()
  await show(waits({}))
  expect(screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent))
    .toEqual(['Decisions', 'In use now', 'Last Reference run', 'Last term audit', 'Missing details'])
  expect(screen.getByRole('complementary', { name: 'Reference details' })).toContainElement(card('Missing details'))
})

describe('what waits', () => {
  test('every row of every page stands under one heading, in the order of the sidebar', async () => {
    serveWaiting({ proposals: terms(1, 2, 3, 4), speakers: [speakerTag('店主', 18), speakerTag('猫', 3)], audit: audits(1, 2, 3, 4, 5, 6, 7) })
    await show(waits({ glossary: 4, characters: 2, audit: 7 }))
    expect(headings()).toEqual(['Waiting for you 13'])
    expect(items()).toEqual(['p1', 'p2', 'p3', 'p4', 't店主', 't猫', 'a1', 'a2', 'a3', 'a4', 'a5', 'a6', 'a7'])
  })

  test('nothing waiting says so, without a request', async () => {
    const api = serveWaiting()
    await show(waits({}))
    expect(screen.getByText('No decisions yet.')).toBeInTheDocument()
    expect(headings()).toEqual([])
    for (const spy of Object.values(api)) expect(spy).not.toHaveBeenCalled()
  })

  test('a page with nothing waiting is not asked', async () => {
    const api = serveWaiting({ proposals: terms(1) })
    await show(waits({ glossary: 1 }))
    expect(api.getSpeakers).not.toHaveBeenCalled()
    expect(api.getAudit).not.toHaveBeenCalled()
  })

  test('before the state has loaded there are bars', async () => {
    serveWaiting()
    await show(null)
    expect(bars(list())).not.toBeNull()
    expect(bars(card('Missing details'))).not.toBeNull()
    expect(screen.queryByText('No decisions yet.')).toBeNull()
  })

  test('the number is the one of the server when the rows differ', async () => {
    serveWaiting({ proposals: terms(1, 2, 3, 4, 5), audit: audits(1) })
    await show(waits({ glossary: 2, audit: 6 }))
    expect(headings()).toEqual(['Waiting for you 8'])
  })

  test('a row is one link with a name that reads naturally', async () => {
    serveWaiting({ proposals: [proposal(1, { key: '灯守り', status: 'flagged' })] })
    await show(waits({ glossary: 1 }))
    const row = within(list()).getByRole('link', { name: '灯守り Hakarigoto Flagged' })
    expect(row).toHaveAttribute('href', '/p/s/reference?tab=glossary&item=p1')
    expect(within(row).getByText('灯守り')).toHaveAttribute('lang', 'ja')
    expect(within(row).getByText('Hakarigoto').closest('[lang]')).toBeNull()
  })

  test('a row carries a speaker tag whole in its address', async () => {
    serveWaiting({ speakers: [speakerTag('A&B #1', 18)] })
    await show(waits({ characters: 1 }))
    const url = new URL(within(list()).getByRole<HTMLAnchorElement>('link', { name: 'A&B #1 18 lines Unnamed' }).href)
    expect(url.pathname).toBe('/p/s/reference')
    expect(Object.fromEntries(new URLSearchParams(url.search))).toEqual({ tab: 'characters', item: 'tA&B #1' })
  })

  test('a row of the style guide opens its page, and its first text is not Japanese', async () => {
    serveWaiting({ proposals: [styleGuideProposal(1)] })
    await show(waits({ style_guide: 1 }))
    expect(within(list()).getByRole('link', { name: 'Style guide Guide B Proposed' })).toHaveAttribute('href', '/p/s/reference?tab=style-guide')
    expect(list().querySelector('[lang]')).toBeNull()
  })

  test('"Show all" stays open over a poll', async () => {
    serveWaiting({ proposals: terms(...Array.from({ length: 51 }, (_, i) => i + 1)) })
    const { again } = await show(waits({ glossary: 51 }))
    await userEvent.click(screen.getByRole('button', { name: 'Show all 51' }))
    await again(waits({ glossary: 51 }))
    expect(rows()).toHaveLength(51)
  })
})

describe('reading', () => {
  const step = (kind: 'batches' | 'judge_terms') => ({ summary: { step: { kind, runner: 'r', count: null } } })
  const running = (over: Parameters<typeof prepareJob>[0] = {}) =>
    prepareJob({ status: 'running', finished_at: null, chunks_done: 1, chunks_total: 5, ...step('batches'), ...over })
  const base = () => waits({ glossary: 1 }, { job: running(), audit_job: running({ id: 2 }) as AuditJob })

  // Whether what waits, and /reference/home, are read again.
  test.each<[string, (s: ReferenceState) => ReferenceState, boolean, boolean]>([
    ['a count', (s) => ({ ...s, tabs: { ...s.tabs, characters: 1 } }), true, true],
    ['the status of the run', (s) => ({ ...s, job: running({ status: 'paused' }) }), true, true],
    ['the status of the audit', (s) => ({ ...s, audit_job: running({ id: 2, status: 'done' }) as AuditJob }), true, true],
    ['the batch of the run', (s) => ({ ...s, job: running({ chunks_done: 2 }) }), true, false],
    ['the step of the run', (s) => ({ ...s, job: running(step('judge_terms')) }), true, false],
    ['the batch of the audit', (s) => ({ ...s, audit_job: running({ id: 2, chunks_done: 2 }) as AuditJob }), true, false],
    ['the step of the audit', (s) => ({ ...s, audit_job: running({ id: 2, ...step('judge_terms') }) as AuditJob }), true, false],
    // The step stays, so only the tally tells that the Judge flagged a row.
    ['the Judge\'s tally', (s) => ({ ...s, job: running({ summary: { ...step('batches').summary, judge: { asked: 5, flagged: 1 } } }) }), true, true],
    ['the style Judge\'s tally', (s) => ({ ...s, job: running({ summary: { ...step('batches').summary, style_judge: { asked: 5, flagged: 1 } } }) }), true, true],
    ['a figure of In use now', (s) => ({ ...s, in_use: { ...s.in_use, glossary: 1 } }), false, true],
    // What a poll may move without touching what is shown.
    ['nothing of it', (s) => ({ ...s, accept_all: 9, job: running({ summary: { ...step('batches').summary, proposed: 4 } }) }), false, false],
  ])('when %s changes', async (_name, change, isWaitingRead, isHomeRead) => {
    const api = serveWaiting({ proposals: terms(1) })
    const { again } = await show(base())
    await again(change(base()))
    expect(api.getPendingForms).toHaveBeenCalledTimes(isWaitingRead ? 2 : 1)
    expect(home).toHaveBeenCalledTimes(isHomeRead ? 2 : 1)
  })

  test('both happen again on a change key', async () => {
    const api = serveWaiting({ proposals: terms(1) })
    const { again } = await show(base())
    await again(base(), 1)
    expect(api.getPendingForms).toHaveBeenCalledTimes(2)
    expect(home).toHaveBeenCalledTimes(2)
  })

  test('/reference/home is read when the page opens, and not again when the state arrives', async () => {
    serveWaiting()
    const { again } = await show(null)
    expect(home).toHaveBeenCalledTimes(1)
    await again(waits({}))
    expect(home).toHaveBeenCalledTimes(1)
  })

  test('a change key before the state is there reads /reference/home again', async () => {
    serveWaiting()
    const { again } = await show(null)
    await again(null, 1)
    expect(home).toHaveBeenCalledTimes(2)
    await again(waits({}), 1)
    expect(home).toHaveBeenCalledTimes(2)
  })

  test('each page shows as soon as it answers, whatever the order, with bars while one is out', async () => {
    const api = serveWaiting()
    const glossary = deferred<ProposalsOut>()
    const audit = deferred<AuditOut>()
    api.getProposals.mockImplementation((_slug, kind) => (kind === 'glossary' ? glossary.promise : Promise.resolve(proposalsOut([styleGuideProposal(9)].filter((p) => p.kind === kind)))))
    api.getAudit.mockImplementation(async (_slug, status) =>
      status === 'pending' ? audit.promise : { job: null, counts: { waiting: 0, accepted: 0, declined: 0, rejected: 0 }, items: [] })
    await show(waits({ glossary: 1, style_guide: 1, audit: 1 }))
    expect(items()).toEqual([null])
    await act(async () => audit.resolve({ job: null, counts: { waiting: 0, accepted: 0, declined: 0, rejected: 0 }, items: audits(1) }))
    expect(items()).toEqual([null, 'a1'])
    expect(bars(list())).not.toBeNull()
    await act(async () => glossary.resolve(proposalsOut(terms(1))))
    expect(items()).toEqual(['p1', null, 'a1'])
    expect(bars(list())).toBeNull()
  })

  test('a slow page\'s answer of the round before still shows after a fast page answered the newer round', async () => {
    const api = serveWaiting({ audit: audits(1) })
    const older = deferred<ProposalsOut>()
    api.getProposals.mockReturnValueOnce(older.promise).mockReturnValue(new Promise(() => {}))
    const { again } = await show(waits({ glossary: 1, audit: 1 }))
    await again(waits({ glossary: 1, audit: 1 }), 1)
    expect(api.getAudit).toHaveBeenCalledTimes(4)
    await act(async () => older.resolve(proposalsOut(terms(1))))
    expect(items()).toContain('p1')
  })

  test('the old rows stay while they are read again, and an older answer that lands last changes nothing', async () => {
    const api = serveWaiting({ proposals: terms(1) })
    home.mockResolvedValueOnce(added('甲'))
    const { again } = await show(waits({ glossary: 1 }))
    const [older, newer] = [deferred<ProposalsOut>(), deferred<ProposalsOut>()]
    const [olderHome, newerHome] = [deferred<ReferenceHomeData>(), deferred<ReferenceHomeData>()]
    api.getProposals.mockReturnValueOnce(older.promise).mockReturnValueOnce(newer.promise)
    home.mockReturnValueOnce(olderHome.promise).mockReturnValueOnce(newerHome.promise)
    await again(waits({ glossary: 2 }))
    await again(waits({ glossary: 3 }))
    expect(items()).toEqual(['p1', 'e1'])
    await act(async () => {
      newer.resolve(proposalsOut(terms(1, 2, 3)))
      newerHome.resolve(added('丙'))
    })
    await act(async () => {
      older.resolve(proposalsOut(terms(1, 2)))
      olderHome.resolve(added('乙'))
    })
    expect(items()).toEqual(['p1', 'p2', 'p3', 'e1'])
    expect(within(list()).getByText('丙')).toBeInTheDocument()
    expect(within(list()).queryByText('乙')).toBeNull()
  })

  test('a page that was empty in between starts with bars, not with its old rows', async () => {
    const api = serveWaiting({ proposals: terms(1), audit: audits(1) })
    const { again } = await show(waits({ glossary: 1, audit: 1 }))
    await again(waits({ audit: 1 }))
    expect(items()).toEqual(['a1'])
    api.getProposals.mockReturnValue(new Promise(() => {}))
    await again(waits({ glossary: 1, audit: 1 }))
    expect(items()).toEqual(['a1'])
    expect(bars(list())).not.toBeNull()
  })

  test('an answer from before a page was empty is too old for it', async () => {
    const api = serveWaiting({ audit: audits(1) })
    const older = deferred<ProposalsOut>()
    api.getProposals.mockReturnValueOnce(older.promise).mockReturnValue(new Promise(() => {}))
    const { again } = await show(waits({ glossary: 1, audit: 1 }))
    await again(waits({ audit: 1 }))
    await again(waits({ glossary: 1, audit: 1 }))
    await act(async () => older.resolve(proposalsOut(terms(1))))
    expect(items()).toEqual(['a1'])
  })

  test('a page whose read fails says so and the others show their rows; the next read clears it', async () => {
    const api = serveWaiting({ proposals: terms(1), audit: audits(1) })
    api.getAudit.mockRejectedValueOnce(new Error('down'))
    const { again } = await show(waits({ glossary: 1, audit: 1 }))
    expect(within(list()).getByRole('alert')).toHaveTextContent('Could not load.')
    expect(bars(list())).toBeNull()
    expect(items()).toEqual(['p1'])
    await again(waits({ glossary: 1, audit: 1 }), 1)
    expect(screen.queryByText('Could not load.')).toBeNull()
    expect(items()).toEqual(['p1', 'a1'])
  })

  test('a failed /reference/home says so in both its places, leaves the rest, and the next read clears it', async () => {
    serveWaiting({ proposals: terms(1) })
    home.mockRejectedValueOnce(new Error('down'))
    const { again } = await show(waits({ glossary: 1 }))
    expect(within(list()).getByRole('alert')).toHaveTextContent('Could not load.')
    expect(within(card('Missing details')).getByRole('alert')).toHaveTextContent('Could not load.')
    expect(items()).toEqual(['p1'])
    expect(within(card('Last Reference run')).getByText('Not run yet')).toBeInTheDocument()
    await again(waits({ glossary: 1 }), 1)
    expect(screen.queryByText('Could not load.')).toBeNull()
  })

  test('a failed /reference/home says so in Missing details before the state is there', async () => {
    serveWaiting()
    home.mockRejectedValueOnce(new Error('down'))
    await show(null)
    expect(within(card('Missing details')).getByRole('alert')).toHaveTextContent('Could not load.')
    expect(bars(card('Missing details'))).toBeNull()
  })

  test('a missing row that is read shows before the state is there', async () => {
    serveWaiting()
    home.mockResolvedValue(referenceHome({ missing: [{ id: 4, name: '店主', lacks: ['gender'] }] }))
    await show(null)
    expect(within(card('Missing details')).getByRole('link', { name: '店主 Gender' })).toBeInTheDocument()
    expect(bars(card('Missing details'))).toBeNull()
  })

  test('a read that fails after a good one leaves the old rows beside "Could not load."', async () => {
    const api = serveWaiting({ proposals: terms(1) })
    const missing = [{ id: 4, name: '店主', lacks: ['gender' as const] }]
    home.mockResolvedValueOnce({ ...added('甲'), missing })
    const { again } = await show(waits({ glossary: 1 }))
    api.getProposals.mockRejectedValueOnce(new Error('down'))
    home.mockRejectedValueOnce(new Error('down'))
    await again(waits({ glossary: 1 }), 1)
    // One for the waiting group, one for what was added.
    expect(within(list()).getAllByRole('alert').map((a) => a.textContent)).toEqual(['Could not load.', 'Could not load.'])
    expect(items()).toEqual(['p1', 'e1'])
    expect(within(card('Missing details')).getByRole('alert')).toHaveTextContent('Could not load.')
    expect(within(card('Missing details')).getByRole('link', { name: '店主 Gender' })).toBeInTheDocument()
  })

  test.each([[0, 'No characters yet'], [2, 'Nothing is missing']])(
    'Missing details waits for the state, which alone knows of %i characters', async (characters, text) => {
      serveWaiting()
      const { again } = await show(null)
      expect(bars(card('Missing details'))).not.toBeNull()
      expect(screen.queryByText('Nothing is missing')).toBeNull()
      expect(screen.queryByText('No characters yet')).toBeNull()
      const state = waits({})
      await again({ ...state, in_use: { ...state.in_use, characters } })
      expect(within(card('Missing details')).getByText(text)).toBeInTheDocument()
    })
})
