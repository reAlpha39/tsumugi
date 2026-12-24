import type { JSX } from 'react'
import { primaryButton, secondaryButton } from '../common/buttons'

/** The detail of a project with no characters. */
export function CharactersEmpty({ onImport, onAddCharacter }: { onImport: () => void; onAddCharacter: () => void }): JSX.Element {
  return (
    <div className="flex h-full flex-col items-center justify-center gap-4 py-10">
      <h2 className="text-[20px] font-semibold leading-[1.3] text-ink">No characters yet</h2>
      <div className="flex flex-wrap justify-center gap-2">
        <button type="button" className={primaryButton} onClick={onImport}>Import from VNDB</button>
        <button type="button" className={secondaryButton} onClick={onAddCharacter}>Add character</button>
      </div>
    </div>
  )
}
