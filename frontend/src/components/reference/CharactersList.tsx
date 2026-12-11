import type { JSX, ReactNode } from 'react'
import type { Chip } from '../common/FilterChips'
import {
  barWidth, characterPill, characterSubline, linesLabel, type CharacterFilter, type CharacterRow, type CharacterRows,
} from './characterRows'
import { RefList, type RefListProps, type RefListRow } from './RefList'
import { RefPill } from './RefPill'

export interface CharactersListProps extends Pick<RefListProps, 'selectedId' | 'leavingId' | 'arrivedIds' | 'query' | 'onQuery' | 'onSelect'> {
  rows: CharacterRows
  /** An unnamed tag reads "No character holds this tag" only when the project has characters. */
  hasCharacters: boolean
  /** The largest line count among all characters, not only the shown ones. */
  mostLines: number
  filter: CharacterFilter
  onFilter: (f: CharacterFilter) => void
  onAddCharacter: () => void
  /** A form is open: Add character would replace its draft. */
  addDisabled: boolean
  footer: ReactNode
}

const CHIPS: Chip[] = [
  { key: 'all', label: 'All' },
  { key: 'waiting', label: 'Waiting' },
  { key: 'unnamed', label: 'Unnamed' },
  { key: 'no-lines', label: 'No lines' },
  { key: 'rejected', label: 'Rejected' },
]

const BAR = 'h-[3px] w-16 rounded-[2px] bg-paper'

function LineBar({ lines, most }: { lines: number; most: number }): JSX.Element {
  return (
    <span className="flex shrink-0 flex-col items-end gap-1">
      <span className="text-meta text-muted">{linesLabel(lines)}</span>
      <span className={`block ${BAR}`}>
        <span data-testid="line-bar-fill" className="block h-full rounded-[2px] bg-indigo-line" style={{ width: barWidth(lines, most) }} />
      </span>
    </span>
  )
}

const titleOf = (row: CharacterRow): string => {
  switch (row.kind) {
    case 'character': return row.character.name_jp
    case 'proposal': return row.proposal.key
    case 'tag': return row.tag
    case 'person': return row.entry.source_term
    case 'personProposal': return row.proposal.key
    case 'familyName': return row.proposal.key
    case 'identity': return row.proposal.payload.names.join(' = ')
  }
}

export function CharactersList({
  rows, hasCharacters, mostLines, filter, onFilter, onAddCharacter, addDisabled, footer, ...list
}: CharactersListProps): JSX.Element {
  const toRow = (row: CharacterRow): RefListRow => {
    const pill = characterPill(row)
    return {
      id: row.id,
      title: titleOf(row),
      subline: characterSubline(row, hasCharacters),
      right: pill ? <RefPill label={pill.label} tone={pill.tone} /> : row.kind === 'character' ? <LineBar lines={row.character.lines} most={mostLines} /> : null,
    }
  }
  return (
    <RefList
      {...list}
      label="Characters list"
      rowsLabel="Characters"
      searchLabel="Search characters"
      placeholder="Search names and speaker tags"
      chips={CHIPS}
      filter={filter}
      onFilter={(key) => onFilter(key as CharacterFilter)}
      chipsLabel="Characters filter"
      groups={[
        { key: 'waiting', label: 'Waiting for you', count: rows.waiting.length, waiting: true, rows: rows.waiting.map(toRow) },
        { key: 'game', label: 'In this game', count: rows.game.length, rows: rows.game.map(toRow) },
        { key: 'no-lines', label: 'No lines in this game', count: rows.noLines.length, rows: rows.noLines.map(toRow) },
        { key: 'people', label: 'People without a character', count: rows.people.length, rows: rows.people.map(toRow) },
        { key: 'rejected', label: 'Rejected', count: rows.rejected.length, rows: rows.rejected.map(toRow) },
      ]}
      action={
        <button type="button" onClick={onAddCharacter} disabled={addDisabled} className="shrink-0 rounded-control border border-rule px-2.5 py-1.5 text-meta font-medium text-ink hover:bg-paper disabled:opacity-50">
          Add character
        </button>
      }
      footer={footer}
      emptyText="No characters match."
    />
  )
}
