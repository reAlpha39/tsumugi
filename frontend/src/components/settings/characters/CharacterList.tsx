import { Plus } from 'lucide-react'
import type { JSX } from 'react'
import { secondaryButton } from '../../../components/common/buttons'
import { Card } from '../../../components/common/Card'
import { ScrollRegion } from '../../../components/common/ScrollRegion'
import type { CharacterOut } from '../../../types'
import * as fieldStyles from '../fieldStyles'
import { groupCharacters, lineCount } from './characterDraft'

export interface CharacterListProps {
  characters: CharacterOut[]
  selectedId: number | null
  query: string
  onQuery: (query: string) => void
  onSelect: (id: number) => void
  onNew: () => void
}

export function CharacterList({
  characters,
  selectedId,
  query,
  onQuery,
  onSelect,
  onNew,
}: CharacterListProps): JSX.Element {
  const { inGame, noLines } = groupCharacters(characters, query)
  const filteredCount = inGame.length + noLines.length

  const renderRow = (char: CharacterOut) => {
    const isSelected = char.id === selectedId
    return (
      <button
        key={char.id}
        data-layout-multiline
        type="button"
        aria-current={isSelected ? 'true' : undefined}
        onClick={() => onSelect(char.id)}
        className={[
          'w-full border-l-[3px] px-3 py-2 text-left transition-colors',
          isSelected
            ? 'border-l-indigo-solid bg-paper text-ink'
            : 'border-l-transparent text-ink hover:bg-paper/50',
        ].join(' ')}
      >
        <div className="flex items-center justify-between gap-2">
          <div className="min-w-0 flex-1">
            {char.name_en ? (
              <>
                <div className="truncate text-body font-medium text-ink">{char.name_en}</div>
                <div className="truncate text-meta text-muted">{char.name_jp}</div>
              </>
            ) : (
              <div className="truncate text-body font-medium text-ink">{char.name_jp}</div>
            )}
          </div>
          <div className="shrink-0 text-meta text-muted">{lineCount(char.lines)}</div>
        </div>
      </button>
    )
  }

  return (
    <Card className="flex min-h-0 flex-col overflow-hidden">
      <div className="flex flex-col gap-3 border-b border-rule p-4">
        <button
          type="button"
          onClick={onNew}
          className={`flex w-full items-center justify-center ${secondaryButton}`}
        >
          <Plus size={14} className="mr-1.5" aria-hidden="true" />
          <span>New character</span>
        </button>
        <input
          type="text"
          value={query}
          onChange={(e) => onQuery(e.target.value)}
          placeholder="Find a character"
          className={fieldStyles.input}
        />
        <div className="flex items-center justify-between px-1 text-meta text-muted">
          <span>{filteredCount === 1 ? '1 character' : `${filteredCount} characters`}</span>
          <span>Most lines first</span>
        </div>
      </div>

      <ScrollRegion label="Characters" className="flex-1 py-2">
        {characters.length === 0 ? (
          <div className="p-4 text-center text-meta text-muted">No characters yet.</div>
        ) : filteredCount === 0 ? (
          <div className="p-4 text-center text-meta text-muted">No characters match.</div>
        ) : (
          <div className="flex flex-col gap-4">
            {inGame.length > 0 && (
              <div>
                <h3 className="px-4 py-1 text-meta font-semibold text-muted">In this game</h3>
                <div className="flex flex-col">{inGame.map(renderRow)}</div>
              </div>
            )}
            {noLines.length > 0 && (
              <div>
                <h3 className="px-4 py-1 text-meta font-semibold text-muted">
                  No lines in this game
                </h3>
                <div className="flex flex-col">{noLines.map(renderRow)}</div>
              </div>
            )}
          </div>
        )}
      </ScrollRegion>
    </Card>
  )
}
