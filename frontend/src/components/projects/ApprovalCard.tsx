import { useContext, useRef, useState } from 'react'
import { HostActionsContext } from '../../context'
import { answerExtractApproval, ApiError, type ExtractApproval } from '../../services/api'
import { NoticeBox } from '../common/NoticeBox'
import { primaryButton, secondaryButton } from '../common/buttons'
import { detailMessage } from '../common/errors'
import { LAN_HINT } from '../common/hostActions'
import { showError, showSuccess, showWarning } from '../common/toast'

export function ApprovalCard({ slug, jobId, approval, onAnswered }: { slug: string; jobId: number; approval: ExtractApproval; onAnswered: () => void }) {
  const hostActions = useContext(HostActionsContext)
  const [busy, setBusy] = useState(false)
  const inFlight = useRef(false)
  const answer = async (allow: boolean) => {
    if (inFlight.current) return
    inFlight.current = true
    setBusy(true)
    try {
      await answerExtractApproval(slug, { job_id: jobId, approval_id: approval.id, allow })
      showSuccess(allow ? 'Program allowed.' : 'Program denied.')
      onAnswered()
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) showWarning('Already answered.')
      else showError(detailMessage(err, 'Could not answer the approval.'))
    } finally {
      inFlight.current = false
      setBusy(false)
    }
  }
  return <section className="rounded-card border border-rule bg-surface p-4 flex flex-col gap-2" aria-label="Program approval">
    <h3 className="font-semibold">The agent wants to run a downloaded program</h3>
    <dl className="grid gap-2 min-w-0">
      {([['Program', approval.program], ['From', approval.url ?? 'Made in downloads'], ['SHA-256', approval.sha256], ['Arguments', null], ['Why', approval.reason]] as const).map(([label, value]) => <div key={label} className="min-w-0"><dt className="text-muted">{label}</dt><dd className="break-all">{value ?? (approval.args.length ? approval.args.map((arg, i) => <span className="block" key={i}>{arg}</span>) : 'None')}</dd></div>)}
    </dl>
    <div className="flex gap-2"><button type="button" className={primaryButton} disabled={busy || !hostActions} onClick={() => answer(true)}>Allow</button><button type="button" className={secondaryButton} disabled={busy || !hostActions} onClick={() => answer(false)}>Deny</button></div>
    <p className="text-muted">Allow lets it run this file for the rest of this run, whatever its arguments.</p>
    {!hostActions && <NoticeBox>{LAN_HINT}</NoticeBox>}
  </section>
}
