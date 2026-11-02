import type { ImportSummary } from '../../types'

/** How many skipped script names are listed before the rest are counted. */
const NAMES_SHOWN = 10

export function ImportResult({ summary }: { summary: ImportSummary }) {
  const unreadable = summary.unreadable ?? [] // absent in answers from a server that predates Yu-ris
  const shown = unreadable.slice(0, NAMES_SHOWN)
  return (
    <>
      <p>
        Kept {summary.kept}, moved {summary.moved}, new {summary.new}, orphaned {summary.orphaned}
      </p>
      {unreadable.length > 0 && (
        <p className="text-ochre-ink">
          {unreadable.length} {unreadable.length === 1 ? 'script' : 'scripts'} could not be read and{' '}
          {unreadable.length === 1 ? 'was' : 'were'} skipped: {shown.join(', ')}
          {unreadable.length > shown.length && ` and ${unreadable.length - shown.length} more`}
        </p>
      )}
      {summary.needs_unencrypted_dll && (
        <p className="text-muted">Encrypted game: version.dll will be installed with the patch.</p>
      )}
    </>
  )
}
