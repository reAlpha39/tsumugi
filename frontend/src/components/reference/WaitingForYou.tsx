import { useEffect, useState, type JSX } from 'react'
import { Link } from 'react-router'
import type { PrepareJob, ReferenceState } from '../../types'
import { NoticeBox } from '../common/NoticeBox'
import { WaitBars } from '../common/WaitBars'
import { HomeCard } from './HomeCard'
import { JaName } from './JaName'
import { REFERENCE_PAGES } from './referencePages'
import { referencePath, TAB_COUNT } from './referenceUrl'
import { RefPill } from './RefPill'
import { useLatestReply } from './useLatestReply'
import { loadWaiting, type WaitingPage, type WaitingReads, type WaitingRow } from './waitingRows'

/** A group this long shows whole; a longer one shows its first rows and how many more there are. */
const WHOLE_GROUP = 4
const FIRST_ROWS = 3

/** What tells that the rows may have changed. The Judge can flag a row without changing a count, so a run's progress and the Judge's tallies count too. */
function readKey({ tabs, job, audit_job }: ReferenceState, changeKey: number): string {
  const progress = (j: PrepareJob | null) => j && [j.status, j.chunks_done, j.summary.step?.kind, j.summary.judge, j.summary.style_judge]
  return JSON.stringify([tabs, progress(job), progress(audit_job), changeKey])
}

/** The first group that asks starts the reads of all. */
function once<T>(read: () => T): () => T {
  let value: { result: T } | null = null
  return () => (value ??= { result: read() }).result
}

function Row({ slug, page, row }: { slug: string; page: WaitingPage; row: WaitingRow }): JSX.Element {
  const second = row.japanese ? row.english || row.why : row.why
  // The spaces between the texts keep them apart in the link's name.
  return (
    <li>
      <Link
        to={referencePath(slug, page, row.item)}
        data-layout-multiline
        className="grid grid-cols-[minmax(90px,160px)_minmax(0,1fr)_auto] @max-[480px]:grid-cols-[minmax(90px,2fr)_minmax(0,3fr)_auto] items-center gap-3 border-b border-rule px-5 py-1.5 text-ink hover:bg-paper focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-indigo"
      >
        <span>{row.japanese ? <JaName text={row.japanese} /> : row.english}</span>{' '}
        <span className="truncate text-[13px] text-muted" title={second}>{second}</span>{' '}
        {row.pill && <RefPill label={row.pill.label} tone={row.pill.tone} />}
      </Link>
    </li>
  )
}

function Group({ slug, page, label, count, load }: {
  slug: string
  page: WaitingPage
  label: string
  /** The server's count, the same as in the sidebar. */
  count: number
  load: () => WaitingReads
}): JSX.Element {
  const [rows, setRows] = useState<WaitingRow[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [issue] = useLatestReply(slug)
  useEffect(() => {
    const apply = issue()
    load()[page]?.then(
      (next) => {
        if (!apply()) return
        setRows(next)
        setFailed(false)
      },
      () => apply() && setFailed(true),
    )
  }, [load, page, issue])

  const shown = rows?.slice(0, count > WHOLE_GROUP ? FIRST_ROWS : WHOLE_GROUP) ?? []
  const more = rows ? count - shown.length : 0
  return (
    <section className="@container -mx-5">
      <h3 className="px-5 py-1 text-meta font-semibold text-muted">
        <Link to={referencePath(slug, page)} className="text-indigo hover:underline">{label}</Link> {count.toLocaleString('en-US')}
      </h3>
      {failed && <NoticeBox tone="error" className="mx-5 my-1">Could not load.</NoticeBox>}
      {!rows && !failed && <WaitBars rows={Math.min(count, FIRST_ROWS)} className="px-5 py-2" />}
      {shown.length > 0 && <ul>{shown.map((row) => <Row key={row.id} slug={slug} page={page} row={row} />)}</ul>}
      {more > 0 && (
        <Link to={referencePath(slug, page)} className="mx-5 mt-2 inline-block text-indigo hover:underline">
          {`${more.toLocaleString('en-US')} more in ${label}`}
        </Link>
      )}
    </section>
  )
}

function Groups({ slug, state, changeKey }: { slug: string; state: ReferenceState; changeKey: number }): JSX.Element {
  const key = readKey(state, changeKey)
  const next = () => ({ key, load: once(() => loadWaiting(slug, state.tabs)) })
  const [reads, setReads] = useState(next)
  if (reads.key !== key) setReads(next())
  return (
    <>
      {REFERENCE_PAGES.map(({ key: page, label }) => {
        const counted = TAB_COUNT[page]
        const count = counted ? state.tabs[counted] : 0
        // A group that empties goes away with its rows.
        return page !== 'routes' && count > 0 && <Group key={page} slug={slug} page={page} label={label} count={count} load={reads.load} />
      })}
    </>
  )
}

/** The first rows of what waits, by page; `state` is null until it has loaded. */
export function WaitingForYou({ slug, state, changeKey }: { slug: string; state: ReferenceState | null; changeKey: number }): JSX.Element {
  const total = state ? Object.values(state.tabs).reduce((sum, n) => sum + n, 0) : 0
  return (
    <HomeCard title="Waiting for you" count={total}>
      {state && (total > 0 ? <Groups slug={slug} state={state} changeKey={changeKey} /> : <p className="text-muted">Nothing is waiting for you.</p>)}
    </HomeCard>
  )
}
