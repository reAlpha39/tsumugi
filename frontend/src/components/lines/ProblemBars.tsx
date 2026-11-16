import type { LineOut } from '../../types'
import { secondaryButton } from '../common/buttons'
import { REASON_BAR } from '../needs/reasons'
import { QcIssueActions } from './QcIssueActions'
import { isEditable } from './scriptsModel'

interface ProblemBarsProps {
  slug: string
  line: LineOut
  /** Holds Auto-fix (an unsaved edit, or a call in flight). */
  disabled: boolean
  /** Auto-fix's tooltip while it is held. */
  disabledReason?: string
  onAutofix: () => void
  onChanged: (line: LineOut) => void
}

const smallButton = `${secondaryButton} text-meta`

const stageWord = (stage?: string) => (stage ? stage.charAt(0).toUpperCase() + stage.slice(1) : 'Flag')

/** One bar per QC issue and per flag, the way Triage shows its reasons. QC bars carry Auto-fix and the issue's own actions. */
export function ProblemBars({ slug, line, disabled, disabledReason, onAutofix, onChanged }: ProblemBarsProps) {
  if (line.qc_issues.length === 0 && line.flags.length === 0) return null
  const actions = isEditable(line)
  return (
    <ul className="flex flex-col gap-2">
      {line.qc_issues.map((issue, i) => (
        <li
          key={`qc:${issue.rule}:${issue.key ?? i}`}
          className={`flex flex-col gap-2 rounded-r-control border-l-[3px] px-2.5 py-2 text-body ${REASON_BAR[issue.severity === 'error' ? 'crimson' : 'ochre']}`}
        >
          <p className="break-words">{issue.message}</p>
          {actions && (
            <div className="flex flex-wrap items-start gap-1.5">
              <button
                type="button"
                className={smallButton}
                disabled={disabled}
                title={disabled ? disabledReason : 'Alt+Q'}
                onClick={onAutofix}
              >
                Auto-fix
              </button>
              <QcIssueActions
                slug={slug}
                lineId={line.id}
                rule={issue.rule}
                issueKey={issue.key}
                message={issue.message}
                severity={issue.severity}
                onChanged={onChanged}
              />
            </div>
          )}
        </li>
      ))}
      {line.flags.map((flag, i) => (
        <li key={`flag:${i}`} className={`flex flex-col gap-1 rounded-r-control border-l-[3px] px-2.5 py-2 text-body ${REASON_BAR.ochre}`}>
          <span className="text-meta font-medium">{stageWord(flag.stage)}</span>
          <p className="break-words">{flag.note}</p>
        </li>
      ))}
    </ul>
  )
}
