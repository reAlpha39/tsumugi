import { useState, type JSX } from 'react'
import { Link } from 'react-router'
import type { AuditDecision, AuditProposal, ProposalEdit } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { primaryButton, secondaryButton } from '../common/buttons'
import { Card } from '../common/Card'
import { Pill } from '../common/Pill'

/** Most renderings a flexible entry holds: its main form and three more. */
export const FORM_CAP = 4
const LINK_CAP = 12
const WRAP = 'break-words [overflow-wrap:anywhere]'

const WHY_WAITING: Record<AuditDecision, string> = {
  no_majority: 'No rendering has a clear majority.',
  not_found: 'Too many lines leave it out or render it another way.',
  majority: 'Most lines agree, but the run did not settle it.',
  consistent: 'Every line agrees, but the run stopped before accepting it.',
  not_term: '',
}

const ROLLED_BACK = 'Rolled back: the audit will not ask about this term again; decide it here.'
const LEFT_OUT =
  'Some lines leave the term out (often a name said as he, she or you). Pick a rendering if those lines should use it, or reject the term.'
const SHORT_FORMS =
  'The other renderings are shorter forms of the main one. Use the main one, or keep them as flexible if the short forms read right.'

const plural = (n: number) => `${n} line${n === 1 ? '' : 's'}`

function LineLinks({ slug, ids }: { slug: string; ids: number[] }): JSX.Element {
  return (
    <span className="flex min-w-0 flex-wrap gap-x-2">
      {ids.slice(0, LINK_CAP).map((id) => (
        <Link key={id} className="text-meta text-indigo underline" to={`/p/${slug}/lines?line=${id}`}>#{id}</Link>
      ))}
      {ids.length > LINK_CAP && <span className="text-meta text-muted">and {ids.length - LINK_CAP} more</span>}
    </span>
  )
}

function StatusPills({ item }: { item: AuditProposal }): JSX.Element {
  const { status, payload } = item
  if (status === 'accepted') {
    const who = payload.accepted_by === 'audit' ? 'Accepted automatically' : payload.accepted_by === 'judge' ? 'Accepted by the judge' : 'Accepted by you'
    return (
      <>
        <Pill tone="moss">{who}</Pill>
        <Pill tone="neutral">{payload.kind === 'flexible' ? 'Flexible' : 'Fixed'}</Pill>
      </>
    )
  }
  if (status === 'declined') return <Pill tone="neutral">Declined</Pill>
  if (status === 'rejected') return <Pill tone="neutral">Rejected</Pill>
  return <Pill tone="ochre">Waiting</Pill>
}

function WhyWaiting({ item }: { item: AuditProposal }): JSX.Element | null {
  const { decision, judged } = item.payload
  if (item.status === 'flagged' && judged) {
    return (
      <div className={`mt-2 text-body ${WRAP}`}>
        {judged.gate && <p>Why it was flagged: {judged.gate}</p>}
        <p>Flagged by the judge: {judged.reason}</p>
      </div>
    )
  }
  // A consistent or majority term waits because a line leaves it out (owner ruling 2026-11-14), or, for a
  // majority, because its other renderings only clip the main one (audit_job._settle_audit).
  const leftOut = item.payload.not_found.length > 0 && (decision === 'consistent' || decision === 'majority')
  const clipped = (item.payload.short_forms?.length ?? 0) > 0 && decision === 'majority'
  const text = item.payload.rolled_back ? ROLLED_BACK : leftOut ? LEFT_OUT : clipped ? SHORT_FORMS : WHY_WAITING[decision]
  return text ? <p className="mt-2 text-body">{text}</p> : null
}

interface AuditCardProps {
  slug: string
  item: AuditProposal
  busy: boolean
  onAccept: (id: number, edit: ProposalEdit) => void | Promise<void>
  onReject: (id: number) => void | Promise<void>
  onRestore: (id: number) => void | Promise<void>
  onRollback: (id: number) => void | Promise<void>
}

export function AuditCard({ slug, item, busy, onAccept, onReject, onRestore, onRollback }: AuditCardProps): JSX.Element {
  const { payload, status } = item
  const [selected, setSelected] = useState<string[]>([])
  const waiting = status === 'pending' || status === 'flagged'
  const toggle = (spelling: string) =>
    setSelected((prev) => (prev.includes(spelling) ? prev.filter((s) => s !== spelling) : [...prev, spelling]))
  // The group's spelling is its head (the entry form); keep the owner's picks in the order the groups show.
  const chosen = payload.groups.map((g) => g.spelling).filter((s) => selected.includes(s))
  const overCap = chosen.length > FORM_CAP
  const canKeep = chosen.length >= 2 && !overCap
  const isEdited = payload.live?.state === 'edited'

  return (
    <Card as="section" role="article" aria-label={`${item.key} audit proposal`} className="min-w-0 p-4">
      <div className="flex min-w-0 flex-wrap items-start justify-between gap-2">
        <h2 lang="ja" className={`min-w-0 text-pane font-semibold ${WRAP}`}>{item.key}</h2>
        <div className="flex flex-wrap gap-1.5"><StatusPills item={item} /></div>
      </div>

      {waiting && <WhyWaiting item={item} />}
      {status === 'accepted' && (
        <p className={`mt-2 text-body ${WRAP}`}>
          {[payload.english, ...(payload.forms ?? [])].join(', ')}
        </p>
      )}

      <ul className="mt-3 flex min-w-0 flex-col gap-2">
        {payload.groups.map((g) => (
          <li key={g.spelling} className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
            {waiting && (
              <input
                type="checkbox"
                aria-label={g.spelling}
                disabled={busy}
                checked={selected.includes(g.spelling)}
                onChange={() => toggle(g.spelling)}
              />
            )}
            <span className={`min-w-0 text-body font-medium ${WRAP}`}>&quot;{g.spelling}&quot;</span>
            <span className="text-meta text-muted">{plural(g.count)}</span>
            <LineLinks slug={slug} ids={g.line_ids} />
            {waiting && (
              <BusyButton
                className={secondaryButton}
                disabled={busy}
                aria-label={`Use ${g.spelling}`}
                onClick={() => onAccept(item.id, { english: g.spelling, kind: 'fixed' })}
              >
                Use this
              </BusyButton>
            )}
          </li>
        ))}
        {payload.not_found.length > 0 && (
          <li className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
            <span className="text-body">Not found in {plural(payload.not_found.length)}</span>
            <LineLinks slug={slug} ids={payload.not_found} />
          </li>
        )}
      </ul>

      {item.note && (
        <dl className="mt-3 text-body">
          <dt className="text-meta text-muted">Note</dt>
          <dd className={WRAP}>{item.note}</dd>
        </dl>
      )}

      {waiting && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {payload.groups.length > 0 && (
            <>
              <BusyButton
                className={primaryButton}
                disabled={busy || !canKeep}
                onClick={() => onAccept(item.id, { english: chosen[0], kind: 'flexible', forms: chosen.slice(1) })}
              >
                Keep selected as flexible
              </BusyButton>
              {overCap && <span className="text-meta text-muted">At most {FORM_CAP} renderings.</span>}
            </>
          )}
          <BusyButton className={secondaryButton} disabled={busy} onClick={() => onReject(item.id)}>Not a term</BusyButton>
        </div>
      )}

      {status === 'accepted' && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <BusyButton
            className={secondaryButton}
            disabled={busy || isEdited}
            aria-describedby={isEdited ? `audit-rollback-${item.id}` : undefined}
            onClick={() => onRollback(item.id)}
          >
            Roll back
          </BusyButton>
          {isEdited && (
            <span id={`audit-rollback-${item.id}`} className="text-meta text-muted">
              {payload.kind === 'flexible'
                ? "A flexible entry can't be rolled back; change it in Settings > Glossary."
                : 'Edited in Glossary since it was accepted. Change it there.'}
            </span>
          )}
        </div>
      )}

      {status === 'rejected' && (
        <div className="mt-3">
          <BusyButton className={secondaryButton} disabled={busy} onClick={() => onRestore(item.id)}>Restore</BusyButton>
        </div>
      )}
    </Card>
  )
}
