import type { FileOut, LineOut } from '../../types'

export function agentNote(lastStage: string | null): string | null {
  switch (lastStage) {
    case 'review': return 'Review checked'
    case 'fluency': return 'Fluency rewrote'
    case 'escalate': return 'Escalate rewrote'
    case 'autofix': return 'Auto-fix changed it'
    case 'route_review': return 'Read-through rewrote'
    case 'rereview': return 'Re-review changed it'
    case 'human': return 'You edited'
    default: return null
  }
}

export function isAgentChange(lastStage: string | null): boolean {
  return lastStage !== 'human' && agentNote(lastStage) !== null
}

export function sceneProgress(file: FileOut): { accepted: number; drafted: number; text: string } {
  const accepted = (file.by_status.accepted ?? 0) + (file.by_status.reviewed ?? 0) + (file.by_status.approved ?? 0)
  const drafted = file.by_status.drafted ?? 0
  const text = accepted === file.lines ? 'All accepted'
    : accepted === 0 && drafted === 0 ? 'Not started'
      : `${accepted} accepted, ${drafted} drafted of ${file.lines}`
  return { accepted, drafted, text }
}

/** False for an orphan or a line whose source no longer parses: its English can be read but not changed. */
export function isEditable(line: LineOut): boolean {
  return line.status !== 'orphaned'
    && !line.reasons.includes('Re-import needed')
    && !line.qc_issues.some((issue) => issue.rule === 'TAG_PRESERVATION' && issue.message.startsWith('Re-import needed:'))
}
