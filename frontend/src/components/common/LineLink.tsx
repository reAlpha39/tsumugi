import type { ReactNode } from 'react'
import { ArrowUpRight } from 'lucide-react'
import { Link } from 'react-router'

/** `#<id>`, or the text given, as a link to that line in Scripts; `newTab` for a page with edits that leaving would lose. */
export function LineLink({ slug, id, newTab, children = `#${id}` }: { slug: string; id: number; newTab?: boolean; children?: ReactNode }) {
  return (
    <Link
      to={`/p/${slug}/lines?line=${id}`}
      aria-label={`Open line #${id}`}
      target={newTab ? '_blank' : undefined}
      className="inline-flex items-center gap-0.5 text-indigo hover:underline"
    >
      {children}
      <ArrowUpRight size={12} aria-hidden="true" />
    </Link>
  )
}
