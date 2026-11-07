import type { JSX, ReactNode } from 'react'
import { Link } from 'react-router'
import type { GlossaryPayload, LiveGlossary } from '../../types'
import { HistoryDiff } from '../lines/HistoryDiff'
import { diffRows } from '../lines/diffRows'

type Entry = NonNullable<LiveGlossary['entry']>

interface Row {
  label: string
  proposed: string
  live: string
  lang?: 'ja'
}

function rows(proposed: GlossaryPayload & { key: string }, entry: Entry): Row[] {
  return [
    { label: 'Japanese', proposed: proposed.key, live: entry.source_term, lang: 'ja' },
    { label: 'English', proposed: proposed.english, live: entry.target_term },
    { label: 'Kind', proposed: proposed.kind ?? 'fixed', live: entry.kind },
    { label: 'Category', proposed: proposed.category, live: entry.category },
    { label: 'Note', proposed: proposed.entry_note, live: entry.notes },
  ]
}

const PANEL = 'min-w-0 rounded-control border bg-paper p-3 text-body'

function Value({ text, lang, children }: { text: string; lang?: 'ja'; children?: ReactNode }): JSX.Element {
  return (
    <dd lang={lang} className="min-w-0 break-words text-ink">
      {children ?? (text || <span className="text-muted">none</span>)}
    </dd>
  )
}

/** An accepted glossary proposal whose entry was edited: what the Scan proposed, and what the glossary holds now. */
export function LiveEntryPanels({
  slug,
  proposed,
  live,
}: {
  slug: string
  proposed: GlossaryPayload & { key: string }
  live: LiveGlossary
}): JSX.Element | null {
  const entry = live.entry
  if (!entry) return null
  const fields = rows(proposed, entry)
  return (
    <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
      <section aria-label="Proposed by the Scan" className={`${PANEL} border-rule`}>
        <h4 className="mb-2 text-meta font-medium text-muted">Proposed by the Scan</h4>
        <dl className="flex flex-col gap-2">
          {fields.map((row) => (
            <div key={row.label}>
              <dt className="text-meta text-muted">{row.label}</dt>
              <Value text={row.proposed} lang={row.lang} />
            </div>
          ))}
        </dl>
      </section>
      <section aria-label="In the glossary now" className={`${PANEL} border-indigo-line`}>
        <h4 className="mb-2 text-meta font-medium text-muted">In the glossary now</h4>
        <dl className="flex flex-col gap-2">
          {fields.map((row) => (
            <div key={row.label}>
              <dt className="text-meta text-muted">{row.label}</dt>
              {row.proposed !== row.live ? (
                // The same diff the History pane shows: what the Scan proposed removed, what the glossary holds added.
                <dd lang={row.lang} className="min-w-0">
                  <HistoryDiff diff={diffRows(row.proposed || null, row.live)} />
                </dd>
              ) : (
                <Value text={row.live} lang={row.lang} />
              )}
            </div>
          ))}
        </dl>
        {entry.forms.length > 0 && (
          <div className="mt-3">
            <h5 className="mb-1 text-meta text-muted">Forms</h5>
            <ul className="flex flex-col gap-2">
              {entry.forms.map((form) => (
                <li key={form.text} className="min-w-0">
                  <span className="break-words text-ink">{form.text}</span>
                  {form.origin === 'owner' && (
                    <span className="ml-2 rounded-full bg-indigo-tint px-1.5 text-meta text-indigo">added by you</span>
                  )}
                  {form.status !== 'listed' && (
                    <span className="ml-2 rounded-full bg-ochre-tint px-1.5 text-meta text-ochre-ink">{form.status}</span>
                  )}
                  {form.when_note && <p className="break-words text-meta text-muted">{form.when_note}</p>}
                </li>
              ))}
            </ul>
          </div>
        )}
        <Link className="mt-3 inline-block text-meta text-indigo underline" to={`/p/${slug}/settings/glossary`}>
          Open in Glossary
        </Link>
      </section>
    </div>
  )
}
