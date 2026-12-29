import { useRef, useState, type JSX } from 'react'
import type { CharacterOut, GlossaryOut } from '../../types'
import { detailMessage } from '../common/errors'
import { FormDialog } from '../common/FormDialog'
import { showError, showSuccess, showWarning } from '../common/toast'
import { GlossaryForms } from '../settings/GlossaryForms'
import { useBaseline } from '../settings/useDirty'
import { bodyOf, draftOf, type EntryDraft } from './entryDraft'
import { EntryFields } from './EntryFields'
import { JaName } from './JaName'
import { savePersonName } from './savePersonName'

export interface PersonNameDialogProps {
  slug: string
  character: CharacterOut
  entry: GlossaryOut | null // null: a new name
  onSaved: () => void // close and re-read
  onClose: () => void
  onFormsChanged: () => void
  onDirtyChange?: (dirty: boolean) => void
}

/** Add or edit one of a character's names. The parent unmounts it on close. */
export function PersonNameDialog({ slug, character, entry, onSaved, onClose, onFormsChanged, onDirtyChange }: PersonNameDialogProps): JSX.Element {
  // What the popup was opened with: a re-read must not turn an edit into a create.
  const [opened] = useState(entry)
  const [draft, setDraft] = useState<EntryDraft>(() => (opened ? draftOf(opened) : { ...draftOf(null), category: 'person' }))
  const [formsDirty, setFormsDirty] = useState(false)
  const [busy, setBusy] = useState(false)
  const firstRef = useRef<HTMLInputElement>(null)
  const { dirty } = useBaseline(draft)

  async function save() {
    setBusy(true)
    let linked: boolean
    try {
      linked = await savePersonName(slug, character.id, opened?.id ?? null, bodyOf(draft))
    } catch (err) {
      showError(detailMessage(err, 'Could not save the name.'))
      setBusy(false)
      return
    }
    if (linked) showSuccess('Name saved.')
    else showWarning(`Saved, but the name could not be linked to ${character.name_jp}.`)
    onSaved()
  }

  return (
    <FormDialog
      heading={opened ? <>Edit <JaName text={opened.source_term} /></> : <>New name for <JaName text={character.name_jp} /></>}
      dirty={dirty || formsDirty}
      busy={busy}
      saveLabel={opened ? 'Save' : 'Add name'}
      saveDisabled={!draft.source_term.trim() || !draft.target_term.trim() || formsDirty}
      onSave={save}
      onClose={onClose}
      onDirtyChange={onDirtyChange}
      initialFocus={firstRef}
    >
      {/* Text typed while a save runs would be lost: the popup closes on success. */}
      <fieldset disabled={busy} className="contents">
        <EntryFields draft={draft} onChange={(patch) => setDraft((d) => ({ ...d, ...patch }))} showCategory={opened !== null} firstRef={firstRef} />
        {entry?.kind === 'flexible' && <GlossaryForms slug={slug} entry={entry} onChanged={onFormsChanged} onDirtyChange={setFormsDirty} />}
      </fieldset>
    </FormDialog>
  )
}
