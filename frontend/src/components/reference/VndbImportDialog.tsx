import { Search } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type FormEvent, type JSX } from 'react'
import { importVndb, searchVndb } from '../../services/api'
import type { VndbHit, VndbImportOut } from '../../types'
import { ButtonSpinner } from '../common/ButtonSpinner'
import { detailMessage } from '../common/errors'
import { FormDialog } from '../common/FormDialog'
import { showError } from '../common/toast'
import { input } from '../settings/fieldStyles'
import { useLatestReply } from './useLatestReply'
import { VndbLink } from './VndbLink'

export interface VndbImportDialogProps {
  slug: string
  /** The linked game: the popup opens with it found and picked. */
  vndbId: string | null
  /** Speakers no character holds, read after the import. */
  countUnnamed: () => Promise<number>
  onImported: () => void
  onClose: () => void
}

interface Done { hit: VndbHit; result: VndbImportOut; unnamed: number | null }

/** What an import did, without the zeros; empty when it changed nothing. */
function figuresOf({ result, unnamed }: Done): { count: number; label: string }[] {
  const updated = result.updated + result.linked
  if (result.added + updated + result.lines_resolved === 0) return []
  const figure = (count: number, noun: string, rest: string) => ({ count, label: `${noun}${count === 1 ? '' : 's'} ${rest}` })
  return [
    figure(result.added, 'character', 'added'),
    figure(updated, 'character', 'updated'),
    figure(result.lines_resolved, 'line', 'matched'),
    figure(result.skipped, 'character', 'skipped'),
    figure(unnamed ?? 0, 'speaker', 'unnamed'),
  ].filter((f) => f.count > 0)
}

function HitRow({ hit, picked, disabled, onPick }: { hit: VndbHit; picked: boolean; disabled: boolean; onPick: () => void }): JSX.Element {
  return (
    <li className={`relative flex items-center gap-4 rounded-control border px-3 py-2.5 ${picked ? 'border-indigo-line bg-indigo-tint' : 'border-rule hover:bg-paper'}`}>
      {/* The label's ::after covers the row, so a click anywhere but the link picks it. */}
      <label className="flex min-w-0 flex-1 items-center gap-3 after:absolute after:inset-0 after:content-['']">
        <input type="radio" name="vndb-game" className="size-4 shrink-0 accent-indigo-solid" checked={picked} disabled={disabled} onChange={onPick} />
        <span className="flex min-w-0 flex-col [overflow-wrap:anywhere]">
          <span className="font-semibold">{hit.title}</span>
          {hit.alttitle && <span lang="ja" className="text-meta text-muted">{hit.alttitle}</span>}
        </span>
      </label>
      <span className="flex shrink-0 items-center gap-4 text-meta text-muted max-[720px]:flex-col max-[720px]:items-end max-[720px]:gap-1">
        {hit.released && <span>{hit.released}</span>}
        <VndbLink id={hit.id} className="relative min-w-14 justify-end" />
      </span>
    </li>
  )
}

function Result({ done }: { done: Done }): JSX.Element {
  const figures = figuresOf(done)
  return (
    <>
      <div className="flex items-baseline justify-between gap-3">
        <p className="min-w-0 text-pane font-semibold [overflow-wrap:anywhere]">
          {done.hit.title}
          {done.hit.alttitle && <span lang="ja" className="ml-2 text-body font-normal text-muted">{done.hit.alttitle}</span>}
        </p>
        <VndbLink id={done.hit.id} className="shrink-0" />
      </div>
      <div role="status">
        {figures.length === 0 ? (
          <p className="rounded-control border border-rule px-4 py-3 text-body text-muted">No changes</p>
        ) : (
          // The 1px gaps over the rule colour are the lines between the cells, also when they wrap.
          <ul className="flex flex-wrap gap-px overflow-hidden rounded-control border border-rule bg-rule">
            {figures.map((f) => (
              <li key={f.label} className="flex min-w-36 flex-1 flex-col bg-surface px-4 py-3">
                <span className="text-[24px] font-semibold leading-[30px]">{f.count.toLocaleString('en-US')}</span>
                <span className="text-meta text-muted">{f.label}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </>
  )
}

/** Find a game on VNDB, import its characters, and see what the import did. The parent unmounts it on close. */
export function VndbImportDialog({ slug, vndbId, countUnnamed, onImported, onClose }: VndbImportDialogProps): JSX.Element {
  // What the popup was opened with: the import itself changes the linked game.
  const [linked] = useState(vndbId)
  const [query, setQuery] = useState(linked ?? '')
  const [hits, setHits] = useState<VndbHit[] | null>(null) // null until a search has answered
  const [searching, setSearching] = useState(linked !== null)
  const [pickedId, setPickedId] = useState<string | null>(null)
  const [importing, setImporting] = useState(false)
  const [done, setDone] = useState<Done | null>(null)
  const boxRef = useRef<HTMLInputElement>(null)
  const [issue, lastIssued] = useLatestReply(slug)
  const picked = hits?.find((h) => h.id === pickedId)

  const search = useCallback((text: string) => {
    const apply = issue()
    const isLatest = () => apply() === lastIssued()
    searchVndb(slug, text).then(
      (found) => {
        if (!isLatest()) return
        setHits(found)
        setPickedId(found.length === 1 ? found[0].id : null)
        setSearching(false)
      },
      (err: unknown) => {
        if (!isLatest()) return
        showError(detailMessage(err, 'Could not search VNDB.'))
        setSearching(false)
      },
    )
  }, [slug, issue, lastIssued])
  useEffect(() => {
    if (linked) search(linked)
  }, [linked, search])

  function submit(e: FormEvent) {
    e.preventDefault()
    if (!query.trim()) return
    setSearching(true)
    search(query.trim())
  }
  async function runImport() {
    if (!picked) return
    setImporting(true)
    try {
      const result = await importVndb(slug, picked.id)
      onImported()
      setDone({ hit: picked, result, unnamed: await countUnnamed().catch(() => null) })
    } catch (err) {
      showError(detailMessage(err, 'Could not import from VNDB.'))
    } finally {
      setImporting(false)
    }
  }

  return (
    <FormDialog
      heading="Import from VNDB"
      dirty={false}
      busy={importing}
      noCancel={done !== null}
      saveLabel={done ? 'Done' : 'Import characters'}
      saveDisabled={!done && (searching || !picked)}
      onSave={done ? onClose : runImport}
      onClose={onClose}
      initialFocus={boxRef}
    >
      {done ? <Result done={done} /> : (
        <>
          <form className="relative" onSubmit={submit}>
            <button type="submit" aria-label="Search" disabled={importing || !query.trim()} className="absolute left-0 top-0 inline-flex size-8 items-center justify-center text-muted enabled:hover:text-ink">
              {searching ? <ButtonSpinner on /> : <Search size={16} aria-hidden="true" />}
            </button>
            <input ref={boxRef} aria-label="Title or v id" placeholder="Title or v id" enterKeyHint="search" className={`${input} pl-8!`} disabled={importing} value={query} onChange={(e) => setQuery(e.target.value)} />
          </form>
          {hits?.length === 0 && <p className="text-body text-muted">No novel found.</p>}
          {hits && hits.length > 0 && (
            <ul aria-label="Results" className="flex flex-col gap-1.5">
              {hits.map((hit) => <HitRow key={hit.id} hit={hit} picked={hit.id === pickedId} disabled={importing} onPick={() => setPickedId(hit.id)} />)}
            </ul>
          )}
        </>
      )}
    </FormDialog>
  )
}
