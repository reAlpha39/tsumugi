import { FilesCard } from '../components/overview/FilesCard'
import { LastRunCard } from '../components/overview/LastRunCard'
import { ProgressCard } from '../components/overview/ProgressCard'
import { UsageCard } from '../components/overview/UsageCard'
import { useOverview } from '../components/overview/useOverview'
import { WaitingCard } from '../components/overview/WaitingCard'
import { Card } from '../components/common/Card'
import { NoticeBox } from '../components/common/NoticeBox'
import { WaitBars } from '../components/common/WaitBars'
import type { OverviewData } from '../types'

const PAIR = 'grid grid-cols-1 gap-3.5 @min-[860px]:grid-cols-2'

function Cards({ slug, data }: { slug: string; data: OverviewData }) {
  return (
    <>
      <ProgressCard progress={data.progress} />
      <div className={PAIR}>
        <WaitingCard slug={slug} items={data.waiting} />
        <LastRunCard slug={slug} run={data.last_run} reference={data.reference} />
      </div>
      <UsageCard usage={data.usage} />
      <FilesCard files={data.files} />
    </>
  )
}

/** A card before its data: its heading, and the height it usually gets, so the cards under it hardly move. */
function CardWait({ title, height, rows }: { title: string; height: string; rows: number }) {
  return (
    <Card as="section" className={`px-5 py-4 ${height}`}>
      <h2 className="text-pane font-semibold">{title}</h2>
      <WaitBars rows={rows} className="mt-3.5" />
    </Card>
  )
}

function CardsWait() {
  return (
    <>
      <CardWait title="Progress" height="min-h-[146px] @min-[640px]:min-h-[126px]" rows={2} />
      <div className={PAIR}>
        <CardWait title="Waiting for you" height="@min-[860px]:min-h-[312px]" rows={2} />
        <CardWait title="Last run" height="min-h-[312px]" rows={5} />
      </div>
      <CardWait title="Usage" height="min-h-[238px]" rows={4} />
      <CardWait title="Files" height="min-h-[392px]" rows={8} />
    </>
  )
}

/** What the project looks like now: how far it is, and (in later cards) what waits for you. Read only. */
function OverviewScreen({ slug }: { slug: string }) {
  const { data, failed } = useOverview(slug)
  return (
    <div aria-busy={!data && !failed} className="@container flex min-h-full flex-col gap-3.5 bg-paper p-5 max-[720px]:p-4">
      <h1 className="whitespace-nowrap text-page font-semibold">Overview</h1>
      {data ? <Cards slug={slug} data={data} /> : failed ? <NoticeBox tone="error">Could not load the overview.</NoticeBox> : <CardsWait />}
    </div>
  )
}

export function OverviewPage({ slug }: { slug: string }) {
  return <OverviewScreen key={slug} slug={slug} />
}
