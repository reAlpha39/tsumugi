import { ArrowUpRight } from 'lucide-react'
import { Link } from 'react-router'

/** `#<id>` as a link to that line in Scripts; `newTab` for a page with edits that leaving would lose. */
export function LineLink({ slug, id, newTab }: { slug: string; id: number; newTab?: boolean }) {
  return (
    <Link
      to={`/p/${slug}/lines?line=${id}`}
      aria-label={`Open line #${id}`}
      target={newTab ? '_blank' : undefined}
      className="inline-flex items-center gap-0.5 text-indigo hover:underline"
    >
      #{id}
      <ArrowUpRight size={12} aria-hidden="true" />
    </Link>
  )
}
