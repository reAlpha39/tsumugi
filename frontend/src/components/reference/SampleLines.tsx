import { useEffect, useState, type JSX } from 'react'
import { getLines } from '../../services/api'
import type { LineOut } from '../../types'
import { LineLink } from '../common/LineLink'
import { detailMessage } from '../common/errors'
import { markTerms } from './markTerms'

const FIRST = 5
const MORE = 10
/** Up to 5 lines that hold the term, with Show more loading 10 at a time. Left out when there is none. */
export function SampleLines({ slug, term, forms }: { slug: string; term: string; forms: string[] }): JSX.Element | null {
  const [items, setItems] = useState<LineOut[]>([])
  const [total, setTotal] = useState<number | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    getLines(slug, { source: term, limit: FIRST, offset: 0 }).then(
      (page) => {
        if (!live) return
        setItems(page.items)
        setTotal(page.total)
      },
      (err) => live && setError(detailMessage(err, 'Could not load lines.')),
    )
    return () => {
      live = false
    }
  }, [slug, term])

  async function more() {
    setLoading(true)
    try {
      const page = await getLines(slug, { source: term, limit: MORE, offset: items.length })
      setItems((prev) => [...prev, ...page.items])
      setTotal(page.total)
      setError(null)
    } catch (err) {
      setError(detailMessage(err, 'Could not load lines.'))
    } finally {
      setLoading(false)
    }
  }

  if (error && items.length === 0) return <p role="alert" className="mt-7 text-meta text-crimson">{error}</p>
  if (!total) return null
  return (
    <section className="mt-7">
      <h3 className="mb-1.5 text-meta text-muted">Lines</h3>
      <ul>
        {items.map((line) => (
          <li key={line.id} className="flex items-start justify-between gap-3 border-t border-rule py-2 text-body first:border-t-0">
            <div className="min-w-0">
              <div lang="ja" className="text-muted">{markTerms(line.source, [term])}</div>
              <div>{line.translation ? markTerms(line.translation, forms) : null}</div>
            </div>
            <span className="shrink-0 text-meta"><LineLink slug={slug} id={line.id} /></span>
          </li>
        ))}
      </ul>
      {error && <p role="alert" className="text-meta text-crimson">{error}</p>}
      {items.length < total && (
        <button
          type="button"
          disabled={loading}
          onClick={more}
          className="mt-1 rounded-control border border-rule px-2.5 py-1 text-meta text-ink hover:bg-paper disabled:opacity-50"
        >
          Show more
        </button>
      )}
    </section>
  )
}
