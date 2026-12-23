import { ArrowDown, ArrowUp, Database } from 'lucide-react'
import type { JobStats } from '../../types'
import { compact } from '../run/figures'

const KINDS = {
  in: { Icon: ArrowUp, word: 'in', title: 'Input tokens' },
  cached: { Icon: Database, word: 'cached', title: 'Input tokens read from cache' },
  out: { Icon: ArrowDown, word: 'out', title: 'Output tokens' },
}

/** One token count behind its icon; the word stays for screen readers. */
export function TokenFigure({ kind, n }: { kind: keyof typeof KINDS; n: number }) {
  const { Icon, word, title } = KINDS[kind]
  return (
    <span title={title} className="relative whitespace-nowrap">
      <Icon size={14} aria-hidden="true" className="mr-1 inline align-[-0.125em] text-muted" />
      {compact(n)}
      <span className="sr-only"> {word}</span>
    </span>
  )
}

/** Input, the cached part of it when a runner reported one, and output; `empty` when either side is unknown. */
export function TokenFigures({ stats, empty }: { stats: Pick<JobStats, 'tokens_in' | 'tokens_out' | 'tokens_cached'>; empty: string }) {
  if (stats.tokens_in == null || stats.tokens_out == null) return empty
  return (
    <span className="inline-flex flex-wrap gap-x-2">
      <TokenFigure kind="in" n={stats.tokens_in} />
      {stats.tokens_cached != null && <TokenFigure kind="cached" n={stats.tokens_cached} />}
      <TokenFigure kind="out" n={stats.tokens_out} />
    </span>
  )
}
