import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { ApiError, approveLine, autofixLine, editLine, getLineDetail, retranslateLine } from '../../services/api'
import type { LineDetail, LineOut } from '../../types'
import { ButtonSpinner } from '../common/ButtonSpinner'
import { primaryButton, secondaryButton } from '../common/buttons'
import { Card } from '../common/Card'
import { MaskedText } from '../common/MaskedText'
import { Pill } from '../common/Pill'
import { ScrollRegion } from '../common/ScrollRegion'
import { autofixKeptMessage } from '../lines/autofixMessage'
import { LineHistory } from '../lines/LineHistory'
import { MessageWindow } from '../lines/MessageWindow'
import { QcIssueActions } from '../lines/QcIssueActions'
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
  draft: string | null
  onDraft: (text: string | null) => void
}

/** One queue line in full: context, the message window, why it is here, and what to do about it. */
export function NeedsDetail({ slug, lineId, onDone, onRetranslated, draft, onDraft }: NeedsDetailProps) {
  const [data, setData] = useState<LineDetail | null>(null)
  const [loadFailed, setLoadFailed] = useState(false)
  const [reads, setReads] = useState(0)
  const [busy, setBusy] = useState<string | null>(null)
  const [qcCalls, setQcCalls] = useState(0) // Fix and Dismiss calls in flight, which hold Approve and Re-translate too
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const busyRef = useRef<string | null>(null)
  const textareaId = useId()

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
    if (busyRef.current !== null) return
    busyRef.current = name
    setBusy(name)
    setError(null)
    setMessage(null)
    try {
      await run()
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : undefined
      setError(detail ? `${failure} ${detail}` : failure)
    } finally {
      busyRef.current = null
      setBusy(null)
    }
  }

  const shownText = draft ?? data?.line.translation ?? ''
  const edited = draft !== null && draft !== (data?.line.translation ?? '')
  const orphaned = data?.line.status === 'orphaned'
  const working = busy !== null || qcCalls > 0
  const canApprove =
    data !== null &&
    !orphaned &&
    !working &&
    shownText.trim().length > 0 &&
    !(data.line.qc_status === 'error' && !edited)
  const canRetranslate = data !== null && !orphaned && !working
  const canAutofix = canRetranslate && data.line.qc_status !== 'clean'

  const approveAndNext = () =>
    act('approve', 'Could not approve the line.', async () => {
      if (edited) {
        const saved = await editLine(slug, lineId, shownText)
        if (saved.qc_status === 'error') {
          setReads((n) => n + 1)
          setError(`Saved, but QC still finds errors, so it ships as the original Japanese until fixed: ${issues(saved)}`)
          return
        }
      }
      await approveLine(slug, lineId)
      onDraft(null)
      onDone(lineId)
    })

  const retranslate = () =>
    act('retranslate', 'Could not re-translate the line.', async () => {
      await retranslateLine(slug, lineId)
      setReads((n) => n + 1)
      onDraft(null)
      onRetranslated?.()
    })

  const autofix = () =>
    act('autofix', 'Could not auto-fix the line.', async () => {
      const res = await autofixLine(slug, lineId)
      if (res.outcome === 'kept') {
        setMessage(autofixKeptMessage(res.note))
        setReads((n) => n + 1) // the backend noted the line as flagged: History shows it
      } else {
        setReads((n) => n + 1)
        onDraft(null)
        onRetranslated?.()
      }
    })

  const discard = () =>
    act('discard', 'Could not discard the translation.', async () => {
      await editLine(slug, lineId, '')
      onDraft(null)
      onDone(lineId)
    })

  const latestRef = useRef({
    data,
    canApprove,
    canRetranslate,
    canAutofix,
    approveAndNext,
    retranslate,
    autofix,
  })
  useEffect(() => {
    latestRef.current = {
      data,
      canApprove,
      canRetranslate,
      canAutofix,
      approveAndNext,
      retranslate,
      autofix,
    }
  })

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const latest = latestRef.current
      if (!latest.data) return

      if (e.ctrlKey && e.code === 'Enter') {
        e.preventDefault()
        if (latest.canApprove && busyRef.current === null) {
          latest.approveAndNext()
        }
      } else if (e.altKey && e.code === 'KeyR') {
        e.preventDefault()
        if (latest.canRetranslate && busyRef.current === null) {
          latest.retranslate()
        }
      } else if (e.altKey && e.code === 'KeyQ') {
        e.preventDefault()
        // a held key repeats keydown; each one would start a paid call as soon as the last ends
        if (!e.repeat && latest.canAutofix && busyRef.current === null) {
          latest.autofix()
        }
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  if (loadFailed && !data) return <p className="p-6 text-body text-crimson">Could not load the line.</p>
  if (!data) return null
  const { line, before, after, reasons } = data
  const title = orphaned ? line.file_path : `${line.file_path}, line ${line.ordinal}`
  const lineTypeCap = line.line_type.charAt(0).toUpperCase() + line.line_type.slice(1)
  const subtitle = line.speaker_raw ? `${lineTypeCap}, ${line.speaker_raw}` : lineTypeCap
  const firstReason = reasons[0]

  return (
    <Card as="section" aria-label="Line detail" className="flex min-h-0 flex-col overflow-hidden">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-rule px-5 py-3.5">
        <div className="min-w-0">
          <h3 className="wrap-anywhere text-pane font-semibold">{title}</h3>
          <p className="wrap-anywhere text-meta text-muted">{subtitle}</p>
        </div>
        {firstReason && <Pill tone={reasonTone(firstReason.label)}>{firstReason.label}</Pill>}
      </div>

      <ScrollRegion label="Detail body" className="@container flex-1 flex flex-col gap-6 px-5 py-4">
        <div>
          <Heading>Why it&apos;s here</Heading>
          <ul className="flex flex-col gap-1">
            {reasons.map((reason, i) => (
              <li
                key={reason.rule ? `${reason.rule}:${reason.key || i}` : `${reason.kind}-${i}`}
                className={`flex flex-wrap items-center justify-between gap-2 rounded-r-control border-l-[3px] px-2.5 py-1.5 ${REASON_BAR[reasonTone(reason.label)]}`}
              >
                <div>
                  {reason.label}: <MaskedText text={reason.message} />
                </div>
                {reason.kind === 'qc' && reason.rule && !orphaned && (
                  <QcIssueActions
                    slug={slug}
                    lineId={lineId}
                    rule={reason.rule}
                    issueKey={reason.key}
                    message={reason.message}
                    severity={reason.severity ?? 'warning'}
                    fixDisabled={edited || working}
                    fixTitle={edited ? 'Save or discard your edit first' : undefined}
                    dismissDisabled={working}
                    onBusy={(isBusy) => setQcCalls((n) => n + (isBusy ? 1 : -1))}
                    onChanged={(_updated, action) => {
                      setMessage(null)
                      setReads((n) => n + 1)
                      onRetranslated?.()
                      if (action === 'fix') {
                        onDraft(null)
                      }
                    }}
                  />
                )}
              </li>
            ))}
          </ul>
        </div>

        <ContextGrid before={before} line={line} after={after} />

        {!orphaned && (
          <div className="grid grid-cols-1 items-start gap-4 @min-[560px]:grid-cols-2">
            <MessageWindow speaker={line.speaker_raw} preview={line.preview} size="wide" />
            <div>
              <label htmlFor={textareaId} className="mb-1 block text-meta text-muted">
                Translation
              </label>
              <textarea
                id={textareaId}
                rows={4}
                className="w-full rounded-control border border-rule bg-input p-2 text-body"
                value={shownText}
                onChange={(e) => onDraft(e.target.value)}
              />
            </div>
          </div>
        )}

        <div>
          <Heading>History</Heading>
          <LineHistory slug={slug} lineId={lineId} refresh={reads} />
        </div>
      </ScrollRegion>

      <div className="flex flex-col gap-2 border-t border-rule bg-surface px-5 py-3">
        {error && (
          <p role="alert" className="text-body text-crimson">
            {error}
          </p>
        )}
        {message && (
          <p role="status" className="text-body text-muted">
            {message}
          </p>
        )}
        <div className="flex items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            {orphaned ? (
              <button type="button" className={primary} disabled={busy !== null} aria-busy={busy === 'discard'} onClick={discard}>
                <ButtonSpinner on={busy === 'discard'} />
                Discard translation
              </button>
            ) : (
              <>
                <button
                  type="button"
                  className={primary}
                  disabled={!canApprove}
                  aria-busy={busy === 'approve'}
                  onClick={approveAndNext}
                >
                  <ButtonSpinner on={busy === 'approve'} />
                  Approve and next
                </button>
                <button type="button" className={secondary} disabled={!canRetranslate} aria-busy={busy === 'retranslate'} onClick={retranslate}>
                  <ButtonSpinner on={busy === 'retranslate'} />
                  Re-translate
                </button>
                <button
                  type="button"
                  className={secondary}
                  disabled={!canAutofix}
                  aria-busy={busy === 'autofix'}
                  title={canRetranslate && !canAutofix ? 'Nothing to fix: no open QC issue' : undefined}
                  onClick={autofix}
                >
                  <ButtonSpinner on={busy === 'autofix'} />
                  Auto-fix
                </button>
                {line.qc_status === 'error' && !edited && (
                  <span className="text-meta text-muted">
                    Fix the QC errors to approve: until then it ships as Japanese
                  </span>
                )}
              </>
            )}
            {busy === 'retranslate' && <span className="text-meta text-muted">Waiting for the draft runner</span>}
            {busy === 'autofix' && <span className="text-meta text-muted">Waiting for the auto-fix runner</span>}
          </div>
        </div>
      </div>
    </Card>
  )
}
