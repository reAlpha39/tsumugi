import { useEffect, useId, useRef, useState, type JSX, type ReactNode } from 'react'
import type { GlossaryCategory, Proposal, ProposalEdit } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { Card } from '../common/Card'
import { isTyping } from '../common/isTyping'
import { Pill } from '../common/Pill'
import { ScrollRegion } from '../common/ScrollRegion'

const CATEGORIES: GlossaryCategory[] = ['location', 'item', 'concept', 'other']

// A settled proposal's fields only show what was decided: muted like the app's other disabled controls.
const FIELD_CLASS =
  'w-full rounded-control border border-rule bg-input px-3 py-1.5 text-body read-only:opacity-50 disabled:opacity-50'

function highlightTerm(text: string, term: string): ReactNode {
  if (!term || !text.includes(term)) return text
  const parts = text.split(term)
  const elements: ReactNode[] = []
  parts.forEach((part, idx) => {
    if (idx > 0) {
      elements.push(
        <mark key={`mark-${idx}`} className="rounded bg-ochre-tint px-0.5 text-ochre-ink">
          {term}
        </mark>,
      )
    }
    if (part) {
      elements.push(part)
    }
  })
  return elements
}

export interface ProposalDetailProps {
  item: Proposal
  busy: boolean
  error: string | null
  onAccept: (id: number, edit: ProposalEdit) => void
  onReject: (id: number) => void
  onRestore: (id: number) => void
}

export function ProposalDetail({
  item,
  busy,
  error,
  onAccept,
  onReject,
  onRestore,
}: ProposalDetailProps): JSX.Element {
  const [prevId, setPrevId] = useState(item.id)
  const [english, setEnglish] = useState(item.payload.english)
  const [category, setCategory] = useState<GlossaryCategory>(item.payload.category)
  const [entryNote, setEntryNote] = useState(item.payload.entry_note)

  if (item.id !== prevId) {
    setPrevId(item.id)
    setEnglish(item.payload.english)
    setCategory(item.payload.category)
    setEntryNote(item.payload.entry_note)
  }

  const englishId = useId()
  const categoryId = useId()
  const noteId = useId()

  const latestRef = useRef({ item, english, category, entryNote, busy, onAccept, onReject })
  useEffect(() => {
    latestRef.current = { item, english, category, entryNote, busy, onAccept, onReject }
  })

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const latest = latestRef.current
      if (latest.busy) return
      if (e.ctrlKey || e.metaKey || e.altKey) return
      if (isTyping(e.target)) return
      if (latest.item.status !== 'pending') return

      const key = e.key.toLowerCase()
      if (key === 'a') {
        e.preventDefault()
        latest.onAccept(latest.item.id, {
          english: latest.english,
          category: latest.category,
          entry_note: latest.entryNote,
        })
      } else if (key === 'r') {
        e.preventDefault()
        latest.onReject(latest.item.id)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const isSettled = item.status !== 'pending'
  const termLines = item.payload.evidence.term_lines
  const marker = item.payload.marker
  const markerLabel = marker === 'drift' ? 'Drift' : marker === 'stiff' ? 'Stiff' : marker

  return (
    <Card as="section" aria-label="Proposal detail" className="flex min-h-0 flex-col overflow-hidden">
      <div className="flex items-start justify-between gap-4 border-b border-rule px-5 py-3.5">
        <div className="min-w-0">
          <h3 className="truncate text-pane font-semibold" lang="ja">
            {item.key}
          </h3>
          <p className="truncate text-meta text-muted">
            {termLines} {termLines === 1 ? 'line' : 'lines'}
          </p>
        </div>
        {marker && <Pill tone="ochre">{markerLabel}</Pill>}
      </div>

      <ScrollRegion label="Proposal body" className="flex flex-1 flex-col gap-6 px-5 py-4">
        {item.note && (
          <div className="rounded-control border border-rule bg-paper p-3 text-body">
            <h4 className="mb-1 text-meta font-medium text-muted">Why</h4>
            <p className="text-body text-ink">{item.note}</p>
          </div>
        )}

        {item.status !== 'accepted' && (
          <p className="text-meta text-muted">
            {item.payload.english} in {item.payload.evidence.form_lines} of {item.payload.evidence.term_lines} lines
          </p>
        )}

        <div className="flex flex-col gap-3">
          <div>
            <label htmlFor={englishId} className="mb-1 block text-meta text-muted">
              English
            </label>
            <input
              id={englishId}
              type="text"
              value={english}
              onChange={(e) => setEnglish(e.target.value)}
              readOnly={isSettled}
              className={FIELD_CLASS}
            />
          </div>
          <div>
            <label htmlFor={categoryId} className="mb-1 block text-meta text-muted">
              Category
            </label>
            <select
              id={categoryId}
              value={category}
              onChange={(e) => setCategory(e.target.value as GlossaryCategory)}
              disabled={isSettled}
              className={FIELD_CLASS}
            >
              {CATEGORIES.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor={noteId} className="mb-1 block text-meta text-muted">
              Note
            </label>
            <textarea
              id={noteId}
              rows={2}
              value={entryNote}
              onChange={(e) => setEntryNote(e.target.value)}
              readOnly={isSettled}
              className={FIELD_CLASS}
            />
          </div>
        </div>

        {item.samples.length > 0 && (
          <div className="flex flex-col gap-2">
            <h4 className="text-meta font-medium text-muted">Samples</h4>
            {item.samples.map((sample) => (
              <div
                key={sample.line_id}
                className="rounded-control border border-rule bg-paper p-3 text-body"
              >
                <div className="mb-1 text-meta text-muted">
                  {sample.file_path}, line {sample.ordinal}
                </div>
                <p lang="ja" className="text-body text-ink">
                  {highlightTerm(sample.source, item.key)}
                </p>
                {sample.translation && (
                  <p className="mt-1 text-meta text-muted">{sample.translation}</p>
                )}
              </div>
            ))}
          </div>
        )}
      </ScrollRegion>

      {error && (
        <div className="border-t border-rule bg-surface px-5 py-2">
          <p role="alert" className="text-body text-crimson">
            {error}
          </p>
        </div>
      )}

      {item.status === 'pending' && (
        <div className="flex items-center justify-between gap-2 border-t border-rule bg-surface px-5 py-3">
          <div className="flex items-center gap-2">
            <button
              type="button"
              className={primaryButton}
              disabled={busy}
              onClick={() => onAccept(item.id, { english, category, entry_note: entryNote })}
            >
              Accept
            </button>
            <button
              type="button"
              className={secondaryButton}
              disabled={busy}
              onClick={() => onReject(item.id)}
            >
              Reject
            </button>
          </div>
          <span className="text-meta text-muted">A accepts, R rejects</span>
        </div>
      )}

      {item.status === 'rejected' && (
        <div className="flex items-center gap-2 border-t border-rule bg-surface px-5 py-3">
          <button
            type="button"
            className={secondaryButton}
            disabled={busy}
            onClick={() => onRestore(item.id)}
          >
            Restore
          </button>
        </div>
      )}
    </Card>
  )
}
