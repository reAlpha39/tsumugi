import { useState } from 'react'
import { createCharacter, updateCharacter } from '../../services/api'
import type { CharacterOut, SpeakerOut } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { secondaryButton } from '../common/buttons'
import { detailMessage } from '../common/errors'
import { control } from './fieldStyles'

const input = `${control} w-48`

interface SpeakerRowProps {
  slug: string
  speaker: SpeakerOut
  characters: CharacterOut[]
  onChanged: (character: CharacterOut) => void
}

function SpeakerRow({ slug, speaker, characters, onChanged }: SpeakerRowProps) {
  const tag = speaker.speaker
  const [target, setTarget] = useState('') // the chosen character's id, as the select holds it
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const character = characters.find((c) => String(c.id) === target)

  const run = async (call: () => Promise<CharacterOut>) => {
    setBusy(true)
    setError(null)
    try {
      onChanged(await call())
    } catch (err) {
      setError(detailMessage(err, `Could not add ${tag}.`))
    } finally {
      setBusy(false)
    }
  }

  return (
    <tr className="border-t border-rule align-top">
      <td className="py-2 pr-4">{tag}</td>
      <td className="py-2 pr-4">{speaker.lines}</td>
      <td className="py-2">
        <div className="flex flex-wrap items-center gap-2">
          <BusyButton className={secondaryButton} disabled={busy} onClick={() => run(() => createCharacter(slug, { name_jp: tag }))}>
            {`Add ${tag} as character`}
          </BusyButton>
          <select aria-label={`Add ${tag} as alias of`} className={input} value={target} onChange={(e) => setTarget(e.target.value)}>
            <option value="">Choose a character</option>
            {characters.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name_jp}
              </option>
            ))}
          </select>
          <BusyButton
            className={secondaryButton}
            disabled={busy || !character}
            onClick={() => character && run(() => updateCharacter(slug, character.id, { aliases: [...character.aliases, tag] }))}
          >
            Add as alias
          </BusyButton>
        </div>
        {error && (
          <p role="alert" className="mt-1 text-crimson">
            {error}
          </p>
        )}
      </td>
    </tr>
  )
}

interface SpeakersListProps {
  slug: string
  speakers: SpeakerOut[]
  /** The characters the server holds, which a tag can be added to as an alias. */
  characters: CharacterOut[]
  /** The character the server saved after a tag was added as a character or as an alias. */
  onChanged: (character: CharacterOut) => void
}

/** The speaker tags in the script that no character holds yet, each with a way to give it a character. */
export function SpeakersList({ slug, speakers, characters, onChanged }: SpeakersListProps) {
  if (speakers.length === 0) return null
  return (
    <div className="mt-6">
      <h4 className="mb-1 font-medium">Speakers without a character</h4>
      <table className="w-full text-left">
        <thead className="text-meta text-muted">
          <tr>
            <th className="py-1 pr-4 font-medium">Speaker</th>
            <th className="py-1 pr-4 font-medium">Lines</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {speakers.map((speaker) => (
            <SpeakerRow key={speaker.speaker} slug={slug} speaker={speaker} characters={characters} onChanged={onChanged} />
          ))}
        </tbody>
      </table>
    </div>
  )
}
