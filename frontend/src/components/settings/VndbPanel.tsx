import { useState } from 'react'
import type { FormEvent, JSX } from 'react'
import { importVndb, searchVndb } from '../../services/api'
import type { VndbHit, VndbImportOut } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { Card } from '../common/Card'
import { detailMessage } from '../common/errors'
import * as fieldStyles from './fieldStyles'

/** VNDB ids are `v` and digits; anything else is shown as text, never put into a link. */
const VNDB_ID = /^v[0-9]+$/

const names = (n: number) => (n === 1 ? '1 name' : `${n} names`)
const lines = (n: number) => (n === 1 ? '1 line now has' : `${n} lines now have`)

const summaryOf = (r: VndbImportOut) =>
  `Added ${r.added}, updated ${r.updated}, linked ${r.linked}, skipped ${r.skipped}, ${names(r.ambiguous_keys)} left out as ambiguous, ${lines(r.lines_resolved)} a character.`

export interface VndbPanelProps {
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
export function VndbPanel({ slug, vndbId, hasImported, onImported }: VndbPanelProps): JSX.Element {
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
    <Card className="px-4 py-3">
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-meta text-muted">VNDB id</span>
        {vndbId ? (
          VNDB_ID.test(vndbId) ? (
            <a
              href={`https://vndb.org/${vndbId}`}
              target="_blank"
              rel="noopener noreferrer"
              className="text-indigo underline"
            >
              {vndbId}
            </a>
          ) : (
            <span>{vndbId}</span>
          )
        ) : (
          <span className="text-muted">Not linked</span>
        )}
        {vndbId && (
          <button
            type="button"
            className={primaryButton}
            disabled={importing}
            onClick={() => void runImport()}
          >
            {hasImported ? 'Update from VNDB' : 'Import characters'}
          </button>
        )}
        <div className="flex-1" />
        <form className="flex items-center gap-2" onSubmit={(e) => void search(e)}>
          <input
            aria-label="Title or v<id>"
            placeholder="Find another novel, title or v id"
            className={`${fieldStyles.input} w-64`}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <button
            type="submit"
            className={secondaryButton}
            disabled={searching || !text.trim()}
          >
            Search
          </button>
        </form>
      </div>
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
              <button
                type="button"
                className={secondaryButton}
                disabled={importing}
                onClick={() => void runImport(hit.id)}
              >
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
    </Card>
  )
}
