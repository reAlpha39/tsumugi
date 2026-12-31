import { useEffect, useRef, useState, type JSX } from 'react'
import { createCharacterForEntry, deleteGlossaryEntry, removeGlossaryForm, updateCharacter, updateGlossaryEntry } from '../../services/api'
import type { CharacterOut, GlossaryOut } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { detailMessage } from '../common/errors'
import { control, fieldLabel, input } from '../settings/fieldStyles'
import { useReportDirty } from '../settings/useDirty'
import { blankForm } from './characterCompose'
import { ConfirmDelete } from './ConfirmDelete'
import { EntryDetail } from './EntryDetail'
import { EntryEdit } from './EntryEdit'
import { JaName } from './JaName'
import { PersonNameDialog } from './PersonNameDialog'
import { isGroup, namesOf } from './personRows'
import { RefPill } from './RefPill'
import { showError, showSuccess } from '../common/toast'

/** One write: the call, a toast saying `done`, then `then` on success. The Characters tab's `act` has this shape. */
export type Run = <T>(done: string, call: () => Promise<T>, then?: (result: T) => void) => Promise<void>

const BTN = 'rounded-control border border-rule px-2.5 py-1 text-meta text-ink hover:bg-paper disabled:opacity-50'
const NEW = 'new'
const GROUP = 'grid grid-cols-[96px_minmax(0,1fr)] gap-x-4 max-[720px]:grid-cols-1'

/** A local `Run` with its own busy flag and error, for writes the tab's `act` does not cover. */
function useRun(onChanged: () => void): { run: Run; busy: boolean } {
  const [busy, setBusy] = useState(false)
  async function run<T>(done: string, call: () => Promise<T>, then?: (result: T) => void) {
    setBusy(true)
    try {
      const result = await call() // not `then?.(await call())`: with no `then` that skips the call
      showSuccess(done)
      then?.(result)
      onChanged()
    } catch (err) {
      showError(detailMessage(err, 'Could not save the change.'))
    } finally {
      setBusy(false)
    }
  }
  return { run, busy }
}

const characterLabel = (c: CharacterOut) => (c.name_en ? `${c.name_jp} (${c.name_en})` : c.name_jp)

export interface BelongsToProps {
  slug: string
  entry: GlossaryOut
  characters: CharacterOut[]
  busy: boolean
  run: Run
  /** The character the row now belongs to. */
  onLinked?: (characterId: number) => void
  onDirtyChange?: (dirty: boolean) => void
}

/** Which character a person row belongs to; New character… makes one from two fields and links the row in one write. */
export function BelongsTo({ slug, entry, characters, busy, run, onLinked, onDirtyChange }: BelongsToProps): JSX.Element {
  const [draft, setDraft] = useState<{ name_jp: string; given_en: string } | null>(null)
  useReportDirty(draft !== null && (draft.name_jp !== entry.source_term || draft.given_en !== entry.target_term), onDirtyChange)
  const owners = characters.filter((c) => !isGroup(c, characters))
  const value = entry.character_id ?? (entry.owner_ids.length === 1 ? entry.owner_ids[0] : '')
  const pick = (picked: string) => {
    if (picked === NEW) return setDraft({ name_jp: entry.source_term, given_en: entry.target_term })
    if (picked === '') return void run('Unlinked.', () => updateGlossaryEntry(slug, entry.id, { character_id: null }))
    const id = Number(picked)
    void run('Linked.', () => updateGlossaryEntry(slug, entry.id, { character_id: id }), () => onLinked?.(id))
  }
  const create = (body: { name_jp: string; given_en: string }) =>
    run('Character added.', () => createCharacterForEntry(slug, entry.id, { ...blankForm, ...body }), (out) => {
      setDraft(null)
      onLinked?.(out.character.id)
    })
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <label className={`flex items-center gap-2 ${fieldLabel}`}><span className="whitespace-nowrap">Belongs to</span>
        <select className={`${control} min-w-0 max-w-[200px]`} value={String(value)} disabled={busy} onChange={(e) => pick(e.target.value)}>
          <option value="">—</option>
          {owners.map((c) => <option key={c.id} value={c.id}>{characterLabel(c)}</option>)}
          <option value={NEW}>New character…</option>
        </select>
      </label>
      {draft && (
        <fieldset disabled={busy} className="flex flex-wrap items-end gap-2">
          <label className={`flex flex-col gap-1 ${fieldLabel}`}>Japanese name
            <input lang="ja" className={input} value={draft.name_jp} onChange={(e) => setDraft({ ...draft, name_jp: e.target.value })} />
          </label>
          <label className={`flex flex-col gap-1 ${fieldLabel}`}>Given name
            <input className={input} value={draft.given_en} onChange={(e) => setDraft({ ...draft, given_en: e.target.value })} />
          </label>
          <button type="button" disabled={!draft.name_jp.trim()} onClick={() => void create(draft)} className={primaryButton}>Create</button>
          <button type="button" onClick={() => setDraft(null)} className={secondaryButton}>Cancel</button>
        </fieldset>
      )}
    </div>
  )
}

interface NameRowProps {
  slug: string
  character: CharacterOut
  entry: GlossaryOut
  characters: CharacterOut[]
  busy: boolean
  run: Run
  onEdit: () => void
  onDirtyChange: (dirty: boolean) => void
}

function NameRow({ slug, character, entry, characters, busy, run, onEdit, onDirtyChange }: NameRowProps): JSX.Element {
  const part = entry.name_part === 'family' || entry.name_part === 'given' ? entry.name_part : null
  const updateCharacterToo = () =>
    run('Character saved.', () => updateCharacter(slug, character.id, part === 'family' ? { family_en: entry.target_term } : { given_en: entry.target_term }))
  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-1.5 border-t border-rule py-2 first:border-t-0">
      <span className="min-w-0 text-body [overflow-wrap:anywhere]"><JaName text={entry.source_term} /> → {entry.target_term}</span>
      {entry.owner_ids.length > 1 && <RefPill label="Shared" tone="neutral" />}
      {entry.mismatch && <RefPill label="Mismatch" tone="crimson" />}
      {entry.mismatch && part && <button type="button" disabled={busy} onClick={() => void updateCharacterToo()} className={BTN}>Update the character too</button>}
      <span className="ml-auto flex flex-wrap items-center gap-2">
        <BelongsTo slug={slug} entry={entry} characters={characters} busy={busy} run={run} onDirtyChange={onDirtyChange} />
        <button type="button" disabled={busy} onClick={onEdit} className={BTN}>Edit</button>
        <ConfirmDelete key={entry.id} disabled={busy} onConfirm={() => void run('Name deleted.', () => deleteGlossaryEntry(slug, entry.id))} />
      </span>
    </li>
  )
}

export interface CharacterNamesProps {
  slug: string
  character: CharacterOut
  entries: GlossaryOut[]
  characters: CharacterOut[]
  /** A write landed: the tab re-reads. */
  onChanged: () => void
  onDirtyChange?: (dirty: boolean) => void
  /** The add or edit popup opened or closed: the tab holds its row while open. */
  onDialogChange?: (open: boolean) => void
}

/** A character's person rows under Names, Address and Nicknames; a popup adds or edits one. */
export function CharacterNames({ slug, character, entries, characters, onChanged, onDirtyChange, onDialogChange }: CharacterNamesProps): JSX.Element | null {
  const { run, busy } = useRun(onChanged)
  const [dialog, setDialog] = useState<{ entry: GlossaryOut | null } | null>(null)
  const dialogOpen = dialog !== null
  // The popup and each row's New character… fields report apart; the detail hears one flag.
  const unsaved = useRef<string[]>([])
  const report = (part: string) => (dirty: boolean) => {
    unsaved.current = [...unsaved.current.filter((p) => p !== part), ...(dirty ? [part] : [])]
    onDirtyChange?.(unsaved.current.length > 0)
  }
  useEffect(() => {
    onDialogChange?.(dialogOpen)
    return () => onDialogChange?.(false)
  }, [dialogOpen, onDialogChange])
  const { names, address, nicknames } = namesOf(character.id, entries)
  const groups = ([['Names', names], ['Address', address], ['Nicknames', nicknames]] as const).filter(([, rows]) => rows.length > 0)
  const canAdd = !isGroup(character, characters)
  if (groups.length === 0 && !canAdd && !dialog) return null
  return (
    <section className="mt-7">
      {groups.map(([label, rows]) => (
        <div key={label} role="group" aria-label={label} className={`${GROUP} border-t border-rule py-1 first:border-t-0`}>
          <h3 className="pt-2.5 text-meta text-muted">{label}</h3>
          <ul className="min-w-0">
            {rows.map((entry) => (
              <NameRow key={entry.id} slug={slug} character={character} entry={entry} characters={characters} busy={busy} run={run} onEdit={() => setDialog({ entry })} onDirtyChange={report(`e${entry.id}`)} />
            ))}
          </ul>
        </div>
      ))}
      {canAdd && (
        <div className={`${GROUP} py-1`}>
          {groups.length > 0 ? <span /> : <h3 className="self-center text-meta text-muted max-[720px]:mb-1.5">Names</h3>}
          <button type="button" disabled={busy} onClick={() => setDialog({ entry: null })} className={`${BTN} justify-self-start`}>Add name</button>
        </div>
      )}
      {dialog && (
        <PersonNameDialog
          slug={slug}
          character={character}
          entry={entries.find((e) => e.id === dialog.entry?.id) ?? dialog.entry}
          onSaved={() => { setDialog(null); onChanged() }}
          onClose={() => setDialog(null)}
          onFormsChanged={onChanged}
          onDirtyChange={report('popup')}
        />
      )}
    </section>
  )
}

export interface PersonDetailProps {
  slug: string
  entry: GlossaryOut
  characters: CharacterOut[]
  busy: boolean
  run: Run
  onLinked: (characterId: number) => void
  onDeleted: () => void
  onFormsChanged: () => void
  onDirtyChange: (dirty: boolean) => void
}

/** A person row no character owns: the glossary entry's view, plus Belongs to. The parent keys it by the entry id. */
export function PersonDetail(p: PersonDetailProps): JSX.Element {
  const { slug, entry, run } = p
  const [editing, setEditing] = useState(false)
  if (editing) {
    return (
      <EntryEdit
        slug={slug} entry={entry} busy={p.busy}
        onSave={(body) => run('Name saved.', () => updateGlossaryEntry(slug, entry.id, body), () => { p.onDirtyChange(false); setEditing(false) })}
        onCancel={() => { p.onDirtyChange(false); setEditing(false) }} onFormsChanged={p.onFormsChanged} onDirtyChange={p.onDirtyChange}
      />
    )
  }
  return (
    <EntryDetail
      slug={slug} entry={entry} origin={null} forms={[]} flags={[]} focus={{}} busy={p.busy}
      onKeep={() => {}} onRollBackForm={() => {}} onDismissFlag={() => {}} onRollBack={() => {}}
      onRemoveForm={(form) => void run('Form removed.', () => removeGlossaryForm(slug, form.id))}
      onEdit={() => setEditing(true)}
      onDelete={() => void run('Name deleted.', () => deleteGlossaryEntry(slug, entry.id), p.onDeleted)}
      onDirtyChange={p.onDirtyChange}
      extra={(report) => <BelongsTo slug={slug} entry={entry} characters={p.characters} busy={p.busy} run={run} onLinked={p.onLinked} onDirtyChange={report} />}
    />
  )
}
