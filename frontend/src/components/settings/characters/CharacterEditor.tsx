import { useId, useMemo, useState, type JSX } from 'react'
import { BusyButton } from '../../../components/common/BusyButton'
import { dangerButton, primaryButton, secondaryButton } from '../../../components/common/buttons'
import { Card } from '../../../components/common/Card'
import { detailMessage } from '../../../components/common/errors'
import { ScrollRegion } from '../../../components/common/ScrollRegion'
import { createCharacter, deleteCharacter, updateCharacter } from '../../../services/api'
import type { CharacterOut } from '../../../types'
import * as fieldStyles from '../fieldStyles'
import { useReportDirty } from '../useDirty'
import { AliasChips } from './AliasChips'
import {
  draftOf,
  GENDERS,
  isDirty,
  lineCount,
  mergeDraft,
  toBody,
  type Draft,
} from './characterDraft'

export interface CharacterEditorProps {
  slug: string
  character: CharacterOut | null
  unsavedBar: { onDiscard: () => void } | null
  onSaved: (saved: CharacterOut, created: boolean) => void
  onDeleted: (id: number) => void
  onDirtyChange: (dirty: boolean) => void
}

export function CharacterEditor({
  slug,
  character,
  unsavedBar,
  onSaved,
  onDeleted,
  onDirtyChange,
}: CharacterEditorProps): JSX.Element {
  const [edits, setEdits] = useState<Partial<Draft>>({})
  const [saving, setSaving] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const nameJpId = useId()
  const speakerEnId = useId()
  const familyEnId = useId()
  const givenEnId = useId()
  const genderId = useId()
  const aliasesId = useId()
  const notesId = useId()
  const personalityId = useId()

  const base = useMemo(() => draftOf(character), [character])
  const draft = mergeDraft(base, edits)
  const dirty = isDirty(base, edits)

  useReportDirty(dirty, onDirtyChange)

  const updateField = <K extends keyof Draft>(key: K, value: Draft[K]) => {
    setEdits((prev) => ({ ...prev, [key]: value }))
    setSaved(false)
  }

  const handleSave = async () => {
    setError(null)
    setSaving(true)
    try {
      const body = toBody(draft)
      const isNew = character === null
      let savedChar: CharacterOut
      if (isNew) {
        savedChar = await createCharacter(slug, body)
      } else {
        savedChar = await updateCharacter(slug, character.id, body)
      }
      setEdits({})
      setSaved(true)
      onSaved(savedChar, isNew)
    } catch (err) {
      setError(detailMessage(err, 'Could not save character.'))
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async () => {
    if (!character) return
    setError(null)
    setDeleting(true)
    try {
      await deleteCharacter(slug, character.id)
      onDeleted(character.id)
    } catch (err) {
      setError(detailMessage(err, 'Could not delete character.'))
    } finally {
      setDeleting(false)
    }
  }

  const subtitle = character
    ? `${character.name_en || 'No English name yet'}, ${lineCount(character.lines)}${character.vndb_char_id ? `, VNDB ${character.vndb_char_id}` : ''}`
    : 'Not saved yet'

  return (
    <Card as="section" aria-label="Character editor" className="@container flex min-h-0 flex-col overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rule px-5 py-4">
        <div>
          <h2 className="text-base font-semibold text-ink">
            {character ? character.name_jp : 'New character'}
          </h2>
          <p className="text-meta text-muted">{subtitle}</p>
        </div>
        <div className="flex items-center gap-2">
          {saved && (
            <span role="status" className="text-meta font-medium text-forest">
              Saved
            </span>
          )}
          {character && (
            <BusyButton
              disabled={saving || deleting}
              onClick={() => handleDelete()}
              className={dangerButton}
            >
              Delete
            </BusyButton>
          )}
          <BusyButton
            disabled={saving || deleting}
            onClick={() => handleSave()}
            className={primaryButton}
          >
            Save
          </BusyButton>
        </div>
      </div>

      {unsavedBar && (
        <div
          role="status"
          className="flex items-center justify-between border-b border-rule bg-paper px-5 py-2 text-meta text-muted"
        >
          <span>Unsaved changes. Save or discard.</span>
          <button type="button" onClick={unsavedBar.onDiscard} className={secondaryButton}>
            Discard
          </button>
        </div>
      )}

      {error && (
        <div role="alert" className="border-b border-crimson/20 bg-crimson-tint px-5 py-2 text-meta text-crimson">
          {error}
        </div>
      )}

      <ScrollRegion label="Character fields" className="p-5">
        <div className="grid grid-cols-1 gap-4 @min-[560px]:grid-cols-2">
          <div>
            <label htmlFor={nameJpId} className={fieldStyles.fieldLabel}>
              Japanese name
            </label>
            <input
              id={nameJpId}
              type="text"
              className={fieldStyles.input}
              value={draft.name_jp}
              onChange={(e) => updateField('name_jp', e.target.value)}
            />
            {character?.auto_named && (
              <p className="mt-1 text-meta text-muted">Named automatically</p>
            )}
          </div>

          <div>
            <label htmlFor={speakerEnId} className={fieldStyles.fieldLabel}>
              Speaker name
            </label>
            <input
              id={speakerEnId}
              type="text"
              className={fieldStyles.input}
              value={draft.speaker_en}
              onChange={(e) => updateField('speaker_en', e.target.value)}
            />
            <p className="mt-1 text-meta text-muted">
              Shown in the game&apos;s name box. Empty uses the given name.
            </p>
          </div>

          <div>
            <label htmlFor={familyEnId} className={fieldStyles.fieldLabel}>
              Family name
            </label>
            <input
              id={familyEnId}
              type="text"
              className={fieldStyles.input}
              value={draft.family_en}
              onChange={(e) => updateField('family_en', e.target.value)}
            />
          </div>

          <div>
            <label htmlFor={givenEnId} className={fieldStyles.fieldLabel}>
              Given name
            </label>
            <input
              id={givenEnId}
              type="text"
              className={fieldStyles.input}
              value={draft.given_en}
              onChange={(e) => updateField('given_en', e.target.value)}
            />
            <p className="mt-1 text-meta text-muted">
              Family and given name make the full English name, family first, that the prompt uses.
            </p>
          </div>

          <div>
            <label htmlFor={genderId} className={fieldStyles.fieldLabel}>
              Gender
            </label>
            <select
              id={genderId}
              className={fieldStyles.input}
              value={draft.gender}
              onChange={(e) => updateField('gender', e.target.value)}
            >
              <option value="">Not set</option>
              {GENDERS.map((g) => (
                <option key={g} value={g}>
                  {g}
                </option>
              ))}
              {draft.gender && !GENDERS.includes(draft.gender) && (
                <option value={draft.gender}>{draft.gender}</option>
              )}
            </select>
          </div>

          <div>
            <label htmlFor={aliasesId} className={fieldStyles.fieldLabel}>
              Aliases
            </label>
            <AliasChips
              id={aliasesId}
              aliases={draft.aliases}
              input={draft.aliasInput}
              onAliases={(aliases) => updateField('aliases', aliases)}
              onInput={(aliasInput) => updateField('aliasInput', aliasInput)}
            />
          </div>

          <div className="col-span-full @min-[560px]:col-span-2">
            <label htmlFor={notesId} className={fieldStyles.fieldLabel}>
              Notes
            </label>
            <textarea
              id={notesId}
              rows={3}
              className={fieldStyles.textarea}
              value={draft.notes}
              onChange={(e) => updateField('notes', e.target.value)}
            />
          </div>

          <div className="col-span-full @min-[560px]:col-span-2">
            <label htmlFor={personalityId} className={fieldStyles.fieldLabel}>
              Speaking style
            </label>
            <textarea
              id={personalityId}
              rows={3}
              className={fieldStyles.textarea}
              value={draft.personality_prompt}
              onChange={(e) => updateField('personality_prompt', e.target.value)}
            />
          </div>
        </div>
      </ScrollRegion>
    </Card>
  )
}
