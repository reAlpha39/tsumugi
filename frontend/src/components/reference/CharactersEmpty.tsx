import type { JSX } from 'react'
import { EmptyState } from '../common/EmptyState'
import { primaryButton, secondaryButton } from '../common/buttons'

/** The detail of a project with no characters. */
export function CharactersEmpty({ onImport, onAddCharacter }: { onImport: () => void; onAddCharacter: () => void }): JSX.Element {
  return (
    <EmptyState title="No characters yet">
      <button type="button" className={primaryButton} onClick={onImport}>Import from VNDB</button>
      <button type="button" className={secondaryButton} onClick={onAddCharacter}>Add character</button>
    </EmptyState>
  )
}
