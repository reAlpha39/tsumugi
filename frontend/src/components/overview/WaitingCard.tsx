import { Link } from 'react-router'
import { Card } from '../common/Card'
import type { WaitingItem } from '../../types'

const plural = (n: number, one: string, many: string): string => `${n} ${n === 1 ? one : many}`

/** The row's wording and the page it leads to. */
function describe(item: WaitingItem): { text: string; page: string } {
  const n = item.count ?? 0
  switch (item.kind) {
    case 'triage':
      return { text: `${plural(n, 'line', 'lines')} in Triage`, page: 'triage' }
    case 'reference':
      return { text: `${plural(n, 'Reference proposal', 'Reference proposals')} to review`, page: 'reference' }
    case 'spot_check':
      return { text: `${plural(n, 'line', 'lines')} left to check in the Spot-check sample`, page: 'spot-check' }
    case 'patch':
      return {
        text: item.reason === 'stale' ? 'The patch is older than your latest translation changes' : 'The patch is not built yet',
        page: 'patch',
      }
  }
}

/** What needs the owner now. The backend only sends items that have something to do. */
export function WaitingCard({ slug, items }: { slug: string; items: WaitingItem[] }) {
  return (
    <Card as="section" aria-labelledby="overview-waiting" className="px-5 py-4">
      <h3 id="overview-waiting" className="text-pane font-semibold">
        Waiting for you
      </h3>
      {items.length === 0 ? (
        <p className="mt-2 text-body text-muted">Nothing is waiting for you.</p>
      ) : (
        <ul className="mt-2 flex flex-col gap-1.5 text-body">
          {items.map((item) => {
            const { text, page } = describe(item)
            return (
              <li key={item.kind}>
                <Link to={`/p/${slug}/${page}`} className="font-medium text-indigo hover:underline">
                  {text}
                </Link>
              </li>
            )
          })}
        </ul>
      )}
    </Card>
  )
}
