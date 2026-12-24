import { useEffect, useState } from 'react'
import { answerQuota, ApiError } from '../../services/api'
import type { RunStatus } from './useRunStatus'

const currentDate = () => new Date()

const ASKING: RunStatus['state'][] = ['running', 'pausing', 'paused']

export function QuotaDialog({ slug, status, now = currentDate }: { slug: string; status: RunStatus; now?: () => Date }) {
  const quota = status.quota
  if (!quota || !status.jobId || !ASKING.includes(status.state)) return null
  return <QuotaQuestion key={JSON.stringify([slug, status.jobId, quota.runner, quota.resets_at])} slug={slug} status={status} now={now} />
}

function QuotaQuestion({ slug, status, now }: { slug: string; status: RunStatus; now: () => Date }) {
  const [time, setTime] = useState(now)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const remaining = new Date(status.quota!.resets_at).getTime() - now().getTime()
    if (!Number.isFinite(remaining) || remaining <= 0) return
    const timer = setTimeout(() => setTime(now()), Math.min(remaining, 15_000))
    return () => clearTimeout(timer)
  }, [now, status.quota, time])

  const quota = status.quota
  if (!quota || !status.jobId || !ASKING.includes(status.state)) return null

  const resetsAt = new Date(quota.resets_at)
  const remainingMs = resetsAt.getTime() - time.getTime()
  if (!Number.isFinite(remainingMs) || remainingMs <= 0) return null
  const resetTime = resetsAt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })
  const minutes = Math.ceil(remainingMs / 60_000)
  const decided = quota.decided === 'fallback'

  async function choose(choice: 'wait' | 'fallback') {
    setPending(true)
    setError('')
    try {
      await answerQuota(slug, status.jobId!, choice)
    } catch (err) {
      setError(err instanceof ApiError ? err.detail ?? err.message : String(err))
    } finally {
      setPending(false)
    }
  }

  return (
    <section role="status" className="fixed bottom-4 right-4 z-30 w-[22rem] max-w-[calc(100vw-2rem)] rounded-card border border-rule bg-surface p-4 text-body text-ink shadow-lg">
      <p>
        {decided
          ? <>{quota.runner} has reached its quota. Lines go to {quota.fallback} until {resetTime}.</>
          : <>{quota.runner} has reached its quota. It resets at {resetTime} (in {minutes} min). The run is waiting.</>}
      </p>
      {quota.decided === null && <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" disabled={pending} onClick={() => void choose('wait')} className="rounded-control border border-rule px-3 py-1.5 text-body disabled:opacity-50">Keep waiting</button>
        {quota.fallback && <button type="button" disabled={pending} onClick={() => void choose('fallback')} className="rounded-control bg-indigo-solid px-3 py-1.5 text-body text-white disabled:opacity-50">Use {quota.fallback} until then</button>}
      </div>}
      {error && <p className="mt-2 text-meta text-crimson">{error}</p>}
    </section>
  )
}
