import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { ApiError, approveLine, autofixLine, editLine, getLineDetail, getLineHistory, retranslateLine } from '../../services/api'
import { dropRead, historyKey, primeRead } from '../../services/primedReads'
import type { LineDetail, LineOut, NeedsTerm } from '../../types'
import { dialogOpen } from '../common/dialogOpen'
import { ButtonSpinner } from '../common/ButtonSpinner'
import { NoticeBox } from '../common/NoticeBox'
import { primaryButton, secondaryButton } from '../common/buttons'
import { Card } from '../common/Card'
import { MaskedText } from '../common/MaskedText'
import { Pill } from '../common/Pill'
import { ScrollRegion } from '../common/ScrollRegion'
import { autofixKeptMessage } from '../lines/autofixMessage'
import { LineHistory } from '../lines/LineHistory'
import { MessageWindow } from '../lines/MessageWindow'
import { QcIssueActions } from '../lines/QcIssueActions'
import { UnsavedEdit } from '../lines/UnsavedEdit'
import { useLivePreview } from '../lines/useLivePreview'
import { ContextGrid } from './ContextGrid'
import { REASON_BAR, reasonTone } from './reasons'
import { showError, showInfo, showSuccess, showWarning } from '../common/toast'

const primary = primaryButton
const secondary = secondaryButton

const HELD = 'Approve or discard your edit first'

const issues = (line: LineOut) => line.qc_issues.map((issue) => issue.message).join('; ')

/** The glossary QC message carries its own "Glossary: " (Scripts and Auto-fix show it bare), so the bar drops it after the label. */
const withoutLabel = (message: string, label: string) =>
  message.startsWith(`${label}: `) ? message.slice(label.length + 2) : message

function Heading({ children }: { children: ReactNode }) {
  return <h3 className="mb-2 text-pane font-semibold">{children}</h3>
}

/** From a glossary reason to the entry that decides it; nothing when that entry is gone. */
function EntryLink({ slug, reason, terms }: { slug: string; reason: LineDetail['reasons'][number]; terms: NeedsTerm[] }) {
  const entry = reason.rule === 'GLOSSARY_CONSISTENCY' ? terms.find((t) => t.term === reason.key) : undefined
  if (!entry?.entry_id) return null
  // The Glossary tab leaves out a person's name; Characters opens it, under the character it belongs to.
  const [label, tab] = entry.category === 'person' ? ['Open in Characters', 'tab=characters&'] : ['Open in Glossary', 'tab=glossary&']
  return (
    <Link to={`/p/${slug}/reference?${tab}item=e${entry.entry_id}`} aria-label={`${label}: ${reason.key}`} className="text-meta text-indigo hover:underline">
      {label}
    </Link>
  )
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
  /** The queue's glossary terms, for the link from a glossary reason to its entry. */
  terms?: NeedsTerm[]
}

/** One queue line in full: context, the message window, why it is here, and what to do about it. */
export function NeedsDetail({ slug, lineId, onDone, onRetranslated, draft, onDraft, terms = [] }: NeedsDetailProps) {
  // The last detail that arrived stays on screen, inert, while the next line loads; `ready` says it is the asked-for line.
  const [loaded, setLoaded] = useState<{ slug: string; detail: LineDetail } | null>(null)
  const [loadFailed, setLoadFailed] = useState(false)
  const [reads, setReads] = useState(0)
  const [busyOn, setBusyOn] = useState<{ scope: string; name: string } | null>(null)
  const [qcCalls, setQcCalls] = useState(0) // Fix and Dismiss calls in flight, which hold Approve and Re-translate too
  const busyRef = useRef<{ scope: string; name: string } | null>(null)
  const bodyRef = useRef<HTMLDivElement>(null)
  const pressed = useRef<{ button: HTMLButtonElement; lineId: number | undefined } | null>(null) // the focused button, and its line
  const textareaId = useId()

  // A failed read of the previous line does not belong to the next one.
  const scope = `${slug}:${lineId}`
  const [seenScope, setSeenScope] = useState(scope)
  if (seenScope !== scope) {
    setSeenScope(scope)
    setLoadFailed(false)
  }
  const busy = busyOn?.scope === scope ? busyOn.name : null
  const data = loaded?.detail ?? null
  const ready = loaded !== null && loaded.slug === slug && loaded.detail.line.id === lineId

  useEffect(() => {
    let current = true
    getLineDetail(slug, lineId).then(
      (next) => {
        if (!current) return
        setLoaded({ slug, detail: next })
        setLoadFailed(false)
      },
      () => current && setLoadFailed(true),
    )
    return () => {
      current = false
    }
  }, [slug, lineId, reads])

  // History is read with the detail, not after it: LineHistory takes this read when the detail has arrived.
  useEffect(() => {
    const key = historyKey(slug, lineId)
    primeRead(key, () => getLineHistory(slug, lineId))
    return () => dropRead(key)
  }, [slug, lineId])

  async function act(name: string, failure: string, run: () => Promise<void>) {
    if (busyRef.current?.scope === scope) return
    const mine = { scope, name }
    busyRef.current = mine
    setBusyOn(mine)
    try {
      await run()
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : undefined
      showError(detail ? `${failure} ${detail}` : failure)
    } finally {
      if (busyRef.current === mine) busyRef.current = null
      setBusyOn((prev) => (prev === mine ? null : prev))
    }
  }

  const savedText = data?.line.translation ?? ''
  const shownText = ready ? (draft ?? savedText) : savedText
  const edited = ready && draft !== null && draft !== savedText
  const orphaned = data?.line.status === 'orphaned'
  const working = busy !== null || qcCalls > 0
  const preview = useLivePreview(slug, data?.line ?? null, shownText, edited)
  const canApprove =
    ready &&
    !orphaned &&
    !working &&
    shownText.trim().length > 0 &&
    !(data?.line.qc_status === 'error' && !edited)
  // An unsaved edit holds every action that would replace the text; the buttons and their keys both read this.
  const canRetranslate = ready && !orphaned && !working && !edited
  const canAutofix = canRetranslate && data?.line.qc_status !== 'clean'

  const approveAndNext = () =>
    act('approve', 'Could not approve the line.', async () => {
      if (edited) {
        const saved = await editLine(slug, lineId, shownText)
        // Saved now, so it is no longer an unsaved edit, whatever the approval answers.
        setLoaded((prev) => (prev?.slug === slug && prev.detail.line.id === lineId ? { ...prev, detail: { ...prev.detail, line: saved } } : prev))
        onDraft(null)
        if (saved.qc_status === 'error') {
          setReads((n) => n + 1)
          showWarning(`Line ${saved.ordinal} is saved, but QC still finds errors, so it ships as the original Japanese until fixed: ${issues(saved)}`)
          return
        }
      }
      await approveLine(slug, lineId)
      showSuccess('Line approved.')
      onDone(lineId)
    })

  const retranslate = () =>
    act('retranslate', `Could not re-translate line ${data?.line.ordinal}.`, async () => {
      const updated = await retranslateLine(slug, lineId)
      showSuccess(`Line ${updated.ordinal} re-translated.`)
      setReads((n) => n + 1)
      onRetranslated?.()
    })

  const autofix = () =>
    act('autofix', `Could not auto-fix line ${data?.line.ordinal}.`, async () => {
      const res = await autofixLine(slug, lineId)
      setReads((n) => n + 1) // a kept line too: the backend noted it as flagged, and History shows it
      if (res.outcome === 'kept') {
        showInfo(autofixKeptMessage(res.line, res.note))
      } else {
        showSuccess(`Line ${res.line.ordinal} fixed.`)
        onRetranslated?.()
      }
    })

  const discard = () =>
    act('discard', 'Could not discard the translation.', async () => {
      await editLine(slug, lineId, '')
      showSuccess('Translation discarded.')
      onDraft(null)
      onDone(lineId)
    })

  const latestRef = useRef({
    scope,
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
      scope,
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
      if (!latest.data || dialogOpen()) return
      const idle = () => busyRef.current?.scope !== latest.scope

      if (e.ctrlKey && e.code === 'Enter') {
        e.preventDefault()
        if (latest.canApprove && idle()) {
          latest.approveAndNext()
        }
      } else if (e.altKey && e.code === 'KeyR') {
        e.preventDefault()
        if (latest.canRetranslate && idle()) {
          latest.retranslate()
        }
      } else if (e.altKey && e.code === 'KeyQ') {
        e.preventDefault()
        // a held key repeats keydown; each one would start a paid call as soon as the last ends
        if (!e.repeat && latest.canAutofix && idle()) {
          latest.autofix()
        }
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const shownId = data?.line.id
  useEffect(() => {
    if (bodyRef.current) bodyRef.current.scrollTop = 0
  }, [shownId])

  // Every button is off while a call or the next line is out, and a button that goes off drops the keyboard to the top of
  // the page. The same line gives the button back; another line starts at its text, so a held Enter cannot approve it too.
  useEffect(() => {
    const last = pressed.current
    if (!last || !ready || working) return
    const sameLine = last.lineId === shownId
    if (document.activeElement !== document.body && (sameLine || document.activeElement !== last.button)) return
    const target = sameLine && last.button.isConnected && !last.button.disabled ? last.button : bodyRef.current
    target?.focus({ preventScroll: true })
  }, [ready, working, data, shownId])

  if (loadFailed && !ready) return <div className="p-6"><NoticeBox tone="error">Could not load the line.</NoticeBox></div>
  if (!loaded) return null
  const { line, before, after, reasons } = loaded.detail
  const title = orphaned ? line.file_path : `${line.file_path}, line ${line.ordinal}`
  const lineTypeCap = line.line_type.charAt(0).toUpperCase() + line.line_type.slice(1)
  const subtitle = line.speaker_raw ? `${lineTypeCap}, ${line.speaker_raw}` : lineTypeCap
  const firstReason = reasons[0]

  return (
    <Card
      as="section"
      aria-label="Line detail"
      aria-busy={!ready}
      className={`flex min-h-0 flex-col overflow-hidden${ready ? '' : ' opacity-60'}`}
      onFocus={(e) => { pressed.current = e.target instanceof HTMLButtonElement ? { button: e.target, lineId: shownId } : null }}
      onBlur={(e) => {
        const wentOff = e.target instanceof HTMLButtonElement && e.target.disabled // else the person moved on
        if (!wentOff) pressed.current = null
      }}
      onKeyDown={(e) => { if (e.repeat && e.key === 'Enter' && e.target instanceof HTMLButtonElement) e.preventDefault() }} // a held key is one press
    >
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-rule px-5 py-3.5">
        <div className="min-w-0">
          <h2 className="wrap-anywhere text-pane font-semibold">{title}</h2>
          <p className="wrap-anywhere text-meta text-muted">{subtitle}</p>
        </div>
        {firstReason && <Pill tone={reasonTone(firstReason.label)}>{firstReason.label}</Pill>}
      </div>

      <ScrollRegion label="Detail body" innerRef={bodyRef} className="@container flex-1 flex flex-col gap-6 px-5 py-4">
        <div>
          <Heading>Why it&apos;s here</Heading>
          <ul className="flex flex-col gap-1">
            {reasons.map((reason, i) => (
              <li
                key={`${line.id}:${reason.rule ? `${reason.rule}:${reason.key || i}` : `${reason.kind}-${i}`}`}
                className={`flex flex-wrap items-center justify-between gap-2 rounded-r-control border-l-[3px] px-2.5 py-1.5 ${REASON_BAR[reasonTone(reason.label)]}`}
              >
                <div>
                  {reason.label}: <MaskedText text={withoutLabel(reason.message, reason.label)} />
                </div>
                {reason.kind === 'qc' && reason.rule && !orphaned && (
                  <div className="ml-auto flex items-center gap-3">
                    <EntryLink slug={loaded.slug} reason={reason} terms={terms} />
                    <QcIssueActions
                      slug={loaded.slug}
                      lineId={line.id}
                      rule={reason.rule}
                      issueKey={reason.key}
                      message={reason.message}
                      severity={reason.severity ?? 'warning'}
                      fixDisabled={edited || working}
                      dismissDisabled={edited || working}
                      heldTitle={edited ? HELD : undefined}
                      onBusy={(isBusy) => setQcCalls((n) => n + (isBusy ? 1 : -1))}
                      onChanged={() => {
                        setReads((n) => n + 1)
                        onRetranslated?.()
                      }}
                    />
                  </div>
                )}
              </li>
            ))}
          </ul>
        </div>

        <ContextGrid before={before} line={line} after={after} />

        {!orphaned && (
          <div className="grid grid-cols-1 items-start gap-4 @min-[560px]:grid-cols-2">
            {/* Narration has no speaker tag, so the height of the Translation label beside it keeps the two boxes level. */}
            <div className={line.speaker_raw ? '' : '@min-[560px]:pt-5'}>
              <MessageWindow speaker={line.speaker_raw} preview={preview ?? line.preview} size="wide" />
            </div>
            <div>
              <label htmlFor={textareaId} className="mb-1 block text-meta text-muted">
                Translation
              </label>
              <textarea
                id={textareaId}
                rows={4}
                className="w-full rounded-control border border-field bg-input p-2 text-body"
                value={shownText}
                readOnly={!ready || working}
                onChange={(e) => onDraft(e.target.value === savedText ? null : e.target.value)}
              />
              {edited && <UnsavedEdit disabled={working} onDiscard={() => onDraft(null)} />}
            </div>
          </div>
        )}

        <div>
          <Heading>History</Heading>
          <LineHistory slug={loaded.slug} lineId={line.id} refresh={reads} />
        </div>
      </ScrollRegion>

      <div className="flex flex-col gap-2 border-t border-rule bg-surface px-5 py-3">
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
                  title={canApprove ? 'Ctrl+Enter' : undefined}
                  onClick={approveAndNext}
                >
                  <ButtonSpinner on={busy === 'approve'} />
                  Approve and next
                </button>
                <button
                  type="button"
                  className={secondary}
                  disabled={!canRetranslate}
                  aria-busy={busy === 'retranslate'}
                  title={edited ? HELD : canRetranslate ? 'Alt+R' : undefined}
                  onClick={retranslate}
                >
                  <ButtonSpinner on={busy === 'retranslate'} />
                  Re-translate
                </button>
                <button
                  type="button"
                  className={secondary}
                  disabled={!canAutofix}
                  aria-busy={busy === 'autofix'}
                  title={edited ? HELD : canAutofix ? 'Alt+Q' : canRetranslate ? 'Nothing to fix: no open QC issue' : undefined}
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
