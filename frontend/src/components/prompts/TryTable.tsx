import type { TemplateText, TryCell } from '../../types'
import { HistoryDiff } from '../lines/HistoryDiff'
import { diffRows } from '../lines/diffRows'

const headerCell = 'p-3 text-meta font-semibold text-muted'

export interface TryRow {
  id: number
  source: string
  translation: string | null
}

export function TryTable({
  rows,
  cells,
  columns,
  labels,
  selected,
  onSelect,
}: {
  rows: TryRow[]
  cells: TryCell[]
  columns: TemplateText[]
  labels: string[]
  selected: number | null
  onSelect: (id: number) => void
}) {
  const done = cells.filter((c) => c.status === 'done')
  const hasTokens = done.some((c) => c.tokens_in !== null || c.tokens_out !== null)
  return (
    <>
      <table className="w-full table-fixed text-left text-body">
        <thead>
          <tr className="border-b border-rule">
            <th className={headerCell}>Line</th>
            {columns.map((_, i) => (
              <th key={i} className={headerCell}>
                {labels[i]}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr
              key={row.id}
              aria-selected={selected === row.id}
              tabIndex={0}
              onClick={() => onSelect(row.id)}
              onKeyDown={(e) => {
                // A key pressed inside the row (the Show reply summary) is that control's, not the row's.
                if (e.target === e.currentTarget && (e.key === 'Enter' || e.key === ' ')) {
                  e.preventDefault()
                  onSelect(row.id)
                }
              }}
              className={`cursor-pointer border-b border-rule align-top ${
                selected === row.id ? 'border-l-[3px] border-l-indigo-solid bg-indigo-tint' : ''
              }`}
            >
              <td className="p-3">
                <div className="font-mono">#{row.id}</div>
                <div>{row.source}</div>
                <div>{row.translation}</div>
              </td>
              {columns.map((_, i) => {
                const c = cells.find((cell) => cell.line_id === row.id && cell.column === i)
                return (
                  <td key={i} className="p-3">
                    {!c || c.status === 'pending' ? (
                      'Waiting'
                    ) : c.status === 'no_answer' ? (
                      <>
                        <div>No usable answer</div>
                        {c.detail && (
                          <details onClick={(e) => e.stopPropagation()}>
                            <summary>Show reply</summary>
                            {c.detail}
                          </details>
                        )}
                      </>
                    ) : c.status === 'failed' ? (
                      c.reason === 'blocked' ? (
                        'Blocked by prompt filter'
                      ) : (
                        c.detail
                      )
                    ) : c.status === 'cancelled' ? (
                      'Stopped'
                    ) : (
                      <>
                        {c.action && (
                          <span
                            className={`rounded-full px-2 py-1 ${
                              c.action === 'keep'
                                ? 'bg-moss-tint text-moss-ink'
                                : c.action === 'rewrite'
                                  ? 'bg-indigo-tint text-indigo'
                                  : c.action === 'restore'
                                    ? 'bg-ochre-tint text-ochre-ink'
                                    : 'bg-crimson-tint text-crimson'
                            }`}
                          >
                            {c.action[0].toUpperCase() + c.action.slice(1)}
                          </span>
                        )}
                        {c.text && <HistoryDiff diff={diffRows(row.translation ?? '', c.text)} />}
                        {c.note && <p className="mt-2 bg-why p-2">{c.note}</p>}
                      </>
                    )}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
      {hasTokens && (
        <p className="mt-2 text-meta text-muted">
          {done.reduce((n, c) => n + (c.tokens_in ?? 0), 0).toLocaleString('en-US')} tokens in /{' '}
          {done.reduce((n, c) => n + (c.tokens_out ?? 0), 0).toLocaleString('en-US')} tokens out
        </p>
      )}
    </>
  )
}
