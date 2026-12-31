import { useState, type JSX } from 'react'
import type { GlossaryBody, GlossaryOut } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { GlossaryForms } from '../settings/GlossaryForms'
import { useBaseline, useReportDirty } from '../settings/useDirty'
import { bodyOf, draftOf } from './entryDraft'
import { EntryFields } from './EntryFields'
import { JaName } from './JaName'

export interface EntryEditProps {
  slug: string
  entry: GlossaryOut | null // null: a new term
  busy: boolean
  onSave: (body: GlossaryBody) => void
  onCancel: () => void
  onFormsChanged: () => void
  onDirtyChange: (dirty: boolean) => void
}

/** The draft is state, so a re-read entry never resets it; the parent keys this by the entry id. */
export function EntryEdit({ slug, entry, busy, onSave, onCancel, onFormsChanged, onDirtyChange }: EntryEditProps): JSX.Element {
  const [draft, setDraft] = useState(() => draftOf(entry))
  const [formsDirty, setFormsDirty] = useState(false)
  const { dirty } = useBaseline(draft)
  useReportDirty(dirty || formsDirty, onDirtyChange)
  return (
    // Off while a write is out: its answer closes this, and text typed meanwhile would be lost.
    <fieldset disabled={busy} className="min-w-0">
      <div className="flex items-start justify-between gap-4">
        <h2 className="min-w-0 text-[20px] font-semibold leading-[1.3] text-ink [overflow-wrap:anywhere]">
          {entry ? <JaName text={entry.source_term} /> : 'New term'}
        </h2>
        <div className="flex shrink-0 gap-2">
          <button type="button" onClick={onCancel} className={secondaryButton}>Cancel</button>
          <button type="button" onClick={() => onSave(bodyOf(draft))} className={primaryButton}>Save entry</button>
        </div>
      </div>
      <div className="mt-4">
        <EntryFields draft={draft} onChange={(patch) => setDraft((d) => ({ ...d, ...patch }))} showCategory />
      </div>
      {entry && entry.kind === 'flexible' && (
        <GlossaryForms slug={slug} entry={entry} onChanged={onFormsChanged} onDirtyChange={setFormsDirty} />
      )}
    </fieldset>
  )
}
