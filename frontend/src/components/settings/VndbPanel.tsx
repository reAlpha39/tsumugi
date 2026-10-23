import { useState } from 'react'
import type { FormEvent } from 'react'
import { importVndb, searchVndb } from '../../services/api'
import type { VndbHit, VndbImportOut } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { detailMessage } from '../common/errors'

const input = 'h-8 w-full rounded-control border border-rule bg-surface px-2 text-body'

/** VNDB ids are `v` and digits; anything else is shown as text, never put into a link. */
const VNDB_ID = /^v[0-9]+$/

const nameParts = (n: number) => (n === 1 ? '1 name part' : `${n} name parts`)
const lines = (n: number) => (n === 1 ? '1 line now has' : `${n} lines now have`)

const summaryOf = (r: VndbImportOut) =>
  `Added ${r.added}, updated ${r.updated}, linked ${r.linked}, skipped ${r.skipped}, ${nameParts(r.ambiguous_keys)} left out as ambiguous, ${lines(r.lines_resolved)} a character.`

interface VndbPanelProps {
  slug: string
  /** The novel the project is linked to, if any. */
  vndbId: string | null
  /** True once some character came from VNDB: the import button then says it updates. */
  hasImported: boolean
  /** Called with what the server answered after an import, so the characters can be read again. */
  onImported: (result: VndbImportOut) => void
}

/**
 * Finds the VNDB novel of the project and imports its characters. A search lists the novels found, each with a
 * button that links the project to it and imports; once linked, the same import runs again from its own button.
 * VNDB's text is shown as plain text only.
 */
export function VndbPanel({ slug, vndbId, hasImported, onImported }: VndbPanelProps) {
  const [text, setText] = useState('')
  const [hits, setHits] = useState<VndbHit[] | null>(null) // null until a search has answered
  const [searching, setSearching] = useState(false)
  const [importing, setImporting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [summary, setSummary] = useState<string | null>(null)

  const search = async (e: FormEvent) => {
    e.preventDefault()
    setSearching(true)
    setError(null)
    try {
      setHits(await searchVndb(slug, text.trim()))
    } catch (err) {
      setError(detailMessage(err, 'Could not search VNDB.'))
    } finally {
      setSearching(false)
    }
  }

  /** With no id the server imports the novel the project is linked to. */
  const runImport = async (id?: string) => {
    setImporting(true)
    setError(null)
    try {
      const result = id === undefined ? await importVndb(slug) : await importVndb(slug, id)
      setSummary(summaryOf(result))
      setHits(null)
      onImported(result)
    } catch (err) {
      setError(detailMessage(err, 'Could not import from VNDB.'))
    } finally {
      setImporting(false)
    }
  }

  return (
    <div className="mb-4 border-b border-rule pb-4">
      {vndbId && (
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <span className="text-meta text-muted">VNDB novel</span>
          {VNDB_ID.test(vndbId) ? (
            <a href={`https://vndb.org/${vndbId}`} target="_blank" rel="noopener noreferrer" className="text-indigo underline">
              {vndbId}
            </a>
          ) : (
            <span>{vndbId}</span>
          )}
          <button type="button" className={primaryButton} disabled={importing} onClick={() => void runImport()}>
            {hasImported ? 'Update from VNDB' : 'Import characters'}
          </button>
        </div>
      )}
      <form className="flex items-end gap-2" onSubmit={(e) => void search(e)}>
        <label className="flex max-w-sm flex-1 flex-col gap-1">
          <span className="text-meta text-muted">Title or v&lt;id&gt;</span>
          <input className={input} value={text} onChange={(e) => setText(e.target.value)} />
        </label>
        <button type="submit" className={secondaryButton} disabled={searching || !text.trim()}>
          Search
        </button>
      </form>
      {hits?.length === 0 && <p className="mt-2 text-muted">No novel found.</p>}
      {hits && hits.length > 0 && (
        <ul className="mt-2 divide-y divide-rule border-y border-rule">
          {hits.map((hit) => (
            <li key={hit.id} className="flex items-center justify-between gap-3 py-2">
              <div className="min-w-0 break-words">
                <span className="font-medium">{hit.title}</span>
                {hit.alttitle && <span className="ml-2 text-muted">{hit.alttitle}</span>}
                {hit.released && <span className="ml-2 text-meta text-muted">{hit.released}</span>}
              </div>
              <button type="button" className={secondaryButton} disabled={importing} onClick={() => void runImport(hit.id)}>
                {`Use this for ${hit.title}`}
              </button>
            </li>
          ))}
        </ul>
      )}
      {error && (
        <p role="alert" className="mt-2 text-crimson">
          {error}
        </p>
      )}
      {summary && (
        <p role="status" className="mt-2">
          {summary}
        </p>
      )}
    </div>
  )
}
