import { Link } from 'react-router'
import type { GlossaryForm } from '../../types'
import { BusyButton } from './BusyButton'
import { secondaryButton } from './buttons'

/** A listed form the judge added: who added it, why, and the line it read. */
export function JudgeAddedNote({ slug, form }: { slug: string; form: GlossaryForm }) {
  return (
    <div className="flex min-w-0 basis-full flex-wrap items-baseline gap-2 text-meta text-muted">
      <span className="rounded-full border border-rule px-2 py-0.5">Added by the judge</span>
      {form.reason && <span className="min-w-0 break-words [overflow-wrap:anywhere]">{form.reason}</span>}
      {form.line_id !== null && <Link className="text-indigo underline" to={`/p/${slug}/lines?line=${form.line_id}`}>#{form.line_id}</Link>}
    </div>
  )
}

/** A hint the judge suggested: not one of the entry's forms, so it has Remove and nothing else. */
export function HintRow({ form, busy, onRemove }: { form: GlossaryForm; busy: boolean; onRemove: () => unknown }) {
  return (
    <li className="flex min-w-0 flex-wrap items-center gap-2">
      <span className="min-w-0 flex-1 break-words text-body [overflow-wrap:anywhere]">Hint: {form.text}</span>
      <BusyButton className={secondaryButton} aria-label={`Remove hint ${form.text}`} disabled={busy} onClick={onRemove}>Remove</BusyButton>
    </li>
  )
}
