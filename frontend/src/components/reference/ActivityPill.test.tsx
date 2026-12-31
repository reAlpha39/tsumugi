import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { freezeNow, localIso } from '../../test/clock'
import { prepareJob, referenceState } from '../../test/factories'
import type { PrepareJob, ReferenceState } from '../../types'
import type { activityOf } from './activity'
import { ActivityPill } from './ActivityPill'

type View = Parameters<typeof activityOf>[0]

const live = (over: Partial<PrepareJob> = {}) =>
  prepareJob({ status: 'running', started_at: localIso(9, 26, 14, 5), finished_at: null, ...over })
const ended = (over: Partial<PrepareJob> = {}) =>
  prepareJob({ started_at: localIso(9, 26, 10, 0), finished_at: localIso(9, 26, 10, 6, 12), ...over })

const show = (view: View, state: ReferenceState | null) =>
  render(<MemoryRouter><ActivityPill slug="s" view={view} state={state} /></MemoryRouter>)

beforeEach(() => freezeNow(new Date(2026, 9, 26, 14, 6, 32)))
afterEach(() => {
  vi.useRealTimers()
})

const RUN = { job: live() }
const AUDIT = { job: ended(), audit_job: live() }
const NEITHER = { job: ended(), audit_job: ended() }

test.each<[View, string, Partial<ReferenceState>, string]>([
  ['home', 'a run', RUN, 'Running1 min 32 s, started 14:05'],
  ['home', 'an audit', AUDIT, 'Auditing1 min 32 s, started 14:05'],
  ['home', 'neither', NEITHER, 'FinishedToday 10:00, 6 min 12 s'],
  ['glossary', 'a run', RUN, 'Running1 min 32 s, started 14:05'],
  ['glossary', 'an audit', AUDIT, 'Auditing1 min 32 s, started 14:05'],
  ['glossary', 'neither', NEITHER, ''],
  ['characters', 'a run', RUN, 'Running1 min 32 s, started 14:05'],
  ['characters', 'an audit', AUDIT, ''],
  ['characters', 'neither', NEITHER, ''],
  ['style-guide', 'a run', RUN, 'Running1 min 32 s, started 14:05'],
  ['style-guide', 'an audit', AUDIT, ''],
  ['style-guide', 'neither', NEITHER, ''],
  ['audit', 'a run', RUN, ''],
  ['audit', 'an audit', AUDIT, 'Auditing1 min 32 s, started 14:05'],
  ['audit', 'neither', NEITHER, ''],
])('%s during %s', (view, _during, over, text) => {
  expect(show(view, referenceState(over)).container).toHaveTextContent(new RegExp(`^${text}$`))
})

test.each<[string, PrepareJob | null]>([
  ['Not run yet', null],
  ['Stopped', ended({ status: 'cancelled' })],
  ['Failed', ended({ status: 'failed' })],
  ['Finished with errors', ended({ status: 'done_with_errors' })],
])('Reference shows a last run that is %s', (word, job) => {
  show('home', referenceState({ job }))
  expect(screen.getByText(word)).toBeInTheDocument()
  expect(screen.queryByText('Today 10:00, 6 min 12 s') !== null).toBe(job !== null)
})

test.each<[string, PrepareJob]>([
  ['Paused', live({ status: 'paused' })],
  ['Stopping', live({ status: 'cancelled' })],
])('%s keeps its word in a run and in an audit, and its time goes on', (word, job) => {
  for (const state of [referenceState({ job }), referenceState({ audit_job: job })]) {
    const { unmount } = show('glossary', state)
    expect(screen.getByRole('link', { name: word })).toBeInTheDocument()
    expect(screen.getByText('1 min 32 s, started 14:05')).toBeInTheDocument()
    unmount()
  }
})

test('a job that waits to start reads Running, without a time', () => {
  expect(show('home', referenceState({ job: live({ status: 'queued', started_at: null }) })).container).toHaveTextContent(/^Running$/)
})

test.each<[View, string]>([
  ['glossary', 'Running'],
  ['characters', 'Running'],
  ['style-guide', 'Running'],
  ['audit', 'Auditing'],
])('on %s the word %s opens Reference', (view, word) => {
  show(view, referenceState(view === 'audit' ? AUDIT : RUN))
  const link = screen.getByRole('link', { name: word })
  expect(link).toHaveAttribute('href', '/p/s/reference')
  expect(link).toHaveAttribute('title', 'Open Reference')
})

test('on Reference itself the pill is no link', () => {
  show('home', referenceState(RUN))
  expect(screen.getByText('Running')).toBeInTheDocument()
  expect(screen.queryByRole('link')).toBeNull()
})

test('without a state there is no pill', () => {
  expect(show('home', null).container).toBeEmptyDOMElement()
})
