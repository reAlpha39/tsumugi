import { Fragment, type JSX } from 'react'
import { LineLink } from '../common/LineLink'
import { Pill } from '../common/Pill'
import { formatTime } from '../run/figures'
import { type FailureEntry, LINE_IDS_SHOWN, lineIdsText } from './failures'
import { FailureDiagnostics } from './FailureDiagnostics'

/** "Lines #1, #2 and 5 more", each listed id a link to its line when the slug is known. */
function LineIds({ ids, slug }: { ids: number[]; slug?: string }) {
  if (!slug) return <>{lineIdsText(ids)}</>
  const shown = ids.slice(0, LINE_IDS_SHOWN)
  return (
    <>
      {shown.map((id, i) => (
        <Fragment key={id}>
          {i > 0 && ', '}
          <LineLink slug={slug} id={id} />
        </Fragment>
      ))}
      {ids.length > shown.length && ` and ${ids.length - shown.length} more`}
    </>
  )
}

/** `batched`: a Reference, Audit terms or Name speakers run, whose failed batches carry no lines, so an entry
 * with no lines is a batch or the run, and the card cannot say which. */
export function FailureCard({ entry, slug, batched = false }: { entry: FailureEntry; slug?: string; batched?: boolean }): JSX.Element {
  const isRecovered = entry.kind === 'recovered'
  const isRun = entry.kind === 'run' && !batched

  const pillTone = isRecovered ? 'ochre' : 'crimson'
  const pillLabel = isRun ? 'Run failed' : isRecovered ? 'Recovered' : 'Failed'

  const parts: string[] = []
  if (entry.at !== null) {
    parts.push(formatTime(entry.at))
  }
  if (entry.file !== null) {
    parts.push(entry.file)
  }
  if (entry.chunk !== null) {
    parts.push(`Chunk ${entry.chunk}`)
  }
  if (isRun) {
    parts.push('Whole run')
  } else if (entry.lineIds.length > 0) {
    parts.push(`${entry.lineIds.length} ${entry.lineIds.length === 1 ? 'line' : 'lines'}`)
  }

  const wrapperClass = isRecovered
    ? 'rounded-window border border-need-line bg-need-bg px-3.5 py-2.5'
    : 'rounded-window border border-bad-line bg-bad-bg px-3.5 py-2.5'

  const stepClass = isRecovered
    ? 'rounded-r-control border-l-[3px] border-ochre bg-need-why px-2.5 py-1 text-meta text-muted'
    : 'rounded-r-control border-l-[3px] border-crimson bg-bad-why px-2.5 py-1 text-meta text-muted'

  return (
    <li className={wrapperClass}>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-meta text-muted">
        <Pill tone={pillTone}>{pillLabel}</Pill>
        {parts.length > 0 && <span>{parts.join(', ')}</span>}
      </div>

      {entry.lineIds.length > 0 && (
        <p className="mt-1 text-meta text-muted">Lines <LineIds ids={entry.lineIds} slug={slug} /></p>
      )}

      {entry.error && <p className="mt-1 text-ink">{entry.error}</p>}

      {entry.detail && (
        <p className="mt-1 whitespace-pre-wrap break-words text-meta text-muted">{entry.detail}</p>
      )}

      {entry.kind === 'failed' && <FailureDiagnostics data={entry.diagnostics} slug={slug} />}

      {entry.steps.length > 0 && (
        <ul className="mt-2 space-y-1">
          {entry.steps.map((step) => (
            <li key={step.id} className={stepClass}>
              <span className="mr-2">{formatTime(step.created_at)}</span>
              <span>{step.message}</span>
            </li>
          ))}
        </ul>
      )}
    </li>
  )
}
