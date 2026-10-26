import { X } from 'lucide-react'
import type { JSX } from 'react'
import type { CharacterOut, LineOut } from '../../types'
import { CharacterCard } from './CharacterCard'
import { LineHistory } from './LineHistory'
import { MessageWindow } from './MessageWindow'
import { QcIssueActions } from './QcIssueActions'

interface LineInspectorProps {
  slug: string
  line: LineOut
  character?: CharacterOut
  onClose: () => void
  onLineChange?: (line: LineOut) => void
}

/** The 360px side pane on All lines showing the active line's location, message preview, and history timeline. */
export function LineInspector({ slug, line, character, onClose, onLineChange }: LineInspectorProps): JSX.Element {
  const orphaned = line.status === 'orphaned'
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

      <div>
        <h3 className="mb-2 text-pane font-semibold">History</h3>
        <LineHistory slug={slug} lineId={line.id} refresh={line} />
      </div>

      {character && <CharacterCard slug={slug} character={character} />}
    </aside>
  )
}
