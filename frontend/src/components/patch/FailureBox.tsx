import { NoticeBox } from '../common/NoticeBox'
import type { PatchFailure } from './failures'

export function FailureBox({ failure }: { failure: PatchFailure }) {
  const { title, detail, lines, more, output } = failure
  return (
    <NoticeBox tone="error">
      <p>{title}</p>
      <div className="text-muted">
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
    </NoticeBox>
  )
}
