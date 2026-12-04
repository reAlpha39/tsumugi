import type { ReactNode } from 'react'

const escapeRegExp = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

/** `text` with each case-insensitive hit of a term wrapped in `tag` (bold by default). */
export function markTerms(text: string, terms: string[], tag: 'b' | 'mark' = 'b'): ReactNode[] {
  const parts = terms.filter(Boolean).sort((a, b) => b.length - a.length).map(escapeRegExp)
  if (parts.length === 0) return [text]
  const Tag = tag
  const cls = tag === 'mark' ? 'rounded-sm bg-add-strong px-px text-inherit' : 'font-semibold'
  // The capture group puts each hit at an odd index of the split.
  return text.split(new RegExp(`(${parts.join('|')})`, 'gi')).map((part, i) => (i % 2 ? <Tag key={i} className={cls}>{part}</Tag> : part))
}
