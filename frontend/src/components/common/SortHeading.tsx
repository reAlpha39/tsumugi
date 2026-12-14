import { ArrowDown, ArrowUp } from 'lucide-react'
import type { JSX } from 'react'

export type SortDir = 'asc' | 'desc'

interface SortHeadingProps<K extends string> {
  label: string
  sortKey: K
  sort: K
  dir: SortDir
  onSort: (key: K) => void
  /** The whole `th` class string. */
  className: string
  /** Right-align the label (numeric columns). */
  end?: boolean
}

/** A table heading that sorts: a full-width button, with an arrow and `aria-sort` on the sorted one. */
export function SortHeading<K extends string>({ label, sortKey, sort, dir, onSort, className, end = false }: SortHeadingProps<K>): JSX.Element {
  const sorted = sortKey === sort
  const Arrow = dir === 'asc' ? ArrowUp : ArrowDown
  return (
    <th className={className} aria-sort={sorted ? (dir === 'asc' ? 'ascending' : 'descending') : undefined}>
      <button type="button" onClick={() => onSort(sortKey)} className={`inline-flex w-full items-center gap-1 hover:text-ink ${end ? 'justify-end' : ''} ${sorted ? 'text-ink' : ''}`}>
        {label}
        {sorted && <Arrow size={14} aria-hidden="true" />}
      </button>
    </th>
  )
}
