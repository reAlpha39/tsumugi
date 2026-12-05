import { ChevronDown, ChevronLeft, ChevronRight, X } from 'lucide-react'
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { Link } from 'react-router'
import { ApiError, approveLine, editLine, previewLine, retranslateLine } from '../../services/api'
import type { LineOut, LineStatus, Preview } from '../../types'
import { Card } from '../common/Card'
import { MaskedText } from '../common/MaskedText'
import { Pill, type PillTone } from '../common/Pill'
import { primaryButton, secondaryButton } from '../common/buttons'
import type { AutofixNote } from './autofixMessage'
import { LineHistory } from './LineHistory'
import { MessageWindow } from './MessageWindow'
import { ProblemBars } from './ProblemBars'
import { isAgentChange, isEditable } from './scriptsModel'

const PREVIEW_DELAY_MS = 250

/** An approve the card refused itself: its message is shown as it is. */
class HeldBack extends Error {}
const REPLACES_TEXT = 'Save or discard your edit first: this replaces the text'
const HAS_ERRORS = 'Fix the QC errors first: an approved line with errors ships as the Japanese'

const STATUS: Record<LineStatus, { label: string; tone: PillTone }> = {
  untranslated: { label: 'Untranslated', tone: 'neutral' },
  drafted: { label: 'Drafted', tone: 'indigo' },
  accepted: { label: 'Accepted', tone: 'indigo' },
  reviewed: { label: 'Edited', tone: 'indigo' },
  approved: { label: 'Approved', tone: 'moss' },
  orphaned: { label: 'Orphaned', tone: 'neutral' },
}

export interface LineCardProps {
  slug: string
  line: LineOut
  /** The unsaved English for this line, or null when the box shows the saved text. */
  draft: string | null
  searching: boolean
  /** The phone's back link (the close button's job there): the scene path, or Search results. */
  backLabel?: string
  onDraft: (text: string | null) => void
  onClose: () => void
  onSaved: (line: LineOut) => void
  onApproveNext: (line: LineOut) => void
  onAutofix: (line: LineOut) => void
  autofixPending: boolean
  autofixNote: AutofixNote | null
  onOpenInScene: () => void
  focusEditor: boolean
}

function Block({ label, aside, htmlFor, children }: { label: string; aside: ReactNode; htmlFor?: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-2">
      <div className="flex items-baseline justify-between gap-2 text-meta text-muted">
        {htmlFor ? <label htmlFor={htmlFor} className="font-medium text-ink">{label}</label> : <span className="font-medium text-ink">{label}</span>}
        <span className="min-w-0 truncate">{aside}</span>
      </div>
      {children}
    </section>
  )
}

/** The game window for the text in the box: the saved preview, or the server's answer for the edit being typed. */
function useLivePreview(slug: string, line: LineOut, text: string, dirty: boolean): Preview {
  const [live, setLive] = useState<{ id: number; preview: Preview } | null>(null)
  useEffect(() => {
    if (!dirty) return
    let current = true
    const timer = setTimeout(() => {
      previewLine(slug, line.id, text).then(
        (preview) => { if (current) setLive({ id: line.id, preview }) },
        () => {}, // the last answer stays on screen; Save reports a real problem
      )
    }, PREVIEW_DELAY_MS)
    return () => {
      current = false
      clearTimeout(timer)
    }
  }, [slug, line.id, text, dirty])
  return dirty && live?.id === line.id ? live.preview : line.preview
}

/** The open line: game window, Japanese, the English editor, problems and history, with its actions. */
export function LineCard({
  slug, line, draft, searching, backLabel, onDraft, onClose, onSaved, onApproveNext, onAutofix, autofixPending, autofixNote, onOpenInScene, focusEditor,
}: LineCardProps) {
  const saved = line.translation ?? ''
  const text = draft ?? saved
  const dirty = draft !== null && draft !== saved
  const blank = !text.trim()
  const editable = isEditable(line)
  const doneAlready = line.status === 'approved' && !dirty
  const hasErrors = line.qc_status === 'error' && !dirty // an edit may fix them; the saved result decides
  const preview = useLivePreview(slug, line, text, dirty)
  const editor = useRef<HTMLTextAreaElement>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<{ id: number; text: string } | null>(null)
  // The count of the line before stays (dimmed) until this line's history arrives.
  const [history, setHistory] = useState({ id: line.id, open: isAgentChange(line.last_stage), count: null as number | null, countId: null as number | null })
  if (history.id !== line.id) setHistory({ ...history, id: line.id, open: isAgentChange(line.last_stage) })

  useEffect(() => {
    if (focusEditor) editor.current?.focus()
  }, [line.id, focusEditor])

  async function act(failure: string, call: () => Promise<LineOut>): Promise<LineOut | null> {
    if (busy) return null
    setBusy(true)
    setError(null)
    try {
      const updated = await call()
      onSaved(updated)
      return updated
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : undefined
      const text = err instanceof HeldBack ? err.message : detail ? `${failure} ${detail}` : failure
      setError({ id: line.id, text })
      return null
    } finally {
      setBusy(false)
    }
  }

  const save = () =>
    act('Could not save the line.', async () => {
      const updated = await editLine(slug, line.id, text)
      onDraft(null)
      return updated
    })

  /** Saves an edit first; a line that still has QC errors is not approved, since it would ship as the Japanese. */
  const approve = () =>
    act('Could not approve the line.', async () => {
      let current = line
      if (dirty) {
        current = await editLine(slug, line.id, text)
        onSaved(current) // the edit is saved even if the approve then fails
        onDraft(null)
      }
      if (current.qc_status === 'error') {
        const issues = current.qc_issues.map((issue) => issue.message).join('; ')
        throw new HeldBack(`Line ${current.ordinal} still has QC errors, so it was not approved: ${issues}`)
      }
      return approveLine(slug, line.id)
    })

  const discard = () => act('Could not discard the translation.', () => editLine(slug, line.id, ''))

  const retranslate = () => act('Could not re-translate the line.', () => retranslateLine(slug, line.id))

  async function approveAndNext() {
    if (doneAlready) return onApproveNext(line)
    if (blank || hasErrors) return
    const updated = await approve()
    if (updated) onApproveNext(updated)
  }

  function onKeyDown(e: KeyboardEvent<HTMLElement>) {
    if (e.key === 'Escape' && !e.nativeEvent.isComposing) { // an Esc that cancels IME input is not a close
      e.preventDefault()
      onClose()
    }
  }

  const status = STATUS[line.status]
  const nameBox = line.speaker_raw
    ? line.speaker_en
      ? `Name box: ${line.speaker_en}`
      : <span className="text-ochre-ink">No English name</span>
    : 'Narration'
  const rows = preview.lines.length
  const shownError = error?.id === line.id ? error.text : null

  return (
    <Card as="aside" aria-label={`Line ${line.ordinal}`} onKeyDown={onKeyDown} className="flex min-h-0 min-w-0 flex-col overflow-hidden">
      <header className="flex items-start justify-between gap-2 border-b border-rule px-5 py-[18px] max-[720px]:px-4">
        <div className="flex min-w-0 flex-col gap-0.5">
          {backLabel && (
            <button type="button" aria-label={`Back to ${backLabel}`} onClick={onClose} className="mb-1 hidden min-w-0 items-center gap-1 self-start text-meta text-indigo max-[720px]:inline-flex">
              <ChevronLeft size={14} aria-hidden="true" className="shrink-0" /><span className="truncate">{backLabel}</span>
            </button>
          )}
          <div className="flex items-center gap-2">
            <h2 className="text-pane font-semibold">Line {line.ordinal}</h2>
            <Pill tone={status.tone}>{status.label}</Pill>
          </div>
          <p className="truncate text-meta text-muted" title={line.file_path}>
            {line.file_path}, #{line.id}
            {searching && (
              <>
                {' '}
                <button type="button" onClick={onOpenInScene} className="text-indigo hover:underline">Open in scene</button>
              </>
            )}
          </p>
        </div>
        <button type="button" aria-label="Close line (Esc)" title="Close (Esc)" onClick={onClose} className="rounded-control p-1 text-muted hover:text-ink max-[720px]:hidden">
          <X aria-hidden="true" className="size-4" />
        </button>
      </header>

      <div className="flex min-h-0 flex-1 flex-col gap-[22px] overflow-y-auto px-5 pb-6 pt-5 max-[720px]:px-4">
        <Block label="Game window" aside={`${preview.chars_per_line} characters, ${preview.lines_per_box} rows`}>
          {rows === 0 ? (
            <p className="text-body text-muted">Shows the line as the game will draw it once there is English.</p>
          ) : (
            <div>
              <MessageWindow speaker={line.speaker_en ?? line.speaker_raw} preview={preview} showFit={false} />
              <p className={`mt-1.5 text-meta ${preview.fits ? 'text-muted' : 'text-crimson'}`}>
                {preview.fits
                  ? `Fits the game window: ${rows} of ${preview.lines_per_box} rows`
                  : `Too long for the game window: ${rows} rows, it holds ${preview.lines_per_box}`}
              </p>
            </div>
          )}
        </Block>

        <Block label="Japanese" aside={line.speaker_raw || 'Narration'}>
          <p lang="ja" className="whitespace-pre-wrap text-jp"><MaskedText text={line.source} /></p>
        </Block>

        <Block label="English" aside={nameBox} htmlFor={`line-${line.id}-english`}>
          <ProblemBars
            slug={slug}
            line={line}
            disabled={dirty || autofixPending}
            disabledReason={dirty ? REPLACES_TEXT : 'Waiting for the auto-fix runner'}
            onAutofix={() => onAutofix(line)}
            onChanged={onSaved}
          />
          {autofixPending && <p className="text-meta text-muted">Waiting for the auto-fix runner</p>}
          {autofixNote?.kind === 'kept' && <p role="status" className="text-body text-muted">{autofixNote.text}</p>}
          {autofixNote?.kind === 'failed' && <p role="alert" className="text-body text-crimson">{autofixNote.text}</p>}
          {line.speaker_raw && !line.speaker_en && (
            <p className="text-meta text-ochre-ink">
              The game will show {line.speaker_raw} in the name box.{' '}
              {line.speaker_raw.trim() && (
                <Link to={`/p/${slug}/reference?${new URLSearchParams({ tab: 'characters', item: `t${line.speaker_raw.trim()}` })}`} className="text-indigo hover:underline">Name this speaker in Characters</Link>
              )}
            </p>
          )}
          <textarea
            id={`line-${line.id}-english`}
            ref={editor}
            value={text}
            readOnly={!editable}
            placeholder="Type the English for this line"
            onChange={(e) => onDraft(e.target.value === saved ? null : e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && e.ctrlKey && editable && !e.nativeEvent.isComposing) {
                e.preventDefault()
                void approveAndNext()
              }
            }}
            className="min-h-[92px] w-full resize-y rounded-control border border-rule bg-input px-2.5 py-2 text-body hover:border-indigo-line focus-visible:border-indigo focus-visible:outline-none read-only:bg-paper"
          />
          {dirty && (
            <p className="-mt-0.5 text-meta text-ochre-ink">
              Unsaved edit, kept if you open another line.{' '}
              <button type="button" onClick={() => onDraft(null)} className="text-indigo hover:underline">Discard edit</button>
            </p>
          )}
          {line.status === 'orphaned' && line.translation !== null && (
            <button type="button" className={`${secondaryButton} self-start`} disabled={busy} onClick={() => void discard()}>
              Discard translation
            </button>
          )}
          {shownError && <p role="alert" className="text-body text-crimson">{shownError}</p>}
        </Block>

        <details
          open={history.open}
          onToggle={(e) => {
            const open = e.currentTarget.open
            setHistory((prev) => (prev.open === open ? prev : { ...prev, open }))
          }}
          className="group flex flex-col gap-2"
        >
          <summary className="flex cursor-pointer list-none items-center gap-2 rounded-control text-body font-semibold [&::-webkit-details-marker]:hidden">
            <span className="mr-auto">History</span>
            {history.count !== null && (
              <span className={`text-meta font-normal text-muted ${history.countId === line.id ? '' : 'opacity-55'}`}>{history.count === 1 ? '1 entry' : `${history.count} entries`}</span>
            )}
            {history.open
              ? <ChevronDown size={14} strokeWidth={1.75} aria-hidden="true" className="shrink-0 text-muted" />
              : <ChevronRight size={14} strokeWidth={1.75} aria-hidden="true" className="shrink-0 text-muted" />}
          </summary>
          <div className="mt-2">
            <LineHistory
              slug={slug}
              lineId={line.id}
              refresh={line}
              onCount={(count) => setHistory((prev) => (prev.id === line.id ? { ...prev, count, countId: line.id } : prev))}
            />
          </div>
        </details>
      </div>

      {editable && (
        <footer className="flex items-center gap-2 border-t border-rule px-5 py-4 max-[720px]:px-4 max-[720px]:*:h-9 max-[720px]:*:flex-1">
          <button
            type="button"
            className={primaryButton}
            disabled={blank || doneAlready || hasErrors || busy}
            title={blank ? 'Type the English first' : hasErrors ? HAS_ERRORS : doneAlready ? 'Already approved. Edit the text to approve a new version.' : 'Ctrl+Enter: approve and open the next line'}
            onClick={() => void approve()}
          >
            {doneAlready ? 'Approved' : 'Approve'}
          </button>
          <button type="button" className={secondaryButton} disabled={!dirty || blank || busy} onClick={() => void save()}>
            Save
          </button>
          <button
            type="button"
            className={`${secondaryButton} ml-auto`}
            disabled={dirty || busy}
            title={dirty ? REPLACES_TEXT : 'Alt+R'}
            onClick={() => void retranslate()}
          >
            {line.status === 'untranslated' ? 'Translate' : 'Re-translate'}
          </button>
        </footer>
      )}
    </Card>
  )
}
