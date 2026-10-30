import type { JSX } from 'react'
import type { LineContext, LineOut } from '../../types'
import { MaskedText } from '../common/MaskedText'

interface ContextGridProps {
  before: LineContext[]
  line: LineOut
  after: LineContext[]
}

export function ContextGrid({ before, line, after }: ContextGridProps): JSX.Element {
  const rows = [
    ...before.map((item) => ({ ...item, isCurrent: false })),
    { ...line, isCurrent: true },
    ...after.map((item) => ({ ...item, isCurrent: false })),
  ]

  return (
    <div role="group" aria-label="Context" className="flex flex-col gap-1">
      {rows.map((row) => (
        <div
          key={row.id}
          aria-current={row.isCurrent ? 'true' : undefined}
          className={`grid grid-cols-[64px_1fr_1fr] @max-[520px]:grid-cols-1 gap-3 rounded-r-control border-l-[3px] px-2.5 py-1.5 ${
            row.isCurrent ? 'border-l-indigo-solid bg-indigo-tint' : 'border-l-transparent'
          }`}
        >
          <div className="wrap-anywhere text-meta text-muted">{row.speaker_raw ?? ''}</div>
          <div lang="ja" className="text-jp">
            <MaskedText text={row.source} />
          </div>
          <div className="text-body text-muted">
            {row.translation ? <MaskedText text={row.translation} /> : null}
          </div>
        </div>
      ))}
    </div>
  )
}
