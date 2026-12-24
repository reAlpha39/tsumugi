import { Link } from 'react-router'
import type { Readiness } from '../../types'
import { Card } from '../common/Card'

/** The lines that ship as the original Japanese. Its narrow layout follows the page's `@container`. */
export function QcErrorsCard({ slug, readiness }: { slug: string; readiness: Readiness }) {
  const { errors, error_lines } = readiness
  return (
    <Card as="section" aria-labelledby="patch-errors" className="px-5 py-3.5">
      <h3 id="patch-errors" className="mb-1 text-pane font-semibold">
        QC errors
      </h3>
      <ul>
        {error_lines.map(({ id, file, label }) => (
          <li
            key={id}
            className="grid grid-cols-[80px_minmax(0,1fr)] gap-x-4 border-t border-rule py-2 first:border-t-0 @min-[760px]:grid-cols-[80px_minmax(0,1fr)_minmax(0,1fr)]"
          >
            <Link to={`/p/${slug}/lines?line=${id}`} className="justify-self-start text-indigo underline">
              {`#${id}`}
            </Link>
            <span className="[overflow-wrap:anywhere]">{file}</span>
            <span className="col-start-2 text-muted @min-[760px]:col-start-auto">{label}</span>
          </li>
        ))}
      </ul>
      {errors > error_lines.length && (
        <p className="border-t border-rule pt-2 text-muted">{`and ${(errors - error_lines.length).toLocaleString('en-US')} more`}</p>
      )}
    </Card>
  )
}
