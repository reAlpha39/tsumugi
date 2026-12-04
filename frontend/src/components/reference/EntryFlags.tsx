import type { JSX } from 'react'
import type { EntryFlag } from '../../types'
import { LineLink } from '../common/LineLink'
import { useFocusBox } from './useFocusBox'

interface Props {
  slug: string
  flag: EntryFlag
  focused: boolean
  busy: boolean
  onDismiss: (flag: EntryFlag) => void
}

function FlagBox({ slug, flag, focused, busy, onDismiss }: Props): JSX.Element {
  const ref = useFocusBox<HTMLDivElement>(focused)
  return (
    <div ref={ref} className={`rounded-control border border-bad-line bg-bad-bg p-3 ${focused ? 'ref-arrived' : ''}`}>
      <p className="text-body font-semibold text-crimson">Flagged by the judge</p>
      <div className="mt-1 flex items-start justify-between gap-3">
        <div className="min-w-0 text-body [overflow-wrap:anywhere]">
          <span className="font-semibold">{flag.text}</span>
          <p className="text-muted">{flag.reason}</p>
          {flag.line_id !== null && <span className="text-meta"><LineLink slug={slug} id={flag.line_id} /></span>}
        </div>
        <button
          type="button"
          disabled={busy}
          onClick={() => onDismiss(flag)}
          className="shrink-0 rounded-control border border-rule px-2.5 py-1 text-meta text-ink hover:bg-paper disabled:opacity-50"
        >
          Dismiss
        </button>
      </div>
    </div>
  )
}

export function EntryFlags({ flags, focusFlag, ...rest }: Omit<Props, 'flag' | 'focused'> & { flags: EntryFlag[]; focusFlag: number | undefined }): JSX.Element | null {
  if (flags.length === 0) return null
  return (
    <div className="mt-4 flex flex-col gap-2">
      {flags.map((flag) => <FlagBox key={flag.id} flag={flag} focused={flag.id === focusFlag} {...rest} />)}
    </div>
  )
}
