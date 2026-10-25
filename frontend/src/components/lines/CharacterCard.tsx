import type { JSX } from 'react'
import { Link } from 'react-router'
import type { CharacterOut } from '../../types'

export function CharacterCard({
  slug,
  character,
}: {
  slug: string
  character: CharacterOut
}): JSX.Element {
  const displayName = character.name_en?.trim() || character.name_jp

  return (
    <div className="border-t border-rule pt-4">
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="text-pane font-semibold">{displayName}</h3>
        <Link to={`/p/${slug}/settings/characters`} className="text-meta text-indigo hover:underline">
          Edit in Settings
        </Link>
      </div>

      <dl className="mt-2 flex flex-col gap-1.5 text-body">
        {character.speaker_en?.trim() ? (
          <div className="flex justify-between gap-2">
            <dt className="shrink-0 text-meta text-muted">Name box</dt>
            <dd className="text-right text-ink">{character.speaker_en}</dd>
          </div>
        ) : null}
        {character.gender?.trim() ? (
          <div className="flex justify-between gap-2">
            <dt className="shrink-0 text-meta text-muted">Gender</dt>
            <dd className="text-right text-ink">{character.gender}</dd>
          </div>
        ) : null}
        {character.personality_prompt?.trim() ? (
          <div className="flex justify-between gap-2">
            <dt className="shrink-0 text-meta text-muted">Style</dt>
            <dd className="text-right text-ink">{character.personality_prompt}</dd>
          </div>
        ) : null}
      </dl>
    </div>
  )
}
