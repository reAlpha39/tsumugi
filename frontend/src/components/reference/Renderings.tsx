import { useEffect, useState, type JSX } from 'react'
import { getLines } from '../../services/api'
import type { AuditProposal, LineOut } from '../../types'
import { LineLink } from '../common/LineLink'
import { markTerms } from './markTerms'
import { NoticeBox } from '../common/NoticeBox'

const MORE = 10
const NOT_FOUND = '\u0000not-found'

export interface RenderingsProps {
  slug: string
  item: AuditProposal
  picked?: string[]
  onPick?: (spelling: string) => void
  disabled: boolean
}
interface Row { key: string; label: string; count: number; ids: number[]; terms: string[]; found: boolean }

/** The audit's renderings with one example line each, fetched by id. The parent keys it by `item.id`. */
export function Renderings({ slug, item, picked, onPick, disabled }: RenderingsProps): JSX.Element {
  const rows: Row[] = [
    ...item.payload.groups.map((g) => ({ key: g.spelling, label: g.spelling, count: g.count, ids: g.line_ids, terms: g.spellings, found: true })),
    ...(item.payload.not_found.length
      ? [{ key: NOT_FOUND, label: 'Not found', count: item.payload.not_found.length, ids: item.payload.not_found, terms: [], found: false }]
      : []),
  ]
  const [lines, setLines] = useState<Record<number, LineOut>>({})
  const [asked, setAsked] = useState<Record<string, number>>(() =>
    Object.fromEntries(rows.map((r) => [r.key, Math.min(1, r.ids.length)])),
  )
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(false)

  async function load(wanted: number[]) {
    const page = await getLines(slug, { ids: wanted.join(','), limit: wanted.length })
    setLines((prev) => ({ ...prev, ...Object.fromEntries(page.items.map((l) => [l.id, l])) }))
  }

  useEffect(() => {
    let live = true
    const first = rows.flatMap((r) => r.ids.slice(0, 1))
    if (first.length === 0) return
    getLines(slug, { ids: first.join(','), limit: first.length }).then(
      (page) => live && setLines((prev) => ({ ...prev, ...Object.fromEntries(page.items.map((l) => [l.id, l])) })),
      () => live && setError(true),
    )
    return () => {
      live = false
    }
    // oxlint-disable-next-line react-hooks/exhaustive-deps -- the parent keys this by item.id
  }, [slug])

  async function more(row: Row) {
    const from = asked[row.key] ?? 0
    setLoading(true)
    try {
      await load(row.ids.slice(from, from + MORE))
      setAsked((prev) => ({ ...prev, [row.key]: from + MORE }))
      setError(false)
    } catch {
      setError(true)
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="mt-7">
      <h3 className="mb-1.5 text-meta text-muted">Renderings</h3>
      <ul>
        {rows.map((row) => {
          const shown = row.ids.slice(0, asked[row.key] ?? 0).flatMap((id) => (lines[id] ? [lines[id]] : []))
          return (
            <li key={row.key} data-row className={`border-t border-rule py-2 text-body first:border-t-0 ${row.found ? '' : 'text-muted'}`}>
              <div className="flex items-center gap-2">
                {row.found && picked && (
                  <input
                    type="checkbox"
                    aria-label={row.label}
                    checked={picked.includes(row.label)}
                    disabled={disabled}
                    onChange={() => onPick?.(row.label)}
                  />
                )}
                <span className="min-w-0 font-medium [overflow-wrap:anywhere]">{row.label}</span>
                <span className="shrink-0 text-muted">{row.count} lines</span>
              </div>
              {shown.map((line) => (
                <div key={line.id} className="mt-1 flex items-start justify-between gap-3">
                  <div className="min-w-0 [overflow-wrap:anywhere]">
                    <div lang="ja" className="text-muted">{line.source}</div>
                    <div>{line.translation ? markTerms(line.translation, row.terms) : null}</div>
                  </div>
                  <span className="shrink-0 text-meta"><LineLink slug={slug} id={line.id} /></span>
                </div>
              ))}
              {(asked[row.key] ?? 0) < row.ids.length && (
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => void more(row)}
                  className="mt-1 rounded-control border border-rule px-2.5 py-1 text-meta text-ink hover:bg-paper disabled:opacity-50"
                >
                  Show more
                </button>
              )}
            </li>
          )
        })}
      </ul>
      {error && <NoticeBox tone="error">Could not load lines.</NoticeBox>}
    </section>
  )
}
