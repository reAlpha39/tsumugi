import { ArrowUpRight } from 'lucide-react'
import { Link } from 'react-router'

/** `#<id>` as a link to that line in All lines. */
export function LineLink({ slug, id }: { slug: string; id: number }) {
  return (
    <Link
      to={`/p/${slug}/lines?line=${id}`}
      aria-label={`Open line #${id}`}
      className="inline-flex items-center gap-0.5 text-indigo hover:underline"
    >
      #{id}
      <ArrowUpRight size={12} aria-hidden="true" />
    </Link>
  )
}
