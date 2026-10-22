import type { ImportSummary } from '../../types'

export function ImportResult({ summary }: { summary: ImportSummary }) {
  return (
    <>
      <p>
        Kept {summary.kept}, moved {summary.moved}, new {summary.new}, orphaned {summary.orphaned}
      </p>
      {summary.needs_unencrypted_dll && (
        <p className="text-muted">Encrypted game: version.dll will be installed with the patch.</p>
      )}
    </>
  )
}
