import { FilesCard } from '../components/overview/FilesCard'
import { LastRunCard } from '../components/overview/LastRunCard'
import { ProgressCard } from '../components/overview/ProgressCard'
import { UsageCard } from '../components/overview/UsageCard'
import { useOverview } from '../components/overview/useOverview'
import { WaitingCard } from '../components/overview/WaitingCard'
import { NoticeBox } from '../components/common/NoticeBox'

/** What the project looks like now: how far it is, and (in later cards) what waits for you. Read only. */
function OverviewScreen({ slug }: { slug: string }) {
  const { data, failed } = useOverview(slug)
  if (!data && !failed) return null
  return (
    <div className="@container flex min-h-full flex-col gap-3.5 bg-paper p-5 max-[720px]:p-4">
      <h2 className="whitespace-nowrap text-page font-semibold">Overview</h2>
      {data ? (
        <>
          <ProgressCard progress={data.progress} />
          <div className="grid grid-cols-1 gap-3.5 @min-[860px]:grid-cols-2">
            <WaitingCard slug={slug} items={data.waiting} />
            <LastRunCard slug={slug} run={data.last_run} reference={data.reference} />
          </div>
          <UsageCard usage={data.usage} />
          <FilesCard files={data.files} />
        </>
      ) : (
        <NoticeBox tone="error">Could not load the overview.</NoticeBox>
      )}
    </div>
  )
}

export function OverviewPage({ slug }: { slug: string }) {
  return <OverviewScreen key={slug} slug={slug} />
}
