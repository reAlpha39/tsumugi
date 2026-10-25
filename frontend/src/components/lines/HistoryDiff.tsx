import type { JSX } from 'react'
import { MaskedText } from '../common/MaskedText'
import type { RowDiff } from './diffRows'

export function HistoryDiff({ diff }: { diff: RowDiff }): JSX.Element {
  return (
    <div
      role="group"
      aria-label="Changes"
      className="mt-2 overflow-hidden rounded-window border border-rule text-body"
    >
      {diff.rows.map((row, rowIdx) => {
        const rowKindClass =
          row.kind === 'add'
            ? 'bg-moss-tint'
            : row.kind === 'del'
              ? 'bg-crimson-tint'
              : 'text-muted'

        return (
          <div
            key={rowIdx}
            data-kind={row.kind}
            className={`grid grid-cols-[24px_1fr] py-1 pr-2.5 ${rowKindClass}`}
          >
            <span
              className={`text-center font-semibold ${
                row.kind === 'add'
                  ? 'text-moss-ink'
                  : row.kind === 'del'
                    ? 'text-crimson'
                    : ''
              }`}
            >
              {row.kind === 'add' ? '+' : row.kind === 'del' ? '−' : ''}
            </span>
            <span className="min-h-5 min-w-0 whitespace-pre-wrap break-words">
              {row.words !== null
                ? row.words.map((part, partIdx) => {
                    if (part.kind === 'del') {
                      return (
                        <mark
                          key={partIdx}
                          className="rounded-sm bg-del-strong px-px text-inherit"
                        >
                          <MaskedText text={part.text} />
                        </mark>
                      )
                    }
                    if (part.kind === 'ins') {
                      return (
                        <mark
                          key={partIdx}
                          className="rounded-sm bg-add-strong px-px text-inherit"
                        >
                          <MaskedText text={part.text} />
                        </mark>
                      )
                    }
                    return <MaskedText key={partIdx} text={part.text} />
                  })
                : <MaskedText text={row.text} />}
            </span>
          </div>
        )
      })}
    </div>
  )
}
