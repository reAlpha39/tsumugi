import { useEffect, useState, type ReactNode } from 'react'
import { ApiError, approveLine, editLine, getLineDetail, retranslateLine } from '../../services/api'
import type { LineDetail, LineOut } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { Card } from '../common/Card'
import { MaskedText } from '../common/MaskedText'
import { Pill } from '../common/Pill'
import { ScrollRegion } from '../common/ScrollRegion'
import { LineHistory } from '../lines/LineHistory'
import { MessageWindow } from '../lines/MessageWindow'
import { ContextGrid } from './ContextGrid'
import { REASON_BAR, reasonTone } from './reasons'

const primary = primaryButton
const secondary = secondaryButton

const issues = (line: LineOut) => line.qc_issues.map((issue) => issue.message).join('; ')

function Heading({ children }: { children: ReactNode }) {
  return <h3 className="mb-2 text-pane font-semibold">{children}</h3>
}

interface NeedsDetailProps {
  slug: string
  lineId: number
  /** The line left the queue (approved, edited or discarded). */
  onDone: (lineId: number) => void
  /** The line was re-translated; it may have left the queue or changed its reasons. */
  onRetranslated?: () => void
}

/** One queue line in full: context, the message window, why it is here, and what to do about it. */
export function NeedsDetail({ slug, lineId, onDone, onRetranslated }: NeedsDetailProps) {
  const [data, setData] = useState<LineDetail | null>(null)
  const [loadFailed, setLoadFailed] = useState(false)
  const [reads, setReads] = useState(0)
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let current = true
    getLineDetail(slug, lineId).then(
      (loaded) => {
        if (!current) return
        setData(loaded)
        setLoadFailed(false)
      },
      () => current && setLoadFailed(true),
    )
    return () => {
      current = false
    }
  }, [slug, lineId, reads])

  async function act(name: string, failure: string, run: () => Promise<void>) {
    setBusy(name)
    setError(null)
    try {
      await run()
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : undefined
      setError(detail ? `${failure} ${detail}` : failure)
    } finally {
      setBusy(null)
    }
  }

  const approve = () =>
    act('approve', 'Could not approve the line.', async () => {
      await approveLine(slug, lineId)
      onDone(lineId)
    })
  const save = (text: string) =>
    act('save', 'Could not save the translation.', async () => {
      const saved = await editLine(slug, lineId, text)
      if (saved.qc_status === 'error') {
        // Leaving the queue now would ship the Japanese without a word, so the line stays with its issues.
        setReads((n) => n + 1)
        setError(`Saved, but QC still finds errors, so it ships as the original Japanese until fixed: ${issues(saved)}`)
        return
      }
      onDone(lineId)
    })
  const retranslate = () =>
    act('retranslate', 'Could not re-translate the line.', async () => {
      await retranslateLine(slug, lineId)
      setEditing(false)
      setReads((n) => n + 1)
      onRetranslated?.()
    })

  if (loadFailed && !data) return <p className="p-6 text-body text-crimson">Could not load the line.</p>
  if (!data) return null
  const { line, before, after, reasons } = data
  const orphaned = line.status === 'orphaned'
  const title = orphaned ? line.file_path : `${line.file_path}, line ${line.ordinal}`
  const lineTypeCap = line.line_type.charAt(0).toUpperCase() + line.line_type.slice(1)
  const subtitle = line.speaker_raw ? `${lineTypeCap}, ${line.speaker_raw}` : lineTypeCap
  const firstReason = reasons[0]

  return (
    <Card as="section" aria-label="Line detail" className="flex min-h-0 flex-col overflow-hidden">
      <div className="flex items-start justify-between gap-4 border-b border-rule px-5 py-3.5">
        <div className="min-w-0">
          <h3 className="truncate text-pane font-semibold">{title}</h3>
          <p className="truncate text-meta text-muted">{subtitle}</p>
        </div>
        {firstReason && <Pill tone={reasonTone(firstReason.label)}>{firstReason.label}</Pill>}
      </div>

      <ScrollRegion label="Detail body" className="@container flex-1 flex flex-col gap-6 px-5 py-4">
        <div>
          <Heading>Why it&apos;s here</Heading>
          <ul className="flex flex-col gap-1">
            {reasons.map((reason, i) => (
              <li
                key={i}
                className={`rounded-r-control border-l-[3px] px-2.5 py-1.5 ${REASON_BAR[reasonTone(reason.label)]}`}
              >
                {reason.label}: <MaskedText text={reason.message} />
              </li>
            ))}
          </ul>
        </div>

        <ContextGrid before={before} line={line} after={after} />

        {!orphaned && <MessageWindow speaker={line.speaker_raw} preview={line.preview} size="wide" />}

        <div>
          <Heading>History</Heading>
          <LineHistory slug={slug} lineId={lineId} refresh={reads} />
        </div>

        {editing && (
          <div className="flex flex-col gap-2">
            <textarea
              aria-label="Translation"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              rows={4}
              className="w-full rounded-control border border-rule bg-surface p-2 text-body"
            />
            <div className="flex gap-2">
              <button
                type="button"
                className={primary}
                disabled={busy !== null || !draft.trim()}
                onClick={() => save(draft)}
              >
                Save
              </button>
              <button type="button" className={secondary} disabled={busy !== null} onClick={() => setEditing(false)}>
                Cancel
              </button>
            </div>
          </div>
        )}
      </ScrollRegion>

      <div className="flex flex-col gap-2 border-t border-rule bg-surface px-5 py-3">
        {error && (
          <p role="alert" className="text-body text-crimson">
            {error}
          </p>
        )}
        {!editing && (
          <div className="flex items-center gap-2">
            {orphaned ? (
              <button type="button" className={primary} disabled={busy !== null} onClick={() => save('')}>
                Discard translation
              </button>
            ) : (
              <>
                {line.translation !== null && line.qc_status !== 'error' && (
                  <button type="button" className={primary} disabled={busy !== null} onClick={approve}>
                    Approve as is
                  </button>
                )}
                <button
                  type="button"
                  className={secondary}
                  disabled={busy !== null}
                  onClick={() => {
                    setDraft(line.translation ?? '')
                    setEditing(true)
                  }}
                >
                  Edit
                </button>
                <button type="button" className={secondary} disabled={busy !== null} onClick={retranslate}>
                  Re-translate
                </button>
                {line.qc_status === 'error' && (
                  <span className="text-meta text-muted">
                    Fix the QC errors to approve: until then it ships as Japanese
                  </span>
                )}
              </>
            )}
            {busy === 'retranslate' && <span className="text-meta text-muted">Waiting for the draft runner</span>}
          </div>
        )}
      </div>
    </Card>
  )
}
