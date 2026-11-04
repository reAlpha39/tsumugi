import type { FailureDiagnostics as Diagnostics } from '../../types'
import { LineLink } from '../common/LineLink'

function parseDiagnostics(value: unknown): Diagnostics | null {
  if (typeof value !== 'object' || value === null) return null
  const candidate = value as Partial<Diagnostics>
  if (!Array.isArray(candidate.attempts)) return null
  return {
    runner: typeof candidate.runner === 'string' ? candidate.runner : undefined,
    attempts: candidate.attempts.map((attempt) => {
      if (typeof attempt !== 'object' || attempt === null) return { response: null }
      const item = attempt as { runner?: unknown; response?: unknown; reason?: unknown; line_ids?: unknown }
      return {
        runner: typeof item.runner === 'string' ? item.runner : undefined,
        response: typeof item.response === 'string' ? item.response : null,
        reason: typeof item.reason === 'string' ? item.reason : undefined,
        line_ids: Array.isArray(item.line_ids) ? item.line_ids.filter((id): id is number => typeof id === 'number') : undefined,
      }
    }),
  }
}

/** Shared trace display for live and historical failures. */
export function FailureDiagnostics({ data, slug }: { data: unknown; slug?: string }) {
  const diagnostics = parseDiagnostics(data)
  return (
    <details className="mt-2 ml-36 @max-[480px]:ml-0 border-l-2 border-crimson/40 pl-3">
      <summary className="cursor-pointer text-meta text-muted hover:text-ink">Diagnostic details</summary>
      {!diagnostics ? (
        <p className="mt-1 text-meta text-muted">Diagnostic details are unavailable for this failure.</p>
      ) : (
        <div className="mt-1 space-y-2 text-meta">
          {diagnostics.attempts.length === 0 ? (
            <>
              <p className="text-muted">Runner: {diagnostics.runner ?? 'unavailable'}</p>
              <p className="text-muted">No response attempts were captured.</p>
            </>
          ) : diagnostics.attempts.map((attempt, index) => (
            <section key={index} className="space-y-1">
              <p className="font-medium text-muted">{index === 0 ? 'First response' : `Retry response ${index}`}</p>
              <p className="text-muted">Runner: {attempt.runner ?? diagnostics.runner ?? 'unavailable'}</p>
              {attempt.line_ids && attempt.line_ids.length > 0 && (
                <p className="text-muted">Lines {attempt.line_ids.map((id, lineIndex) => (
                  <span key={id}>{lineIndex > 0 ? ', ' : ''}{slug ? <LineLink slug={slug} id={id} /> : `#${id}`}</span>
                ))}</p>
              )}
              {attempt.response === null ? (
                <p className="text-muted">Response unavailable.</p>
              ) : (
                <pre className="whitespace-pre-wrap break-words font-sans text-muted">{attempt.response}</pre>
              )}
              <p className="text-muted">Rejection reason: {attempt.reason ?? 'unavailable'}</p>
            </section>
          ))}
        </div>
      )}
    </details>
  )
}
