import { useState, type FormEvent, type JSX } from 'react'
import { importVndb, searchVndb } from '../../services/api'
import type { VndbHit, VndbImportOut } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { detailMessage } from '../common/errors'
import { input } from '../settings/fieldStyles'

export interface CharactersEmptyProps {
  slug: string
  onImported: (result: VndbImportOut) => void
  onAddByHand: () => void
}

/** The detail of a project with no characters: find its novel on VNDB and import the names, or add one by hand. */
export function CharactersEmpty({ slug, onImported, onAddByHand }: CharactersEmptyProps): JSX.Element {
  const [text, setText] = useState('')
  const [hits, setHits] = useState<VndbHit[] | null>(null) // null until a search has answered
  const [searching, setSearching] = useState(false)
  const [importing, setImporting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function search(e: FormEvent) {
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
  async function runImport(id: string) {
    setImporting(true)
    setError(null)
    try {
      const result = await importVndb(slug, id)
      setHits(null)
      onImported(result)
    } catch (err) {
      setError(detailMessage(err, 'Could not import from VNDB.'))
    } finally {
      setImporting(false)
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-[20px] font-semibold leading-[1.3] text-ink">No characters yet</h2>
      <form className="flex flex-wrap items-center gap-2" onSubmit={(e) => void search(e)}>
        <input aria-label="Title or v id" placeholder="Title or v id" className={`${input} min-w-0 flex-1`} value={text} onChange={(e) => setText(e.target.value)} />
        <button type="submit" className={secondaryButton} disabled={searching || !text.trim()}>Search VNDB</button>
      </form>
      {error && <p role="alert" className="text-body text-crimson">{error}</p>}
      {hits?.length === 0 && <p className="text-body text-muted">No novel found.</p>}
      {hits && hits.length > 0 && (
        <ul className="divide-y divide-rule border-y border-rule">
          {hits.map((hit, i) => (
            <li key={hit.id} className="flex items-center justify-between gap-3 py-2">
              <div className="min-w-0 break-words">
                <span className="font-medium">{hit.title}</span>
                {hit.alttitle && <span lang="ja" className="ml-2 text-muted">{hit.alttitle}</span>}
                {hit.released && <span className="ml-2 text-meta text-muted">{hit.released}</span>}
              </div>
              <button type="button" className={i === 0 ? primaryButton : secondaryButton} disabled={importing} onClick={() => void runImport(hit.id)}>Import characters</button>
            </li>
          ))}
        </ul>
      )}
      <div>
        <button type="button" onClick={onAddByHand} className="text-body text-indigo underline">Add a character by hand</button>
      </div>
    </div>
  )
}
