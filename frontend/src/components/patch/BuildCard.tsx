import { Link } from 'react-router'
import type { Readiness } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { Card } from '../common/Card'
import { Pill, type PillTone } from '../common/Pill'
import { SegmentBar, type Segment } from '../common/SegmentBar'
import { primaryButton, secondaryButton } from '../common/buttons'
import { formatStarted } from '../logs/format'
import { FailureBox } from './FailureBox'
import type { PatchFailure } from './failures'

const STATE_PILLS: Record<Readiness['build']['state'], [PillTone, string]> = {
  not_built: ['neutral', 'Not built'],
  stale: ['ochre', 'Out of date'],
  current: ['moss', 'Up to date'],
}

function segments({ ships }: Readiness, slug: string): Segment[] {
  const all: Segment[] = [
    { key: 'accepted', label: 'Accepted', color: 'bg-moss', count: ships.accepted },
    { key: 'approved', label: 'Approved', color: 'bg-indigo-solid', count: ships.approved },
    { key: 'edited', label: 'Edited', color: 'bg-indigo-line', count: ships.edited },
    { key: 'triage', label: 'In Triage', color: 'bg-ochre', count: ships.triage, to: `/p/${slug}/triage` },
    { key: 'drafted', label: 'Drafted', color: 'bg-step', count: ships.drafted },
    { key: 'errors', label: 'QC errors', color: 'bg-crimson', count: ships.errors },
    { key: 'untranslated', label: 'Untranslated', color: 'bg-rule', count: ships.untranslated },
  ]
  return all.filter((segment) => segment.count > 0)
}

function builtText({ state, built_at, changed_lines }: Readiness['build']): string {
  if (state === 'not_built' || !built_at) return '–'
  if (state !== 'stale' || changed_lines === 0) return formatStarted(built_at)
  const lines = changed_lines === 1 ? '1 line' : `${changed_lines.toLocaleString('en-US')} lines`
  return `${formatStarted(built_at)}, ${lines} changed since`
}

/** The last build's notes; a record with no patch behind it says nothing. */
function buildNotes({ state, errors_left_out: left, font_lowered: lowered }: Readiness['build']): string[] {
  if (state === 'not_built') return []
  const notes: string[] = []
  if (left) {
    const subject = left === 1 ? '1 line has' : `${left.toLocaleString('en-US')} lines have`
    notes.push(`${subject} QC errors and ship${left === 1 ? 's' : ''} as the original Japanese.`)
  }
  if (lowered) {
    const subject = lowered === 1 ? '1 message is' : `${lowered.toLocaleString('en-US')} messages are`
    notes.push(`${subject} drawn at a smaller font so the text fits the box.`)
  }
  return notes
}

interface Props {
  slug: string
  readiness: Readiness
  /** The failure of the last Build, if it failed. */
  failure: PatchFailure | null
  busy: boolean
  filled: boolean
  onBuild: () => unknown
}

export function BuildCard({ slug, readiness, failure, busy, filled, onBuild }: Props) {
  const { build, ships, total } = readiness
  const [tone, state] = failure ? (['crimson', 'Build failed'] as const) : STATE_PILLS[build.state]
  const fix = failure?.fix
  return (
    <Card as="section" aria-labelledby="patch-build" className="flex min-w-0 flex-col gap-4 px-5 py-[18px]">
      <div>
        <div className="flex flex-wrap items-center gap-2.5">
          <h3 id="patch-build" className="text-[18px] font-semibold leading-[26px]">
            {`${ships.english.toLocaleString('en-US')} ${ships.english === 1 ? 'line' : 'lines'} in English`}
          </h3>
          <span role="status" className="ml-auto">
            <Pill tone={tone}>{state}</Pill>
          </span>
        </div>
        <SegmentBar segments={segments(readiness, slug)} total={total} />
      </div>
      {!(failure && build.state === 'not_built') && (
        <dl className="grid grid-cols-[110px_minmax(0,1fr)] gap-x-3 gap-y-1.5">
          <dt className="text-muted">Built</dt>
          <dd>{builtText(build)}</dd>
          <dt className="text-muted">File</dt>
          <dd className="[overflow-wrap:anywhere]">{(build.state !== 'not_built' && build.file) || '–'}</dd>
        </dl>
      )}
      {buildNotes(build).map((note) => (
        <p key={note} className="text-muted">
          {note}
        </p>
      ))}
      <div className="mt-auto flex flex-col gap-4">
        {failure && <FailureBox failure={failure} />}
        <div className="flex flex-wrap gap-2">
          {fix && (
            <Link to={fix.to} className={primaryButton}>
              {fix.label}
            </Link>
          )}
          <BusyButton className={filled ? primaryButton : secondaryButton} disabled={busy} onClick={onBuild}>
            {failure && !fix ? 'Build again' : 'Build'}
          </BusyButton>
        </div>
      </div>
    </Card>
  )
}
