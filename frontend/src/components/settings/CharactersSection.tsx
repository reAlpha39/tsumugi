import { useEffect, useRef, useState } from 'react'
import { createCharacter, deleteCharacter, getCharacters, getSpeakers, updateCharacter } from '../../services/api'
import type { CharacterBody, CharacterOut, SpeakerOut, VndbImportOut } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { detailMessage } from '../common/errors'
import { SpeakersList } from './SpeakersList'
import { VndbPanel } from './VndbPanel'

const input = 'h-8 w-full rounded-control border border-rule bg-surface px-2 text-body'
const textarea = 'w-full rounded-control border border-rule bg-surface p-2 text-body'

/** The fields as typed: the aliases stay comma-separated text while editing. */
type Fields = Omit<CharacterBody, 'aliases'> & { aliases: string }

/** A row as typed, and `saved`, the character as the server holds it (null until a new row is first saved). */
interface Row extends Fields {
  key: number
  saved: CharacterOut | null
  busy: boolean
  error: string | null
  justSaved: boolean
}

const fieldsOf = (c: CharacterOut): Fields => ({
  name_jp: c.name_jp,
  family_en: c.family_en,
  given_en: c.given_en,
  speaker_en: c.speaker_en,
  aliases: c.aliases.join(', '),
  gender: c.gender,
  notes: c.notes,
  personality_prompt: c.personality_prompt,
})

const EMPTY: Fields = { name_jp: '', family_en: '', given_en: '', speaker_en: '', aliases: '', gender: '', notes: '', personality_prompt: '' }

const rowOf = (key: number, fields: Fields, saved: CharacterOut | null): Row => ({ key, ...fields, saved, busy: false, error: null, justSaved: false })

/** What a row sends. The server trims the text and works out which fields were edited by comparing values. */
function toBody(row: Row): CharacterBody {
  const { name_jp, family_en, given_en, speaker_en, gender, notes, personality_prompt } = row
  const aliases = row.aliases.split(',').map((a) => a.trim()).filter(Boolean)
  return { name_jp, family_en, given_en, speaker_en, aliases, gender, notes, personality_prompt }
}

/**
 * The characters of the project, one row each, with the speaker tags that have no character yet below. A row saves
 * on its own and changes only itself, so what is typed in the other rows stays; the speakers are read again after
 * every change, as a save or a delete can move tags in or out of the list. The VNDB panel above the table imports
 * characters; after an import every row is read again, as the import can change many of them.
 */
export function CharactersSection({ slug, vndbId }: { slug: string; vndbId: string | null }) {
  const nextKey = useRef(0)
  const [version, setVersion] = useState(0) // bumped to read the characters and speakers again
  const [linked, setLinked] = useState(vndbId) // the project is not read again after an import, so the section keeps the id
  const [rows, setRows] = useState<Row[]>([])
  const [speakers, setSpeakers] = useState<SpeakerOut[]>([])
  const [loadError, setLoadError] = useState<string | null>(null)

  useEffect(() => {
    let current = true
    Promise.all([getCharacters(slug), getSpeakers(slug)]).then(
      ([characters, unassigned]) => {
        if (!current) return
        setRows(characters.map((c) => rowOf(nextKey.current++, fieldsOf(c), c)))
        setSpeakers(unassigned)
        setLoadError(null)
      },
      (err) => current && setLoadError(detailMessage(err, 'Could not load the characters.')),
    )
    return () => {
      current = false
    }
  }, [slug, version])

  const refreshSpeakers = () => getSpeakers(slug).then(setSpeakers, (err) => setLoadError(detailMessage(err, 'Could not load the speakers.')))
  const patchRow = (key: number, patch: Partial<Row>) => setRows((prev) => prev.map((row) => (row.key === key ? { ...row, ...patch } : row)))
  const edit = (key: number, patch: Partial<Fields>) => patchRow(key, { ...patch, justSaved: false })

  const add = () => {
    const key = nextKey.current++
    setRows((prev) => [...prev, rowOf(key, EMPTY, null)])
  }

  const save = async (row: Row) => {
    patchRow(row.key, { busy: true, error: null, justSaved: false })
    const body = toBody(row)
    try {
      const saved = row.saved ? await updateCharacter(slug, row.saved.id, body) : await createCharacter(slug, body)
      patchRow(row.key, { ...fieldsOf(saved), saved, busy: false, justSaved: true })
      void refreshSpeakers()
    } catch (err) {
      patchRow(row.key, { busy: false, error: detailMessage(err, 'Could not save the character.') })
    }
  }

  const remove = async (key: number, id: number) => {
    patchRow(key, { busy: true, error: null })
    try {
      await deleteCharacter(slug, id)
      setRows((prev) => prev.filter((row) => row.key !== key))
      void refreshSpeakers()
    } catch (err) {
      patchRow(key, { busy: false, error: detailMessage(err, 'Could not delete the character.') })
    }
  }

  /** A character the speakers list made or changed: the row takes the server's version, or is added. */
  const changedBySpeakers = (character: CharacterOut) => {
    const key = nextKey.current++
    setRows((prev) =>
      prev.some((row) => row.saved?.id === character.id)
        ? prev.map((row) => (row.saved?.id === character.id ? rowOf(row.key, fieldsOf(character), character) : row))
        : [...prev, rowOf(key, fieldsOf(character), character)],
    )
    void refreshSpeakers()
  }

  const imported = (result: VndbImportOut) => {
    setLinked(result.vndb_id)
    setVersion((v) => v + 1)
  }

  return (
    <div>
      <VndbPanel slug={slug} vndbId={linked} hasImported={rows.some((row) => row.saved?.vndb_char_id)} onImported={imported} />
      {loadError && (
        <p role="alert" className="mb-2 text-crimson">
          {loadError}
        </p>
      )}
      <table className="w-full text-left">
        <thead className="text-meta text-muted">
          <tr>
            <th className="py-1 pr-2 font-medium">Japanese name</th>
            <th className="py-1 pr-2 font-medium">Family name</th>
            <th className="py-1 pr-2 font-medium">Given name</th>
            <th className="py-1 pr-2 font-medium">Speaker name</th>
            <th className="py-1 pr-2 font-medium">Gender</th>
            <th className="py-1 pr-2 font-medium">Aliases, separated by commas</th>
            <th className="py-1 pr-2 font-medium">Lines</th>
            <th />
          </tr>
        </thead>
        {rows.map((row, i) => {
          const n = i + 1
          const savedId = row.saved?.id
          return (
            <tbody key={row.key} className="border-t border-rule">
              <tr className="align-top">
                <td className="py-2 pr-2">
                  <input aria-label={`Character ${n} Japanese name`} className={input} value={row.name_jp} onChange={(e) => edit(row.key, { name_jp: e.target.value })} />
                  {row.saved?.auto_named && <p className="mt-1 text-meta text-muted">Named automatically</p>}
                </td>
                <td className="py-2 pr-2">
                  <input aria-label={`Character ${n} family name`} className={input} value={row.family_en} onChange={(e) => edit(row.key, { family_en: e.target.value })} />
                  {!row.saved?.name_en && <p className="mt-1 text-meta text-muted">No English name yet</p>}
                </td>
                <td className="py-2 pr-2">
                  <input aria-label={`Character ${n} given name`} className={input} value={row.given_en} onChange={(e) => edit(row.key, { given_en: e.target.value })} />
                </td>
                <td className="py-2 pr-2">
                  <input aria-label={`Character ${n} speaker name`} className={input} value={row.speaker_en} onChange={(e) => edit(row.key, { speaker_en: e.target.value })} />
                </td>
                <td className="w-28 py-2 pr-2">
                  <input aria-label={`Character ${n} gender`} className={input} value={row.gender} onChange={(e) => edit(row.key, { gender: e.target.value })} />
                </td>
                <td className="py-2 pr-2">
                  <input aria-label={`Character ${n} aliases`} className={input} value={row.aliases} onChange={(e) => edit(row.key, { aliases: e.target.value })} />
                </td>
                <td className="py-2 pr-2">{row.saved?.lines ?? 0}</td>
                <td className="py-2">
                  <div className="flex items-center gap-2">
                    <button type="button" className={primaryButton} aria-label={`Save character ${n}`} disabled={row.busy} onClick={() => void save(row)}>
                      Save
                    </button>
                    {savedId !== undefined && (
                      <button type="button" className={secondaryButton} aria-label={`Delete character ${n}`} disabled={row.busy} onClick={() => void remove(row.key, savedId)}>
                        Delete
                      </button>
                    )}
                    {row.justSaved && <span role="status">Saved</span>}
                  </div>
                </td>
              </tr>
              <tr>
                <td colSpan={8} className="pb-2">
                  <div className="grid grid-cols-2 gap-2">
                    <label className="flex flex-col gap-1">
                      <span className="text-meta text-muted">Notes</span>
                      <textarea aria-label={`Character ${n} notes`} rows={2} className={textarea} value={row.notes} onChange={(e) => edit(row.key, { notes: e.target.value })} />
                    </label>
                    <label className="flex flex-col gap-1">
                      <span className="text-meta text-muted">Speaking style</span>
                      <textarea
                        aria-label={`Character ${n} speaking style`}
                        rows={2}
                        className={textarea}
                        value={row.personality_prompt}
                        onChange={(e) => edit(row.key, { personality_prompt: e.target.value })}
                      />
                    </label>
                  </div>
                </td>
              </tr>
              {row.error && (
                <tr>
                  <td colSpan={8} className="pb-2">
                    <p role="alert" className="text-crimson">
                      {row.error}
                    </p>
                  </td>
                </tr>
              )}
            </tbody>
          )
        })}
      </table>
      <p className="mt-2 text-meta text-muted">
        Family name and Given name make the full English name, family first, that the prompt uses. Speaker name is the name shown in the game's name box. When it is empty, the Given name is
        used.
      </p>
      <div className="mt-3">
        <button type="button" className={secondaryButton} onClick={add}>
          Add character
        </button>
      </div>
      <SpeakersList slug={slug} speakers={speakers} characters={rows.flatMap((row) => (row.saved ? [row.saved] : []))} onChanged={changedBySpeakers} />
    </div>
  )
}
