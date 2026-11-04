import type { EventOut, FailureDiagnostics, JobLogEntry } from '../../types'

export type FailureKind = 'failed' | 'run' | 'recovered'

export interface FailureEntry {
  key: string
  kind: FailureKind
  chunk: number | null
  file: string | null
  lineIds: number[]
  error: string | null
  detail: string | null
  at: string | null
  steps: EventOut[]
  diagnostics?: FailureDiagnostics
}

function arraysEqual(a: number[], b: number[]): boolean {
  if (a.length !== b.length) return false
  for (let i = 0; i < a.length; i++) {
    if (a[i] !== b[i]) return false
  }
  return true
}

/** How many line ids a failure lists before saying "and N more". */
export const LINE_IDS_SHOWN = 8

export function lineIdsText(ids: number[], max = LINE_IDS_SHOWN): string {
  if (ids.length === 0) return ''
  if (ids.length <= max) {
    return ids.map(id => `#${id}`).join(', ')
  }
  const head = ids.slice(0, max).map(id => `#${id}`).join(', ')
  const rest = ids.length - max
  return `${head} and ${rest} more`
}

interface SortableEntry {
  entry: FailureEntry
  orderId: number | null
  originalLogIndex: number
}

interface RecoveredGroup {
  chunk: number | null
  events: EventOut[]
  lineIdSet: Set<number>
}

export function buildFailures(log: JobLogEntry[], events: EventOut[]): FailureEntry[] {
  const usedFailedEventIds = new Set<number>()
  const claimedRetryIds = new Set<number>()
  const items: SortableEntry[] = []

  // 1. & 2. One entry per log entry, in log order.
  for (let logIndex = 0; logIndex < log.length; logIndex++) {
    const logEntry = log[logIndex]
    const kind: FailureKind = logEntry.line_ids.length === 0 ? 'run' : 'failed'
    const key = `failed-${logIndex}`
    const error = logEntry.error
    const lineIds = logEntry.line_ids.slice()

    // Pairing with the first unused failed event matching line_ids and error.
    const pairedEvent = events.find(ev => {
      if (usedFailedEventIds.has(ev.id)) return false
      if (ev.kind !== 'failed') return false
      if (!arraysEqual(ev.line_ids, logEntry.line_ids)) return false
      const note = typeof ev.data?.note === 'string' ? ev.data.note : null
      return note === error || ev.message === error
    })

    if (pairedEvent) {
      usedFailedEventIds.add(pairedEvent.id)
      const at = pairedEvent.created_at
      const detail = typeof pairedEvent.data?.detail === 'string' ? pairedEvent.data.detail : null
      const chunk = typeof pairedEvent.data?.chunk_index === 'number' ? pairedEvent.data.chunk_index : null

      // Rule 3: file is data.file of chunk_sent with same chunk_index
      let file: string | null = null
      if (chunk !== null) {
        const sent = events.find(ev => ev.kind === 'chunk_sent' && ev.data?.chunk_index === chunk)
        if (typeof sent?.data?.file === 'string') {
          file = sent.data.file
        }
      }

      // Rule 4: steps of a failed or run entry
      let steps: EventOut[] = []
      if (chunk !== null) {
        steps = events.filter(ev => ev.kind === 'retry' && ev.data?.chunk_index === chunk)
      } else if (lineIds.length > 0) {
        const idSet = new Set(lineIds)
        steps = events.filter(ev => ev.kind === 'retry' && ev.line_ids.length > 0 && ev.line_ids.some(id => idSet.has(id)))
      }

      steps = steps.slice().sort((a, b) => a.id - b.id)
      for (const step of steps) {
        claimedRetryIds.add(step.id)
      }

      items.push({
        entry: {
          key,
          kind,
          chunk,
          file,
          lineIds,
          error,
          detail,
          diagnostics: pairedEvent.data?.diagnostics as FailureDiagnostics | undefined,
          at,
          steps,
        },
        orderId: pairedEvent.id,
        originalLogIndex: logIndex,
      })
    } else {
      // Entry with no pair has at, detail, chunk and file null and no steps.
      items.push({
        entry: {
          key,
          kind,
          chunk: null,
          file: null,
          lineIds,
          error,
          detail: null,
          at: null,
          steps: [],
        },
        orderId: null,
        originalLogIndex: logIndex,
      })
    }
  }

  // Rule 5: Recovered chunks
  const unclaimedRetries = events.filter(ev => ev.kind === 'retry' && !claimedRetryIds.has(ev.id))
  const unclaimedLadderRetries = unclaimedRetries.filter(ev => ev.line_ids.length > 0)

  const recoveredGroups: RecoveredGroup[] = []
  for (const ev of unclaimedLadderRetries) {
    const chunkIndex = typeof ev.data?.chunk_index === 'number' ? ev.data.chunk_index : null
    if (chunkIndex !== null) {
      const existing = recoveredGroups.find(g => g.chunk === chunkIndex)
      if (existing) {
        existing.events.push(ev)
        for (const id of ev.line_ids) existing.lineIdSet.add(id)
      } else {
        recoveredGroups.push({
          chunk: chunkIndex,
          events: [ev],
          lineIdSet: new Set(ev.line_ids),
        })
      }
    } else {
      const existing = recoveredGroups.find(g => ev.line_ids.some(id => g.lineIdSet.has(id)))
      if (existing) {
        existing.events.push(ev)
        for (const id of ev.line_ids) existing.lineIdSet.add(id)
      } else {
        recoveredGroups.push({
          chunk: null,
          events: [ev],
          lineIdSet: new Set(ev.line_ids),
        })
      }
    }
  }

  for (const group of recoveredGroups) {
    let groupSteps: EventOut[]
    if (group.chunk !== null) {
      const runnerRetries = unclaimedRetries.filter(
        ev => ev.line_ids.length === 0 && ev.data?.chunk_index === group.chunk,
      )
      groupSteps = [...group.events, ...runnerRetries]
    } else {
      groupSteps = [...group.events]
    }
    groupSteps.sort((a, b) => a.id - b.id)

    let file: string | null = null
    if (group.chunk !== null) {
      const sent = events.find(ev => ev.kind === 'chunk_sent' && ev.data?.chunk_index === group.chunk)
      if (typeof sent?.data?.file === 'string') {
        file = sent.data.file
      }
    }

    const sortedLineIds = Array.from(group.lineIdSet).sort((a, b) => a - b)
    const firstStep = groupSteps[0]

    items.push({
      entry: {
        key: `recovered-${firstStep.id}`,
        kind: 'recovered',
        chunk: group.chunk,
        file,
        lineIds: sortedLineIds,
        error: null,
        detail: null,
        at: firstStep.created_at,
        steps: groupSteps,
      },
      orderId: firstStep.id,
      originalLogIndex: -1,
    })
  }

  // Rule 6: Entries are ordered by the id of their failed event or first step; entries with no event keep log order and come last.
  items.sort((a, b) => {
    if (a.orderId !== null && b.orderId !== null) {
      return a.orderId - b.orderId
    }
    if (a.orderId !== null) return -1
    if (b.orderId !== null) return 1
    return a.originalLogIndex - b.originalLogIndex
  })

  return items.map(item => item.entry)
}
