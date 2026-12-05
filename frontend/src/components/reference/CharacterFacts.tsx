import type { JSX, ReactNode } from 'react'

const WRAP = '[overflow-wrap:anywhere]'
export function None(): JSX.Element {
  return <span className="text-muted">none</span>
}

/** A heading pair: the label over a 20 px value. */
export function Pair({ label, children }: { label: string; children: ReactNode }): JSX.Element {
  return (
    <div className="min-w-0">
      <dt className="text-meta text-muted">{label}</dt>
      <dd className={`text-[20px] font-semibold leading-[1.3] text-ink ${WRAP}`}>{children}</dd>
    </div>
  )
}

export function Fact({ label, children }: { label: string; children: ReactNode }): JSX.Element {
  return (
    <div className="min-w-0">
      <dt className="text-meta text-muted">{label}</dt>
      <dd className={`text-body ${WRAP}`}>{children}</dd>
    </div>
  )
}

/** The facts between two thin rules. */
export function FactsStrip({ children }: { children: ReactNode }): JSX.Element {
  return <dl className="mt-4 flex flex-wrap gap-x-8 gap-y-2 border-y border-rule py-2">{children}</dl>
}

export function TagsFact({ tags }: { tags: string[] }): JSX.Element {
  return (
    <Fact label="Speaker tags">
      <span className="flex flex-wrap gap-1.5">
        {tags.map((tag) => (
          <span key={tag} data-testid="tag-chip" lang="ja" className="rounded-pill border border-rule bg-paper px-2 py-0.5 font-mono text-meta">{tag}</span>
        ))}
      </span>
    </Fact>
  )
}
