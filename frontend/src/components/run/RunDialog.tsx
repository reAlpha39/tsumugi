import { Check } from 'lucide-react'
import { useEffect, useId, useRef, useState, type ReactNode, type Ref } from 'react'
import { getRunRoutes } from '../../services/api'
import type { AcceptedOptions, RunRoutes, RunScope } from '../../types'
import { FormDialog } from '../common/FormDialog'
import { NoticeBox } from '../common/NoticeBox'
import { ScrollRegion } from '../common/ScrollRegion'
import { WaitBars } from '../common/WaitBars'
import { boxed, keepOpen, OTHER, runRows, scopeOf, tick, untick, type RunRow, type RunRows } from './runRoutes'

const NO_ROWS: RunRows = { ready: [], waiting: [], finished: [], total: 0 }
const CHOICE = 'flex min-h-8 gap-2 max-[720px]:min-h-10'

const linesLabel = (n: number) => `${n.toLocaleString('en-US')} ${n === 1 ? 'line' : 'lines'}`

function runLabel(whole: boolean, ticked: ReadonlySet<number>): string {
  if (whole) return 'Run whole game'
  const routes = [...ticked].filter((key) => key !== OTHER).length
  return routes === 0 ? 'Run' : `Run ${routes} ${routes === 1 ? 'route' : 'routes'}`
}

/** The numbers, read once each time the popup opens. */
function useRunRoutes(slug: string, onAnswer: (answer: RunRoutes) => void) {
  const [answer, setAnswer] = useState<RunRoutes | null>(null)
  const [failed, setFailed] = useState(false)
  const answered = useRef(onAnswer)
  useEffect(() => {
    let current = true
    getRunRoutes(slug).then(
      (read) => {
        if (!current) return
        answered.current(read)
        setAnswer(read)
      },
      () => current && setFailed(true),
    )
    return () => {
      current = false
    }
  }, [slug])
  return { answer, failed }
}

interface ChoiceProps {
  label: string
  checked: boolean
  onChange: (checked: boolean) => void
  disabled?: boolean
  inputRef?: Ref<HTMLInputElement>
  /** Under the name, and read out with the box. */
  note?: string
  /** At the right end of the row, outside the box's name, and read out after the note. */
  figure?: ReactNode
}

/** A checkbox whose whole row is its target. */
function Choice({ label, checked, onChange, disabled, inputRef, note, figure }: ChoiceProps) {
  const id = useId()
  const description = [note && `${id}-note`, figure && `${id}-figure`].filter(Boolean).join(' ')
  return (
    <label className={`${CHOICE} ${note ? 'items-start py-1.5' : 'items-center'} ${disabled ? 'opacity-50' : ''}`}>
      <input
        ref={inputRef}
        type="checkbox"
        className={`shrink-0 accent-indigo-solid ${note ? 'mt-1' : ''}`}
        checked={checked}
        disabled={disabled}
        aria-labelledby={`${id}-name`}
        aria-describedby={description || undefined}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span className="min-w-0 flex-1 wrap-anywhere">
        <span id={`${id}-name`}>{label}</span>
        {note && <span id={`${id}-note`} className="block text-meta text-muted">{note}</span>}
      </span>
      {figure && <span id={`${id}-figure`} className="shrink-0 text-muted tabular-nums">{figure}</span>}
    </label>
  )
}

function Group({ title, rows, children }: { title: string; rows: RunRow[]; children: (row: RunRow) => ReactNode }) {
  if (rows.length === 0) return null
  return (
    <section>
      <h3 className="text-meta font-semibold text-muted">{title}</h3>
      <ul>{rows.map((row) => <li key={row.key} aria-label={row.name}>{children(row)}</li>)}</ul>
    </section>
  )
}

interface RouteListProps {
  rows: RunRows
  ticked: ReadonlySet<number>
  onTick: (key: number, checked: boolean) => void
  disabled: boolean
}

function RouteList({ rows, ticked, onTick, disabled }: RouteListProps) {
  const choice = (row: RunRow) => (
    <Choice
      label={row.name}
      disabled={disabled}
      checked={ticked.has(row.key)}
      onChange={(checked) => onTick(row.key, checked)}
      note={row.needs.length > 0 ? `Needs ${row.needs.map((need) => need.name).join(', ')}` : undefined}
      figure={
        <>
          {row.lines.toLocaleString('en-US')}{' '}
          <span className="sr-only">{row.lines === 1 ? 'line' : 'lines'}</span>
        </>
      }
    />
  )
  return (
    <ScrollRegion label="Routes" className="-mx-5 flex flex-col gap-3 px-5">
      <Group title="Ready to run" rows={rows.ready}>{choice}</Group>
      <Group title="Needs another route first" rows={rows.waiting}>{choice}</Group>
      <Group title="Finished" rows={rows.finished}>
        {(row) => (
          <span className={`${CHOICE} items-center`}>
            <Check size={14} aria-hidden="true" className="shrink-0 text-moss" />
            <span className="min-w-0 flex-1 wrap-anywhere">{row.name}</span>
          </span>
        )}
      </Group>
    </ScrollRegion>
  )
}

export interface RunDialogProps {
  slug: string
  reviewReady: boolean
  fluencyReady: boolean
  /** A start is under way. */
  busy: boolean
  onRun: (scope: RunScope, options: AcceptedOptions) => unknown
  onClose: () => void
}

/** What Run pipeline opens: the whole game or some routes, and the accepted-line options. */
export function RunDialog({ slug, reviewReady, fluencyReady, busy, onRun, onClose }: RunDialogProps) {
  const [whole, setWhole] = useState(false)
  const [ticked, setTicked] = useState<ReadonlySet<number>>(new Set())
  const [review, setReview] = useState(false)
  const [polish, setPolish] = useState(false)
  const wholeRef = useRef<HTMLInputElement>(null)
  const { answer, failed } = useRunRoutes(slug, (read) => {
    if (read.routes.length === 0) setWhole(true)
  })
  // An option goes off with its runner, so it is not on again when the runner comes back.
  if (review && !reviewReady) setReview(false)
  if (polish && !fluencyReady) setPolish(false)

  // Until the numbers are in, both options can be ticked; then only one that adds a line counts.
  const hasReview = !answer || answer.scripts.some((script) => script.review > 0)
  const hasPolish = !answer || answer.scripts.some((script) => script.polish > 0)
  const options = { review: review && reviewReady && hasReview, polish: polish && fluencyReady && hasPolish }
  const counted = answer ? runRows(answer, options) : NO_ROWS
  const rows = answer && answer.routes.length > 0 ? counted : { ...NO_ROWS, total: counted.total }
  const boxes = boxed(rows)
  if (answer) {
    const open = keepOpen(rows, ticked)
    if (open.size < ticked.size) setTicked(open)
  }
  // Ticking every box shows as the whole game but is not stored: only a press keeps it when an option adds a box.
  const isWhole = whole || (boxes.length > 0 && boxes.every((row) => ticked.has(row.key)))
  const shown = whole ? new Set(boxes.map((row) => row.key)) : ticked

  const tickRow = (key: number, checked: boolean) => {
    setTicked(checked ? tick(rows, shown, key) : untick(rows, shown, key))
    if (!checked) setWhole(false)
  }
  const tickWhole = (checked: boolean) => {
    setWhole(checked)
    if (!checked) setTicked(new Set())
  }
  const lines = isWhole ? rows.total : boxes.reduce((sum, row) => sum + (ticked.has(row.key) ? row.lines : 0), 0)

  const listed = rows.ready.length + rows.waiting.length + rows.finished.length > 0

  return (
    <FormDialog
      narrow
      heading="Run pipeline"
      dirty={false}
      busy={busy}
      saveLabel={runLabel(isWhole, shown)}
      saveDisabled={!isWhole && ticked.size === 0}
      onSave={() =>
        onRun(answer ? scopeOf(answer, ticked, isWhole) : {}, {
          review_accepted: options.review,
          fluency_accepted: options.polish,
        })
      }
      onClose={onClose}
      initialFocus={wholeRef}
      footerStart={answer && <span className="text-muted tabular-nums">{linesLabel(lines)}</span>}
      strip={
        (reviewReady || fluencyReady) && (
          <div className="flex flex-wrap gap-x-5">
            {reviewReady && <Choice label="Review accepted lines" checked={options.review} disabled={busy || !hasReview} onChange={setReview} />}
            {fluencyReady && <Choice label="Polish accepted lines" checked={options.polish} disabled={busy || !hasPolish} onChange={setPolish} />}
          </div>
        )
      }
    >
      {/* No rule when nothing comes under it: a project without routes. */}
      <div className={`font-semibold ${!answer || listed ? 'border-b border-rule pb-2' : ''}`}>
        <Choice label="Whole game" inputRef={wholeRef} checked={isWhole} disabled={busy} onChange={tickWhole} figure={answer && linesLabel(counted.total)} />
      </div>
      {failed && <NoticeBox tone="error">Could not count the lines.</NoticeBox>}
      {!answer && !failed && <WaitBars rows={4} />}
      {listed && <RouteList rows={rows} ticked={shown} onTick={tickRow} disabled={busy} />}
    </FormDialog>
  )
}
