import { useContext } from 'react'
import { EngineContext } from '../../context'
import type { ImportSummary } from '../../types'

/** The import's counts, and what it could not read. Any engine's import names the scripts it skipped; a Kirikiri one
 * also warns about the DLL its patch installs, which no other engine's patch places. */
export function ImportResult({ summary }: { summary: ImportSummary }) {
  const engine = useContext(EngineContext)
  const unreadable = summary.unreadable ?? []
  return (
    <>
      <p>
        Kept {summary.kept}, moved {summary.moved}, new {summary.new}, orphaned {summary.orphaned}
      </p>
      {unreadable.length > 0 && (
        <div role="status" className="rounded-card border border-ochre/20 bg-ochre-tint px-4 py-3 text-meta text-ochre-ink">
          <p>
            {`${unreadable.length} ${unreadable.length === 1 ? 'script' : 'scripts'} could not be read. `}
            {unreadable.length === 1 ? 'Its lines are' : 'Their lines are'} not imported:
          </p>
          <ul className="mt-1 flex flex-col">
            {unreadable.map((name) => (
              <li key={name}>{name}</li>
            ))}
          </ul>
        </div>
      )}
      {engine === 'kirikiri' && summary.needs_unencrypted_dll && (
        <p className="text-muted">Encrypted game: version.dll will be installed with the patch.</p>
      )}
    </>
  )
}
