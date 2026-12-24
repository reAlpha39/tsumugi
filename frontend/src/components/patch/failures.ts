import { extractsByJob, importsDirectly } from '../../context'
import { ApiError } from '../../services/api'
import { detailMessage } from '../common/errors'

/** What the Patch page shows for a failed Build, Install, Uninstall or Launch. */
export interface PatchFailure {
  title: string
  detail?: string
  lines?: string[]
  more?: number
  output?: string
  fix?: { label: string; to: string }
}

/** "Xp3Pack.exe failed: <its output>": the sentence, then what the tool printed. */
const TOOL_FAILED = /^([^\n]*? failed(?: \(exit -?\d+\))?(?: on [^\n:]+)?): ?([\s\S]*)$/

function fromMessage(message: string): PatchFailure {
  const [, title, output] = TOOL_FAILED.exec(message) ?? /^([^\n]*)\n?([\s\S]*)$/.exec(message)!
  const text = output.trim()
  return text ? { title, output: text } : { title }
}

export function actionFailure(err: unknown, fallback: string): PatchFailure {
  return fromMessage(detailMessage(err, fallback))
}

export function buildFailure(err: unknown, slug: string, engine: string): PatchFailure {
  if (!(err instanceof ApiError)) return actionFailure(err, 'The build failed.')
  const body = (err.body ?? {}) as { file?: unknown; lines?: unknown; total?: unknown }
  if (err.detail === 'stale') {
    // a game whose scripts come from a job has no Re-import: its extraction job reads the scripts again and imports them
    const byJob = extractsByJob(engine)
    return {
      title: 'Settings changed since import',
      ...(typeof body.file === 'string' && { detail: `Changed file: ${body.file}` }),
      fix: {
        label: byJob && !importsDirectly(engine) ? 'Extract again' : 'Import again',
        to: `/p/${slug}/settings/game#${byJob ? 'get-scripts' : 'reimport'}`,
      },
    }
  }
  if (err.detail === 'nothing_to_export') {
    return { title: 'Nothing is translated yet', fix: { label: 'Open Pipeline', to: `/p/${slug}/pipeline` } }
  }
  if (Array.isArray(body.lines)) {
    const lines = body.lines.map(String)
    const total = typeof body.total === 'number' ? body.total : lines.length
    const subject = total === 1 ? '1 line holds' : `${total.toLocaleString('en-US')} lines hold`
    return { title: `${subject} text Shift-JIS cannot store`, lines, ...(total > lines.length && { more: total - lines.length }) }
  }
  return actionFailure(err, 'The build failed.')
}
