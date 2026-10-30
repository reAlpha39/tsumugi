import { useCallback, useEffect, useState, type JSX } from 'react'
import { useParams } from 'react-router'
import { Card } from '../../components/common/Card'
import { SectionPage } from '../../components/settings/SectionPage'
import { SpeakersList } from '../../components/settings/SpeakersList'
import { getCharacters, getSpeakers } from '../../services/api'
import { useAssistantChanges } from '../../components/assistant/assistantContext'
import type { CharacterOut, SpeakerOut } from '../../types'

export function SpeakersPage(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  const [speakers, setSpeakers] = useState<SpeakerOut[] | null>(null)
  const [characters, setCharacters] = useState<CharacterOut[] | null>(null)
  const [failed, setFailed] = useState(false)

  const load = useCallback(() => {
    Promise.all([getSpeakers(slug), getCharacters(slug)]).then(
      ([spk, ch]) => {
        setSpeakers(spk)
        setCharacters(ch)
        setFailed(false)
      },
      () => {
        setFailed(true)
      },
    )
  }, [slug])

  useEffect(() => {
    load()
  }, [load])
  useAssistantChanges(load)

  return (
    <SectionPage
      title="Speaker names"
      help="Speaker tags in the script that no character holds yet. Add each as a character, or as an alias of one."
    >
      {failed ? (
        <p role="alert" className="text-crimson">
          Could not load the speakers.
        </p>
      ) : speakers && characters ? (
        <Card className="px-5 py-4">
          {speakers.length === 0 ? (
            <p className="text-muted">Every speaker tag in the script has a character.</p>
          ) : (
            <SpeakersList slug={slug} speakers={speakers} characters={characters} onChanged={load} />
          )}
        </Card>
      ) : null}
    </SectionPage>
  )
}
