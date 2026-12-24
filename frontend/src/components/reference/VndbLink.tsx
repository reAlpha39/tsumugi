import { ExternalLink } from 'lucide-react'
import type { JSX, ReactNode } from 'react'

export function VndbLink({ id, children = id, className = '' }: { id: string; children?: ReactNode; className?: string }): JSX.Element {
  return (
    <a href={`https://vndb.org/${id}`} target="_blank" rel="noreferrer" className={`inline-flex items-center gap-1 text-meta text-indigo hover:underline ${className}`}>
      {children}
      <ExternalLink size={12} aria-hidden="true" />
    </a>
  )
}
