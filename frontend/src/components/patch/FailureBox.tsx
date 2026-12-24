import { CircleAlert } from 'lucide-react'
import type { PatchFailure } from './failures'

export function FailureBox({ failure }: { failure: PatchFailure }) {
  const { title, detail, lines, more, output } = failure
  return (
    <div role="alert" className="flex gap-2 rounded-control border border-bad-line bg-bad-bg px-3 py-2.5">
      <CircleAlert size={16} aria-hidden="true" className="mt-0.5 shrink-0 text-crimson" />
      <div className="min-w-0 text-muted [overflow-wrap:anywhere]">
        <p className="text-ink">{title}</p>
        {detail && <p>{detail}</p>}
        {lines && (
          <ul className="mt-1">
            {lines.map((line, index) => (
              <li key={index}>{line}</li>
            ))}
            {more !== undefined && <li>{`and ${more.toLocaleString('en-US')} more`}</li>}
          </ul>
        )}
        {output && (
          <details className="mt-1.5">
            <summary className="cursor-pointer font-medium text-indigo">Show output</summary>
            <div className="mt-1.5 max-h-[140px] overflow-auto whitespace-pre-wrap text-meta">{output}</div>
          </details>
        )}
      </div>
    </div>
  )
}
