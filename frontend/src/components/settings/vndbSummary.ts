import type { VndbImportOut } from '../../types'

const names = (n: number) => (n === 1 ? '1 name' : `${n} names`)
const lines = (n: number) => (n === 1 ? '1 line now has' : `${n} lines now have`)

/** What an import did, in one sentence. */
export const importSummary = (r: VndbImportOut): string =>
  `Added ${r.added}, updated ${r.updated}, linked ${r.linked}, skipped ${r.skipped}, ${names(r.ambiguous_keys)} left out as ambiguous, ${lines(r.lines_resolved)} a character.`
