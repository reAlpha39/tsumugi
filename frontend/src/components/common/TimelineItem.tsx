import type { JSX, ReactNode } from 'react'
import { ChevronDown, ChevronRight } from 'lucide-react'
import { Pill } from './Pill'

export type TimelineTone = 'indigo' | 'moss' | 'crimson' | 'ochre' | 'muted'

const TONE: Record<TimelineTone, string> = {
  indigo: 'border-indigo-solid',
  moss: 'border-moss',
  crimson: 'border-crimson',
  ochre: 'border-ochre',
  muted: 'border-muted',
}

interface Props {
  tone: TimelineTone
  /** A filled dot and a Current pill. */
  current?: boolean
  title: ReactNode
  added?: number
  removed?: number
  /** Right of the title, before the chevron: a revision id. */
  tag?: ReactNode
  /** The second line: who and when, and any action. */
  meta: ReactNode
  /** With onToggle the title opens and closes the body; without it the body always shows. */
  open?: boolean
  onToggle?: () => void
  children?: ReactNode
}

/** One entry of a History timeline: a dot, a line down to the next entry, a title row and a meta line. Use inside an `<ol>` or `<ul>`. */
export function TimelineItem({ tone, current = false, title, added = 0, removed = 0, tag, meta, open = false, onToggle, children }: Props): JSX.Element {
  const Chevron = open ? ChevronDown : ChevronRight
  const head = (
    <>
      <span className="font-medium">{title}</span>
      {current && <Pill tone="indigo">Current</Pill>}
      {(added > 0 || removed > 0) && (
        <span className="inline-flex gap-1.5 text-meta font-medium">
          {added > 0 && <span className="text-moss">+{added}</span>}
          {removed > 0 && <span className="text-crimson">−{removed}</span>}
        </span>
      )}
      {tag !== undefined && <span className="ml-auto font-mono text-[11px] leading-none text-muted">{tag}</span>}
      {onToggle && <Chevron size={14} strokeWidth={1.75} className={`shrink-0 text-muted ${tag === undefined ? 'ml-auto' : ''}`} aria-hidden="true" />}
    </>
  )
  const headClass = 'flex min-h-[22px] w-full min-w-0 flex-wrap items-center gap-2 text-left text-body'
  return (
    <li className="relative pb-3.5 pl-[26px] last:pb-0 before:absolute before:left-[7px] before:top-4 before:-bottom-[3px] before:w-0.5 before:bg-rule last:before:hidden">
      <span
        data-testid="history-dot"
        aria-hidden="true"
        className={`absolute left-0.5 top-[5px] size-3 rounded-full border-2 ${TONE[tone]} ${current ? 'bg-indigo-solid outline-3 outline-indigo-tint' : 'bg-surface'}`}
      />
      {onToggle ? (
        <button
          type="button"
          aria-expanded={open}
          onClick={onToggle}
          className={`${headClass} rounded-control focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-solid`}
        >
          {head}
        </button>
      ) : (
        <div className={headClass}>{head}</div>
      )}
      <div className="flex flex-wrap items-center gap-x-2 text-meta text-muted">{meta}</div>
      {(open || !onToggle) && children && <div className="mt-1">{children}</div>}
    </li>
  )
}
