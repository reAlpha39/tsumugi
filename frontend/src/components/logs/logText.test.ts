import { beforeEach, describe, expect, it } from 'vitest'
import { freezeNow, localIso } from '../../test/clock'
import { ev, job } from '../../test/factories'
import type { FailureEntry } from './failures'
import { logText } from './logText'

describe('logText', () => {
  beforeEach(() => {
    freezeNow()
  })

  const baseJob = job({
    id: 12,
    status: 'done_with_errors',
    started_at: localIso(9, 24, 12, 38),
    finished_at: localIso(9, 24, 14, 2),
    runner: { name: 'agy-gemini' },
    files: [{ path: 'a.ks', total: 3556, processed: 3556 }],
    log: [{ line_ids: [1, 2], error: 'Runner error: x' }],
    stats: {
      lines_processed: 3556,
      accepted: 3556,
      retries: 1,
      tokens_in: 1_200_000,
      tokens_out: 88_000,
      avg_latency_ms: 54000,
      cost: 2.05,
      batch_cost: 1.84,
    },
  })

  it('formats header: first two lines and empty third line, and handles null runner/figures with n/a three times', () => {
    const text = logText({
      job: baseJob,
      view: 'failures',
      events: [],
      failures: [],
    })
    const lines = text.split('\n')

    expect(lines[0]).toBe('Run #12, Draft, agy-gemini, started 24 Oct 12:38, 1 chunk failed')
    expect(lines[1]).toBe('Lines 3556, failed chunks 1, average reply 54 s, tokens 1.2M in, 88k out, cost $2.05 (batch $1.84)')
    expect(lines[2]).toBe('')

    const naJob = job({
      id: 13,
      stage: 'draft',
      status: 'running',
      created_at: localIso(9, 24, 12, 0),
      started_at: localIso(9, 24, 12, 0),
      runner: {},
      stats: {
        lines_processed: 0,
        accepted: 0,
        retries: 0,
        tokens_in: null,
        tokens_out: null,
        avg_latency_ms: null,
      },
      files: [],
      log: [],
    })

    const naText = logText({
      job: naJob,
      view: 'failures',
      events: [],
      failures: [],
    })
    const naLines = naText.split('\n')
    // Line 1 has runner "n/a", Line 2 has average reply "n/a" and tokens "n/a"
    expect(naLines[0]).toBe('Run #13, Draft, n/a, started 24 Oct 12:00, Running')
    expect(naLines[1]).toBe('Lines 0, failed chunks 0, average reply n/a, tokens n/a, cost –')
    const naCount = (naLines.slice(0, 2).join(' ').match(/\bn\/a\b/g) ?? []).length
    expect(naCount).toBe(3)
  })

  it('failures: formats failed, recovered, run entries, and handles empty failures', () => {
    const failedEntry: FailureEntry = {
      key: 'failed-0',
      kind: 'failed',
      chunk: 3,
      file: 'a.ks',
      lineIds: [1, 2],
      error: 'Runner error: x',
      detail: 'agy said\nno',
      at: localIso(9, 24, 12, 51, 3),
      steps: [
        ev({
          id: 1,
          created_at: localIso(9, 24, 12, 49, 0),
          message: 'Retrying 2 lines alone',
        }),
      ],
    }

    const text = logText({
      job: baseJob,
      view: 'failures',
      events: [],
      failures: [failedEntry],
    })

    const bodyLines = text.split('\n').slice(3)
    expect(bodyLines).toEqual([
      'Failed, chunk 3, a.ks, lines #1, #2 at 12:51:03',
      '  Runner error: x',
      '  agy said',
      '  no',
      '  12:49:00 Retrying 2 lines alone',
    ])

    const recoveredEntry: FailureEntry = {
      key: 'rec-0',
      kind: 'recovered',
      chunk: 4,
      file: 'b.ks',
      lineIds: [3],
      error: null,
      detail: null,
      at: localIso(9, 24, 12, 52, 0),
      steps: [
        ev({
          id: 2,
          created_at: localIso(9, 24, 12, 51, 30),
          message: 'Recovered chunk',
        }),
      ],
    }

    const runEntry: FailureEntry = {
      key: 'run-0',
      kind: 'run',
      chunk: null,
      file: null,
      lineIds: [],
      error: 'Process crashed',
      detail: null,
      at: null,
      steps: [],
    }

    const multiText = logText({
      job: baseJob,
      view: 'failures',
      events: [],
      failures: [failedEntry, recoveredEntry, runEntry],
    })

    const multiBody = multiText.split('\n').slice(3)
    // Entries separated by an empty line
    expect(multiBody).toEqual([
      'Failed, chunk 3, a.ks, lines #1, #2 at 12:51:03',
      '  Runner error: x',
      '  agy said',
      '  no',
      '  12:49:00 Retrying 2 lines alone',
      '',
      'Recovered, chunk 4, b.ks, lines #3 at 12:52:00',
      '  12:51:30 Recovered chunk',
      '',
      'Run failed',
      '  Process crashed',
    ])

    const emptyText = logText({
      job: baseJob,
      view: 'failures',
      events: [],
      failures: [],
    })
    expect(emptyText.split('\n').slice(3)).toEqual(['No failures in this run.'])
  })

  it('decisions and verbose: filtering, note lines, failed detail lines, and line shape', () => {
    const events = [
      ev({
        id: 1,
        created_at: localIso(9, 24, 12, 0, 0),
        stage: 'draft',
        kind: 'chunk_sent',
        decision: true,
        message: 'Drafted 16 lines',
        data: { note: 'Agy drafted 16 lines' },
      }),
      ev({
        id: 2,
        created_at: localIso(9, 24, 12, 1, 0),
        stage: 'draft',
        kind: 'retry',
        decision: false,
        message: 'Retrying chunk 2',
        data: { detail: 'retry details to ignore' },
      }),
      ev({
        id: 3,
        created_at: localIso(9, 24, 12, 2, 0),
        stage: 'draft',
        kind: 'failed',
        decision: false,
        message: 'Failed chunk 3',
        data: { detail: 'error line 1\nerror line 2' },
      }),
    ]

    // Decisions view: keeps only decision events and adds note line
    const decisionsText = logText({
      job: baseJob,
      view: 'decisions',
      events,
      failures: [],
    })
    expect(decisionsText.split('\n').slice(3)).toEqual([
      '12:00:00 Draft Drafted 16 lines',
      '  Agy drafted 16 lines',
    ])

    // Verbose view: lists every event, adds failed event detail lines but not retry event's
    const verboseText = logText({
      job: baseJob,
      view: 'verbose',
      events,
      failures: [],
    })
    expect(verboseText.split('\n').slice(3)).toEqual([
      '12:00:00 Draft Drafted 16 lines',
      '  Agy drafted 16 lines',
      '12:01:00 Draft Retrying chunk 2',
      '12:02:00 Draft Failed chunk 3',
      '  error line 1',
      '  error line 2',
    ])
  })

  it('no events: finished job gives details no longer kept, unfinished gives no events yet', () => {
    const finishedJob = job({
      id: 14,
      finished_at: localIso(9, 24, 14, 0),
    })
    const finishedText = logText({
      job: finishedJob,
      view: 'decisions',
      events: [],
      failures: [],
    })
    expect(finishedText.split('\n').slice(3)).toEqual([
      'Details of this run are no longer kept.',
    ])

    const runningJob = job({
      id: 15,
      finished_at: null,
    })
    const runningText = logText({
      job: runningJob,
      view: 'decisions',
      events: [],
      failures: [],
    })
    expect(runningText.split('\n').slice(3)).toEqual([
      'No events yet.',
    ])
  })

  it("shows a rewrite's note once in the copied text", () => {
    const rewriteEvent = ev({
      id: 10,
      created_at: localIso(9, 24, 12, 10, 0),
      stage: 'review',
      kind: 'rewrote',
      decision: true,
      message: 'Rewrote #42',
      data: {
        note: 'fixed grammar and flow',
        diff: { before: 'Old text', after: 'New text' },
      },
    })

    const text = logText({
      job: baseJob,
      view: 'decisions',
      events: [rewriteEvent],
      failures: [],
    })

    const bodyLines = text.split('\n').slice(3)
    expect(bodyLines).toEqual([
      '12:10:00 Review Rewrote #42',
      '  fixed grammar and flow',
    ])
    const noteMatches = text.match(/fixed grammar and flow/g) ?? []
    expect(noteMatches).toHaveLength(1)
  })
})

describe('logText for a Reference run', () => {
  beforeEach(() => {
    freezeNow()
  })

  it('heads with its kind and result, and calls a lineless failure Failed', () => {
    const text = logText({
      job: job({ id: 55, kind: 'prepare', stage: 'prepare', status: 'failed', runner: { name: 'zz-broken' },
        summary: { asked: 200, proposed: 0, declined: 0 }, log: [{ line_ids: [], error: 'HTTP 403' }] }),
      view: 'failures',
      events: [],
      failures: [{ key: 'f', kind: 'run', at: null, file: null, chunk: null, lineIds: [], error: 'HTTP 403', detail: null, steps: [] }],
    })
    const [line1, line2] = text.split('\n')
    expect(line1).toMatch(/^Run #55, Reference, zz-broken, /)
    expect(line2).toMatch(/^Asked 200, proposed 0, declined 0, average reply /)
    expect(text).toContain('\nFailed\n  HTTP 403')
    expect(text).not.toContain('Run failed')
  })
})
