import { X } from 'lucide-react'
import type { JSX } from 'react'
import type { CharacterOut, LineOut } from '../../types'
import { secondaryButton } from '../common/buttons'
import type { AutofixNote } from './autofixMessage'
import { CharacterCard } from './CharacterCard'
import { LineHistory } from './LineHistory'
import { MessageWindow } from './MessageWindow'
import { QcIssueActions } from './QcIssueActions'

function stageWord(stage?: string): string {
  if (!stage) return 'Flag'
  if (stage === 'review') return 'Review'
  if (stage === 'spot-check') return 'Spot-check'
  return stage.charAt(0).toUpperCase() + stage.slice(1)
}

interface LineInspectorProps {
  slug: string
  line: LineOut
  character?: CharacterOut
  onClose: () => void
  onLineChange?: (line: LineOut) => void
  /** Runs an auto-fix for the line; without it the pane has no Auto-fix button. */
  onAutofix?: (line: LineOut) => void
  /** True while a call for this line is in flight, from the button or from Alt+Q. */
  autofixPending?: boolean
  /** The result of this line's last button click that has something to say: its text was kept, or the call failed. */
  autofixNote?: AutofixNote | null
}

/** The 360px side pane on All lines showing the active line's location, message preview, and history timeline. */
export function LineInspector({
  slug,
  line,
  character,
  onClose,
  onLineChange,
  onAutofix,
  autofixPending = false,
  autofixNote = null,
}: LineInspectorProps): JSX.Element {
  const orphaned = line.status === 'orphaned'
  const clean = line.qc_status === 'clean'
  const where = [line.file_path, orphaned ? null : `line ${line.ordinal}`, line.line_type].filter(Boolean).join(', ')

  return (
    <aside
      aria-label="Line inspector"
      className="flex w-[360px] shrink-0 flex-col gap-4 overflow-y-auto border-l border-rule bg-surface px-3 py-4"
    >
      <div className="flex items-start justify-between gap-2">
        <p className="text-meta text-muted">{where}</p>
        <button
          type="button"
          aria-label="Close inspector"
          onClick={onClose}
          className="text-muted hover:text-ink"
        >
          <X aria-hidden="true" className="size-4" />
        </button>
      </div>

      {!orphaned && <MessageWindow speaker={line.speaker_raw} preview={line.preview} />}

      {line.flags && line.flags.length > 0 && (
        <div>
          <h3 className="mb-2 text-pane font-semibold">Flags</h3>
          <ul className="flex flex-col gap-2">
            {line.flags.map((flag, idx) => (
              <li
                key={`${line.id}:flag:${idx}`}
                className="flex flex-col gap-1.5 rounded-control border border-rule bg-surface p-2 text-body"
              >
                <span className="text-meta font-medium">{stageWord(flag.stage)}</span>
                <span className="text-meta">{flag.note}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {line.qc_issues && line.qc_issues.length > 0 && (
        <div>
          <h3 className="mb-2 text-pane font-semibold">QC</h3>
          <ul className="flex flex-col gap-2">
            {line.qc_issues.map((issue, idx) => (
              <li
                key={`${line.id}:${issue.rule}:${issue.key || idx}`}
                className="flex flex-col gap-1.5 rounded-control border border-rule bg-surface p-2 text-body"
              >
                <span className="text-meta">{issue.message}</span>
                {!orphaned && (
                  <QcIssueActions
                    slug={slug}
                    lineId={line.id}
                    rule={issue.rule}
                    issueKey={issue.key}
                    message={issue.message}
                    severity={issue.severity}
                    onChanged={(updated) => onLineChange?.(updated)}
                  />
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {!orphaned && onAutofix && (
        <div className="flex flex-col gap-2">
          <div className="flex items-center gap-2">
            <button
              type="button"
              className={secondaryButton}
              disabled={clean || autofixPending}
              title={clean ? 'Nothing to fix: no open QC issue' : undefined}
              onClick={() => onAutofix(line)}
            >
              Auto-fix
            </button>
            {autofixPending && <span className="text-meta text-muted">Waiting for the auto-fix runner</span>}
          </div>
          {autofixNote?.kind === 'kept' && (
            <p role="status" className="text-body text-muted">
              {autofixNote.text}
            </p>
          )}
          {autofixNote?.kind === 'failed' && (
            <p role="alert" className="text-body text-crimson">
              {autofixNote.text}
            </p>
          )}
        </div>
      )}

      <div>
        <h3 className="mb-2 text-pane font-semibold">History</h3>
        <LineHistory slug={slug} lineId={line.id} refresh={line} />
      </div>

      {character && <CharacterCard slug={slug} character={character} />}
    </aside>
  )
}
