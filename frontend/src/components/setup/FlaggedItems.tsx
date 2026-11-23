import { useEffect, useState, type JSX } from 'react'
import { Link } from 'react-router'
import { acceptProposal, ApiError, getEntryFlags, rejectProposal, removeGlossaryForm } from '../../services/api'
import type { EntryFlag, GlossaryProposal, ProposalEdit } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { primaryButton, secondaryButton } from '../common/buttons'
import { Card } from '../common/Card'
import { Pill } from '../common/Pill'
import { ProposalDetail } from './ProposalDetail'

const WRAP = 'break-words [overflow-wrap:anywhere]'

interface FlaggedItemsProps {
  slug: string
  /** The glossary proposals the judge flagged, as the page last read them. */
  proposals: GlossaryProposal[]
  /** Entry flags still waiting, for the tab badge. */
  onFlagCount?: (count: number) => void
  /** A proposal was accepted or rejected here: the page re-reads proposals and its counts. */
  onProposalsChange: () => Promise<void> | void
}

/** What the judge would use: its stored suggestion, else (older flags) the English a code check turned into this flag. */
export function judgeSuggestion(item: GlossaryProposal): ProposalEdit | null {
  const { suggest, english } = item.payload.judged ?? {}
  if (suggest && Object.keys(suggest).length > 0) return suggest
  return english && english !== item.payload.english ? { english } : null
}

function suggestionText(edit: ProposalEdit): string {
  const parts = [edit.english, edit.kind && (edit.kind === 'flexible' ? 'Flexible' : 'Fixed'), edit.category, edit.entry_note && `Note: ${edit.entry_note}`]
  return parts.filter(Boolean).join(' · ')
}

/** The judge's reason; the check's reason first when the code turned the judge's edit into a flag, then what the judge suggests. */
function JudgedReasons({ item }: { item: GlossaryProposal }) {
  const { judged } = item.payload
  const suggestion = judgeSuggestion(item)
  const row = (label: string, text: string) => (
    <div key={label} className="mt-2 first:mt-0">
      <dt className="text-meta text-muted">{label}</dt>
      <dd className={WRAP}>{text}</dd>
    </div>
  )
  const suggestionRow = suggestion ? row('The judge suggests', suggestionText(suggestion)) : null
  if (!judged?.gate) {
    return (
      <dl className="mt-3 text-body">
        {suggestionRow}
        {row('Why the judge flagged it', judged?.reason ?? item.note ?? '')}
      </dl>
    )
  }
  return (
    <dl className="mt-3 text-body">
      {row('Why it was flagged', judged.gate)}
      {suggestionRow}
      {judged.reason ? row("The judge's reason", judged.reason) : null}
    </dl>
  )
}

export function FlaggedItems({ slug, proposals, onFlagCount, onProposalsChange }: FlaggedItemsProps): JSX.Element {
  const [flags, setFlags] = useState<EntryFlag[]>([])
  const [editingId, setEditingId] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [loaded, setLoaded] = useState(false)
  const [loadFailed, setLoadFailed] = useState(false)

  const refresh = async (current: () => boolean = () => true) => {
    const next = await getEntryFlags(slug)
    if (!current()) return
    setFlags(next)
    setLoadFailed(false)
    onFlagCount?.(next.length)
    setLoaded(true)
  }

  useEffect(() => {
    let current = true
    void refresh(() => current).catch(() => { if (current) { setLoadFailed(true); setLoaded(true) } })
    return () => { current = false }
    // Refresh on project change; the count callback is a stable state setter.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slug])

  // Re-reads what the write may have changed; a failure here says the list is stale, not that the write failed.
  const reload = async (changesProposals: boolean) => {
    try {
      await Promise.all([refresh(), changesProposals ? onProposalsChange() : undefined])
    } catch {
      setError('Could not refresh the list.')
    }
  }

  // Runs one write, then reloads. A 404 or 409 means someone else already settled it: reload and show why.
  const act = async (call: () => Promise<unknown>, fallback: string, changesProposals: boolean) => {
    if (busy) return
    setBusy(true)
    setError(null)
    try {
      await call()
    } catch (err) {
      const settledElsewhere = err instanceof ApiError && (err.status === 404 || err.status === 409)
      if (settledElsewhere) await reload(changesProposals)
      // A 404 says only that it is already gone, and the reload shows that.
      if (!(err instanceof ApiError && err.status === 404)) setError(err instanceof ApiError && err.detail ? err.detail : fallback)
      setBusy(false)
      return
    }
    await reload(changesProposals)
    setBusy(false)
  }

  const accept = (id: number, edit?: ProposalEdit) => act(() => acceptProposal(slug, id, edit), 'Could not accept proposal.', true)
  const reject = (id: number) => act(() => rejectProposal(slug, id), 'Could not reject proposal.', true)
  const dismiss = (flag: EntryFlag) => act(() => removeGlossaryForm(slug, flag.id), 'Could not dismiss the flag.', false)

  if (!loaded) return <p className="text-body text-muted">Loading flagged items…</p>
  const retry = () => refresh().catch(() => setLoadFailed(true))

  return (
    <section aria-label="Flagged by the judge" className="flex min-h-0 flex-col gap-3 overflow-y-auto">
      {loadFailed && (
        <div className="flex flex-wrap items-center gap-3">
          <p role="alert" className="text-body text-crimson">Could not load flagged items.</p>
          <BusyButton className={secondaryButton} onClick={retry}>Retry</BusyButton>
        </div>
      )}
      {error && <p role="alert" className="text-body text-crimson">{error}</p>}
      {!loadFailed && proposals.length === 0 && flags.length === 0 && <p className="text-body text-muted">Nothing flagged.</p>}
      {proposals.map((item) => (
        <Card as="section" role="article" aria-label={`${item.key} flagged proposal`} key={`p${item.id}`} className="min-w-0 p-4">
          <div className="flex min-w-0 flex-wrap items-start justify-between gap-2">
            <h2 lang="ja" className={`min-w-0 text-pane font-semibold ${WRAP}`}>{item.key}</h2>
            <Pill tone="neutral">{item.payload.kind === 'flexible' ? 'Flexible' : 'Fixed'}</Pill>
          </div>
          <p className={`mt-1 text-body ${WRAP}`}>{item.payload.english}</p>
          <JudgedReasons item={item} />
          {editingId === item.id ? (
            <div className="mt-3 flex min-w-0 flex-col gap-2">
              <ProposalDetail slug={slug} item={item} busy={busy} error={null} onAccept={accept} onReject={reject} onRestore={() => undefined} onRollback={() => undefined} />
              <div><button type="button" className={secondaryButton} onClick={() => setEditingId(null)}>Close editor</button></div>
            </div>
          ) : (
            <div className="mt-3 flex flex-wrap gap-2">
              {judgeSuggestion(item) && (
                <BusyButton className={secondaryButton} disabled={busy} onClick={() => accept(item.id, judgeSuggestion(item) ?? undefined)}>Accept suggestion</BusyButton>
              )}
              <BusyButton className={primaryButton} disabled={busy} onClick={() => accept(item.id)}>Accept</BusyButton>
              <button type="button" className={secondaryButton} disabled={busy} onClick={() => setEditingId(item.id)}>Edit</button>
              <BusyButton className={secondaryButton} disabled={busy} onClick={() => reject(item.id)}>Reject</BusyButton>
            </div>
          )}
        </Card>
      ))}
      {flags.map((flag) => (
        <Card as="section" role="article" aria-label={`${flag.source_term} entry flag`} key={`f${flag.id}`} className="min-w-0 p-4">
          <h2 lang="ja" className={`text-pane font-semibold ${WRAP}`}>{flag.source_term}</h2>
          <p className={`mt-1 text-meta text-muted ${WRAP}`}>Main form: {flag.main_form}</p>
          <dl className="mt-3 grid min-w-0 gap-2 text-body sm:grid-cols-2">
            <div className="min-w-0"><dt className="text-meta text-muted">Form the stage wanted</dt><dd className={WRAP}>{flag.text}</dd></div>
            <div className="min-w-0"><dt className="text-meta text-muted">Why the judge refused it</dt><dd className={WRAP}>{flag.reason}</dd></div>
          </dl>
          {flag.line_id !== null && <Link className="mt-2 inline-block text-meta text-indigo underline" to={`/p/${slug}/lines?line=${flag.line_id}`}>#{flag.line_id}</Link>}
          <div className="mt-3">
            <BusyButton className={secondaryButton} disabled={busy} onClick={() => dismiss(flag)}>Dismiss</BusyButton>
          </div>
        </Card>
      ))}
    </section>
  )
}
