import { useEffect, useState, type ReactNode } from 'react'
import { ApiError, approveLine, editLine, getLineDetail, retranslateLine } from '../../services/api'
import type { AiResponseOut, LineContext, LineDetail, LineOut } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { MaskedText } from '../common/MaskedText'
import { MessageWindow } from '../lines/MessageWindow'
import { stageOf } from '../run/stages'

const RELATIVE = new Intl.RelativeTimeFormat('en', { numeric: 'always' })
const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ['day', 86_400],
  ['hour', 3_600],
  ['minute', 60],
]

function relativeTime(iso: string): string {
  const seconds = Math.round((new Date(iso).getTime() - Date.now()) / 1000)
  for (const [unit, size] of UNITS) {
    if (Math.abs(seconds) >= size) return RELATIVE.format(Math.round(seconds / size), unit)
  }
  return 'just now'
}

function ContextLine({ line, current = false }: { line: LineContext; current?: boolean }) {
  return (
    <div className="py-1">
      <p lang="ja" className={`text-jp ${current ? 'font-semibold' : ''}`}>
        {line.speaker_raw && <span className="mr-2 text-meta font-normal text-muted">{line.speaker_raw}</span>}
        <MaskedText text={line.source} />
      </p>
      {line.translation && (
        <p className="text-body text-muted">
          <MaskedText text={line.translation} />
        </p>
      )}
    </div>
  )
}

function Note({ response }: { response: AiResponseOut }) {
  const stage = stageOf(response.stage)
  return (
    <div className={`border-l-2 pl-3 ${stage.bar}`}>
      <p>{response.note}</p>
      <p className="text-meta text-muted">{`${stage.label}, ${response.author}, ${relativeTime(response.created_at)}`}</p>
    </div>
  )
}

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
  const { line, before, after, responses, reasons } = data
  const orphaned = line.status === 'orphaned'
  const notes = responses.filter((response) => response.note)
  const where = [line.file_path, orphaned ? null : `line ${line.ordinal}`, line.line_type].filter(Boolean).join(', ')

  return (
    <section aria-label="Line detail" className="flex flex-col gap-6 p-6">
      <div className="flex items-baseline justify-between gap-4">
        <p className="text-meta text-muted">{where}</p>
        <p className="shrink-0 text-meta text-muted">J / K next, previous</p>
      </div>

      <div>
        {before.map((other) => (
          <ContextLine key={other.id} line={other} />
        ))}
        <ContextLine current line={line} />
        {after.map((other) => (
          <ContextLine key={other.id} line={other} />
        ))}
      </div>

      {!orphaned && <MessageWindow speaker={line.speaker_raw} preview={line.preview} />}

      <div>
        <Heading>Why it&apos;s here</Heading>
        <ul className="flex flex-col gap-1">
          {reasons.map((reason, i) => (
            <li key={i}>
              {reason.label}: <MaskedText text={reason.message} />
            </li>
          ))}
        </ul>
        {notes.length > 0 && (
          <div className="mt-3 flex flex-col gap-3">
            {notes.map((response, i) => (
              <Note key={i} response={response} />
            ))}
          </div>
        )}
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
            <button type="button" className={primary} disabled={busy !== null || !draft.trim()} onClick={() => save(draft)}>
              Save
            </button>
            <button type="button" className={secondary} disabled={busy !== null} onClick={() => setEditing(false)}>
              Cancel
            </button>
          </div>
        </div>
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
                <span className="text-meta text-muted">Fix the QC errors to approve: until then it ships as Japanese</span>
              )}
            </>
          )}
          {busy === 'retranslate' && <span className="text-meta text-muted">Waiting for the draft runner</span>}
        </div>
      )}

      {error && (
        <p role="alert" className="text-body text-crimson">
          {error}
        </p>
      )}
    </section>
  )
}
