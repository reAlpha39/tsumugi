import { useEffect, useRef } from 'react'
import { Card } from '../components/common/Card'
import { NoticeBox } from '../components/common/NoticeBox'
import { WaitBars } from '../components/common/WaitBars'
import { sumOf } from '../components/overview/figures'
import { GamePanel } from '../components/overview/GamePanel'
import { SideColumn } from '../components/overview/SideColumn'
import { useOverview } from '../components/overview/useOverview'
import { PageHead } from '../components/reference/PageHead'
import { useShellRefresh } from '../context'
import type { OverviewFile, WaitingItem } from '../types'

// The page fills the window; the right column needs the least height, so a lower window scrolls the page instead.
// Under 1000 px of width the columns stack and the page always scrolls.
const PAGE = 'flex h-full min-h-[740px] flex-col gap-3.5 p-5 max-[1000px]:h-auto max-[1000px]:min-h-full max-[720px]:p-4'
const COLUMNS = 'grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)_340px] grid-rows-[minmax(0,1fr)] gap-3 max-[1000px]:flex max-[1000px]:flex-col'

/** The sidebar does not poll: read the project again when what waits is not what it was at the read before. */
function useSidebarSync(waiting: WaitingItem[] | undefined) {
  const refresh = useShellRefresh()
  const seen = useRef<string>(undefined)
  const now = waiting && JSON.stringify(waiting)
  useEffect(() => {
    if (now === undefined) return
    if (seen.current !== undefined && seen.current !== now) refresh()
    seen.current = now
  }, [now, refresh])
}

function LinesDone({ files }: { files: OverviewFile[] }) {
  const { done, lines } = sumOf(files)
  if (!lines) return null
  return <span className="text-muted">{`${done.toLocaleString('en-US')} of ${lines.toLocaleString('en-US')} ${lines === 1 ? 'line' : 'lines'} done`}</span>
}

/** What the project looks like now: how far each route is, and what waits for you. Read only. */
function OverviewScreen({ slug }: { slug: string }) {
  const { data, failed } = useOverview(slug)
  useSidebarSync(data?.waiting)
  return (
    <div aria-busy={!data && !failed} className={PAGE}>
      <PageHead title="Overview">{data && <LinesDone files={data.files} />}</PageHead>
      {failed ? (
        <NoticeBox tone="error">Could not load the overview.</NoticeBox>
      ) : (
        <div className={COLUMNS}>
          <div className="flex min-h-0 min-w-0 flex-col gap-3 max-[1000px]:contents">
            {data ? (
              <GamePanel slug={slug} files={data.files} routes={data.routes} />
            ) : (
              <Card className="min-h-[260px] flex-1 p-5">
                <WaitBars rows={6} />
              </Card>
            )}
          </div>
          <SideColumn slug={slug} data={data} />
        </div>
      )}
    </div>
  )
}

export function OverviewPage({ slug }: { slug: string }) {
  return <OverviewScreen key={slug} slug={slug} />
}
