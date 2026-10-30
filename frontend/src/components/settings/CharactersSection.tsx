import { useCallback, useEffect, useState, type JSX } from 'react'
import { Card } from '../common/Card'
import { detailMessage } from '../common/errors'
import { CharacterEditor } from './characters/CharacterEditor'
import { CharacterList } from './characters/CharacterList'
import { groupCharacters } from './characters/characterDraft'
import { useReportDirty } from './useDirty'
import { VndbPanel } from './VndbPanel'
import { getCharacters } from '../../services/api'
import { useAssistantChanges } from '../assistant/assistantContext'
import type { CharacterOut } from '../../types'

export interface CharactersSectionProps {
  slug: string
  vndbId: string | null
  onCountChange?: (count: number) => void
  onDirtyChange?: (dirty: boolean) => void
}

export function CharactersSection({
  slug,
  vndbId,
  onCountChange,
  onDirtyChange,
}: CharactersSectionProps): JSX.Element {
  const [characters, setCharacters] = useState<CharacterOut[]>([])
  const [loaded, setLoaded] = useState(false)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [selected, setSelected] = useState<number | 'new' | null>(null)
  const [pending, setPending] = useState<number | 'new' | null>(null)
  const [editorKey, setEditorKey] = useState(0)
  const [dirty, setDirty] = useState(false)
  const [query, setQuery] = useState('')
  const [version, setVersion] = useState(0)
  const [linked, setLinked] = useState<string | null>(vndbId)

  useReportDirty(dirty, onDirtyChange)
  // An assistant change is read only while the editor holds no unsaved edit; the editor then shows the new values.
  useAssistantChanges(() => {
    if (dirty) return
    setVersion((v) => v + 1)
    setEditorKey((k) => k + 1)
  })

  useEffect(() => {
    if (loaded) {
      onCountChange?.(characters.length)
    }
  }, [characters.length, loaded, onCountChange])

  const show = useCallback((next: number | 'new' | null) => {
    setSelected(next)
    setEditorKey((k) => k + 1)
    setDirty(false)
  }, [])

  useEffect(() => {
    let current = true
    getCharacters(slug).then(
      (chars) => {
        if (!current) return
        setCharacters(chars)
        setLoaded(true)
        setLoadError(null)
        setSelected((prev) => {
          if (prev === 'new') return 'new'
          if (prev !== null && chars.some((c) => c.id === prev)) {
            return prev
          }
          const { inGame, noLines } = groupCharacters(chars, '')
          const first = inGame[0] ?? noLines[0]
          const nextId = first ? first.id : null
          setEditorKey((k) => k + 1)
          setDirty(false)
          return nextId
        })
      },
      (err) => {
        if (current) {
          setLoadError(detailMessage(err, 'Could not load the characters.'))
        }
      },
    )
    return () => {
      current = false
    }
  }, [slug, version])

  const select = (next: number | 'new') => {
    if (next === selected) {
      setPending(null)
      return
    }
    if (dirty) {
      setPending(next)
    } else {
      setPending(null)
      show(next)
    }
  }

  const handleDiscard = () => {
    if (pending !== null) {
      const next = pending
      setPending(null)
      show(next)
    }
  }

  const handleSaved = (saved: CharacterOut, created: boolean) => {
    setCharacters((prev) => {
      if (created) {
        return [...prev, saved]
      }
      return prev.map((c) => (c.id === saved.id ? saved : c))
    })
    if (pending !== null) {
      const next = pending
      setPending(null)
      show(next)
    } else {
      setPending(null)
      setSelected(saved.id)
      setDirty(false)
    }
  }

  const handleDeleted = (id: number) => {
    const nextChars = characters.filter((c) => c.id !== id)
    setCharacters(nextChars)
    setPending(null)
    const { inGame, noLines } = groupCharacters(nextChars, '')
    const first = inGame[0] ?? noLines[0]
    show(first ? first.id : null)
  }

  const currentCharacter =
    typeof selected === 'number'
      ? characters.find((c) => c.id === selected) ?? null
      : null

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3.5">
      <VndbPanel
        slug={slug}
        vndbId={linked}
        hasImported={characters.some((c) => Boolean(c.vndb_char_id))}
        onImported={(result) => {
          if (result.vndb_id) setLinked(result.vndb_id)
          setVersion((v) => v + 1)
        }}
      />

      {loadError && (
        <div
          role="alert"
          className="rounded-card border border-crimson/20 bg-crimson-tint px-4 py-3 text-meta text-crimson"
        >
          {loadError}
        </div>
      )}

      <div className="grid min-h-0 flex-1 grid-cols-[280px_minmax(0,1fr)] xl:grid-cols-[340px_minmax(0,1fr)] gap-3.5">
        <CharacterList
          characters={characters}
          selectedId={typeof selected === 'number' ? selected : null}
          query={query}
          onQuery={setQuery}
          onSelect={(id) => select(id)}
          onNew={() => select('new')}
        />

        {selected === null ? (
          <Card className="flex min-h-0 flex-1 items-center justify-center p-8 text-center text-meta text-muted">
            No characters yet. Add one with New character, or import them from VNDB.
          </Card>
        ) : (
          <CharacterEditor
            key={editorKey}
            slug={slug}
            character={currentCharacter}
            unsavedBar={pending === null ? null : { onDiscard: handleDiscard }}
            onSaved={handleSaved}
            onDeleted={handleDeleted}
            onDirtyChange={setDirty}
          />
        )}
      </div>
    </div>
  )
}
