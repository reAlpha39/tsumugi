import type { EventOut, JobOut } from '../../types'
import { formatTime } from '../run/figures'
import { stageOf } from '../run/stages'
import { type FailureEntry, lineIdsText } from './failures'
import { KIND_LABELS } from './filters'
import { resultCells } from './resultCells'
import {
  type LogsView,
  formatStarted,
  linesOf,
  replyText,
  runPill,
  startedOf,
  costText,
  tokensText,
} from './format'

export function logText(input: {
  job: JobOut
  view: LogsView
  events: EventOut[]
  failures: FailureEntry[]
}): string {
  const { job, view, events, failures } = input

  const pill = runPill({
    status: job.status,
    pausing: job.pausing,
    finished_at: job.finished_at,
    failed_chunks: job.log.length,
  })

  const pipeline = job.kind === null || job.kind === 'pipeline'
  const title = pipeline || job.kind === null ? stageOf(job.stage).label : KIND_LABELS[job.kind]
  const line1 = `Run #${job.id}, ${title}, ${job.runner.name ?? 'n/a'}, started ${formatStarted(startedOf(job))}, ${pill.label}`
  const figures = `average reply ${replyText(job.stats.avg_latency_ms)}, tokens ${tokensText(job.stats)}, cost ${costText(job.stats)}`
  const result = pipeline || job.kind === null ? [] : resultCells(job.kind, job.summary)
  const counts = pipeline
    ? `Lines ${linesOf(job)}, failed chunks ${job.log.length}`
    : result.map((c, i) => `${i === 0 ? c.label : c.label.toLowerCase()} ${c.value}`).join(', ')
  const line2 = counts ? `${counts}, ${figures}` : figures.charAt(0).toUpperCase() + figures.slice(1)
  const batched = job.kind === 'prepare' || job.kind === 'audit' || job.kind === 'names'

  const bodyLines: string[] = []

  if (view === 'failures') {
    if (failures.length === 0) {
      bodyLines.push('No failures in this run.')
    } else {
      const entryBlocks: string[] = []
      for (const entry of failures) {
        const lines: string[] = []

        let label = 'Failed'
        if (entry.kind === 'run' && !batched) {
          label = 'Run failed'
        } else if (entry.kind === 'recovered') {
          label = 'Recovered'
        }

        const chunk = entry.chunk !== null ? `, chunk ${entry.chunk}` : ''
        const file = entry.file !== null ? `, ${entry.file}` : ''
        const linesPart = entry.lineIds.length > 0 ? `, lines ${lineIdsText(entry.lineIds)}` : ''
        const time = entry.at !== null ? ` at ${formatTime(entry.at)}` : ''

        lines.push(`${label}${chunk}${file}${linesPart}${time}`)

        if (entry.error) {
          lines.push(`  ${entry.error}`)
        }
        if (typeof entry.detail === 'string' && entry.detail.length > 0) {
          for (const dLine of entry.detail.split(/\r?\n/)) {
            lines.push(`  ${dLine}`)
          }
        }
        for (const step of entry.steps) {
          lines.push(`  ${formatTime(step.created_at)} ${step.message}`)
        }

        entryBlocks.push(lines.join('\n'))
      }
      bodyLines.push(entryBlocks.join('\n\n'))
    }
  } else {
    const filteredEvents = view === 'decisions' ? events.filter(e => e.decision) : events
    if (filteredEvents.length === 0) {
      bodyLines.push(
        job.finished_at !== null ? 'Details of this run are no longer kept.' : 'No events yet.'
      )
    } else {
      for (const ev of filteredEvents) {
        bodyLines.push(`${formatTime(ev.created_at)} ${stageOf(ev.stage).label} ${ev.message}`)
        if (ev.decision && typeof ev.data?.note === 'string' && ev.data.note.length > 0) {
          bodyLines.push(`  ${ev.data.note}`)
        }
        if (
          view === 'verbose' &&
          ev.kind === 'failed' &&
          typeof ev.data?.detail === 'string' &&
          ev.data.detail.length > 0
        ) {
          for (const dLine of ev.data.detail.split(/\r?\n/)) {
            bodyLines.push(`  ${dLine}`)
          }
        }
      }
    }
  }

  return [line1, line2, '', ...bodyLines].join('\n')
}
