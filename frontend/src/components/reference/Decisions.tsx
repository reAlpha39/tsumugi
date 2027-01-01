import { useRef, useState, type JSX, type ReactNode } from 'react'
import { flushSync } from 'react-dom'
import { Link } from 'react-router'
import type { AddedGroup } from '../../types'
import { Card } from '../common/Card'
import { FilterChips } from '../common/FilterChips'
import { NoticeBox } from '../common/NoticeBox'
import { ScrollRegion } from '../common/ScrollRegion'
import { WaitBars } from '../common/WaitBars'
import { formatStarted } from '../logs/format'
import { JaName } from './JaName'
import { REFERENCE_PAGES } from './referencePages'
import { referencePath } from './referenceUrl'
import { RefPill } from './RefPill'
import type { WaitingPage, WaitingRow } from './waitingRows'

/** One page's part of what waits. rows: null until they are read. */
export interface WaitingPart { page: WaitingPage; count: number; rows: WaitingRow[] | null; hasFailed: boolean }

type Filter = 'all' | WaitingPage
type Row = Omit<WaitingRow, 'id'> & { key: string; page: WaitingPage }

/** A group shows this many rows until it is asked for all. */
const FIRST_ROWS = 50

const FILTERS = [{ key: 'all', label: 'All' }, ...REFERENCE_PAGES.filter(({ key }) => key !== 'routes')]

// Shares of the width, not `auto`: a long name would take all of it. Each row is its own grid, so the pill's column is fixed.
const GRID = 'grid items-baseline gap-x-5 px-4 max-[720px]:gap-x-3'
const WITH_PILL = `${GRID} grid-cols-[minmax(90px,1fr)_minmax(0,1.2fr)_minmax(0,2.6fr)_104px] max-[720px]:grid-cols-[minmax(90px,32%)_minmax(0,1fr)_auto]`
const NO_PILL = `${GRID} grid-cols-[minmax(90px,1fr)_minmax(0,1.2fr)_minmax(0,3fr)] max-[720px]:grid-cols-[minmax(90px,32%)_minmax(0,1fr)]`

/** The Audit filter takes the audits' groups whole; the others take the rows that open their page. */
function addedRows(group: AddedGroup, filter: Filter): Row[] {
  const rows = filter === 'audit'
    ? (group.kind === 'audit' ? group.rows : [])
    : group.rows.filter((row) => filter === 'all' || row.page === filter)
  return rows.map(({ id, ...row }) => ({ ...row, key: String(id), pill: null }))
}

function addedHeading({ kind, started_at }: AddedGroup): string {
  const time = formatStarted(started_at).replace(/^Today/, 'today')
  return kind === 'audit' ? `Added by the term audit ${time}` : `Added ${time}`
}

const failure = <NoticeBox tone="error" className="mx-4 my-2">Could not load.</NoticeBox>
const bars = <WaitBars rows={4} className="p-4" />

function DecisionRow({ slug, row, columns }: { slug: string; row: Row; columns: string }): JSX.Element {
  // The spaces between the cells keep them apart in the link's name.
  return (
    <li>
      <Link
        to={referencePath(slug, row.page, row.item)}
        data-layout-multiline
        className={`${columns} py-2 text-body text-ink hover:bg-indigo-tint focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-indigo`}
      >
        <span className="font-medium wrap-anywhere">{row.japanese && <JaName text={row.japanese} />}</span>{' '}
        <span className="wrap-anywhere">{row.english}</span>{' '}
        <span className="line-clamp-2 wrap-anywhere text-muted max-[720px]:col-span-full max-[720px]:row-start-2" title={row.why}>{row.why}</span>{' '}
        {row.pill && <span className="flex justify-end"><RefPill label={row.pill.label} tone={row.pill.tone} /></span>}
      </Link>
    </li>
  )
}

function Group({ slug, heading, tone, rows, columns, isWhole, onShowAll, notice, footer }: {
  slug: string
  heading: string
  tone: string
  rows: Row[]
  columns: string
  isWhole: boolean
  onShowAll: () => void
  notice?: ReactNode
  footer?: ReactNode
}): JSX.Element {
  const list = useRef<HTMLUListElement>(null)
  // The button goes with its press, so the focus moves on to the first row it adds.
  const showRest = () => {
    flushSync(onShowAll)
    list.current?.children[FIRST_ROWS]?.querySelector('a')?.focus()
  }
  return (
    <section>
      <h3 className={`px-4 pt-3 pb-1 text-meta font-semibold ${tone}`}>{heading}</h3>
      {notice}
      {rows.length > 0 && (
        <ul ref={list} className="divide-y divide-rule border-b border-rule">
          {(isWhole ? rows : rows.slice(0, FIRST_ROWS)).map((row) => <DecisionRow key={row.key} slug={slug} row={row} columns={columns} />)}
        </ul>
      )}
      {!isWhole && rows.length > FIRST_ROWS && (
        <button type="button" onClick={showRest} className="mx-4 my-2 text-body font-medium text-indigo hover:underline">
          {`Show all ${rows.length.toLocaleString('en-US')}`}
        </button>
      )}
      {footer}
    </section>
  )
}

/** Every decision of the agents with its reason: what waits on top, then what each run added. */
export function Decisions({ slug, waiting, added, hasAddedFailed }: {
  slug: string
  waiting: WaitingPart[] | null // null: the counts are not read yet; only pages with something waiting, in the sidebar's order
  added: AddedGroup[] | null
  hasAddedFailed: boolean
}): JSX.Element {
  const [filter, setFilter] = useState<Filter>('all')
  // By run, not by place: a new run arrives on top while the page is open.
  const [whole, setWhole] = useState<ReadonlySet<number | 'waiting'>>(new Set())
  const list = useRef<HTMLDivElement>(null)
  const pick = (key: string) => {
    setFilter(key as Filter)
    if (list.current) list.current.scrollTop = 0
  }
  const showAll = (key: number | 'waiting') => () => setWhole((old) => new Set([...old, key]))

  const parts = (waiting ?? []).filter(({ page }) => filter === 'all' || page === filter)
  const waitingRows: Row[] = parts.flatMap(({ page, rows }) => (rows ?? []).map(({ id, ...row }) => ({ ...row, key: `${page}:${id}`, page })))
  const groups = (added ?? []).map((group) => ({ group, rows: addedRows(group, filter) })).filter(({ rows }) => rows.length > 0)
  const hasFailed = parts.some((part) => part.hasFailed)
  const isPartPending = parts.some((part) => !part.rows && !part.hasFailed)
  const isReading = !waiting || isPartPending || (!added && !hasAddedFailed)
  const hasWaiting = waitingRows.length > 0 || hasFailed || isPartPending
  const isEmpty = !isReading && !hasAddedFailed && !hasWaiting && groups.length === 0
  const columns = waitingRows.some((row) => row.pill) ? WITH_PILL : NO_PILL
  const total = parts.reduce((sum, { count }) => sum + count, 0)

  return (
    <Card as="section" aria-labelledby="decisions" className="flex min-h-0 min-w-0 flex-col overflow-hidden max-[1000px]:h-[620px]">
      <div className="flex shrink-0 flex-wrap items-center gap-x-3 gap-y-2 border-b border-rule px-4 py-3">
        <h2 id="decisions" className="text-pane font-semibold">Decisions</h2>
        <FilterChips label="Filter decisions" chips={FILTERS} active={filter} onChange={pick} />
      </div>
      <ScrollRegion innerRef={list} label="Decision list" className="flex-1 scroll-pt-9 pb-2 max-[720px]:scroll-pt-0">
        <div aria-hidden="true" className={`${columns} sticky top-0 border-b border-rule bg-surface py-2 text-meta font-medium text-muted max-[720px]:hidden`}>
          <span>Japanese</span><span>English</span><span>Why</span>
        </div>
        {!waiting && bars}
        {hasWaiting && (
          <Group slug={slug} heading={`Waiting for you ${total.toLocaleString('en-US')}`} tone="text-ochre-ink" rows={waitingRows} columns={columns} isWhole={whole.has('waiting')} onShowAll={showAll('waiting')} notice={hasFailed && failure} footer={isPartPending && bars} />
        )}
        {hasAddedFailed && failure}
        {groups.map(({ group, rows }) => (
          <Group key={group.job_id} slug={slug} heading={addedHeading(group)} tone="text-muted" rows={rows} columns={columns} isWhole={whole.has(group.job_id)} onShowAll={showAll(group.job_id)} />
        ))}
        {!added && !hasAddedFailed && bars}
        {isEmpty && <p className="px-4 py-3 text-muted">No decisions yet.</p>}
      </ScrollRegion>
    </Card>
  )
}
