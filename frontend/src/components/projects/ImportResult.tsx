import { useContext } from 'react'
import { EngineContext } from '../../context'
import type { ImportSummary } from '../../types'
import { UnreadableNotice } from './UnreadableNotice'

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
      <UnreadableNotice unreadable={unreadable} />
      {engine === 'kirikiri' && summary.needs_unencrypted_dll && (
        <p className="text-muted">Encrypted game: version.dll will be installed with the patch.</p>
      )}
    </>
  )
}
