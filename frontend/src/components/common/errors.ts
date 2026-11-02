import { ApiError } from '../../services/api'

interface Validation {
  loc?: unknown
  msg?: unknown
}

/** FastAPI's own validation answer: `detail` is a list of `{loc, msg}`. */
function validationMessage(detail: unknown[]): string | null {
  const parts = (detail as Validation[])
    .filter((item) => typeof item?.msg === 'string')
    .map((item) => {
      // loc is ['body', 0, 'base_url']: drop 'body' and count list positions from 1, as the screen does.
      const where = Array.isArray(item.loc) ? item.loc.slice(1).map((p) => (typeof p === 'number' ? `row ${p + 1}` : String(p))).join(' ') : ''
      return `${where ? `${where}: ` : ''}${String(item.msg)}`
    })
  return parts.length ? parts.join('; ') : null
}

/** The backend's `detail` text for a failed call, or `fallback` when it sent none. */
export function detailMessage(err: unknown, fallback: string): string {
  if (!(err instanceof ApiError)) return 'Could not reach the server.'
  if (err.detail) return err.detail
  const detail = (err.body as { detail?: unknown } | null)?.detail
  return (Array.isArray(detail) ? validationMessage(detail) : null) ?? fallback
}

/** What the user reads for a failed import, whether it ran from the import button or at the end of a dump. */
export function importErrorMessage(err: unknown): string {
  if (!(err instanceof ApiError)) return 'Could not reach the server.'
  const body = (err.body ?? {}) as { message?: unknown; file?: unknown; line?: unknown; reason?: unknown }
  if ((err.detail === 'encrypted' || err.detail === 'needs_extraction') && typeof body.message === 'string') return body.message
  if (err.detail === 'parse_error') {
    const where = `${String(body.file ?? '')}${body.line ? `:${String(body.line)}` : ''}`
    return `${where} ${String(body.reason ?? '')}`.trim()
  }
  return err.detail ?? 'The import failed.'
}
