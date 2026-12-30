import { useEffect, useRef, useState, type JSX } from 'react'
import { ApiError, applyQcRecheck, previewQcRecheck } from '../../services/api'
import type { RecheckPreview, RecheckResult } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { secondaryButton } from '../common/buttons'
import { FormDialog } from '../common/FormDialog'
import { MaskedText } from '../common/MaskedText'
import { ScrollRegion } from '../common/ScrollRegion'
import { showError, showInfo, showSuccess } from '../common/toast'

const count = (n: number, noun: string) => `${n.toLocaleString('en-US')} ${noun}${n === 1 ? '' : 's'}`

const sayResult = (res: RecheckResult) =>
  res.sent_back === 0 ? showInfo(`Re-checked ${count(res.checked, 'line')}: none moved to Triage.`) : showSuccess(`Moved ${count(res.sent_back, 'line')} to Triage.`)

export interface QcRecheckProps {
  slug: string
  runActive: boolean
  onApplied: () => void
}

/** The Re-check QC button at the right end of Triage's header row, and the popup that shows what it would move. */
export function QcRecheck({
  slug,
  runActive,
  onApplied,
}: QcRecheckProps): JSX.Element {
  const [inFlight, setInFlight] = useState(false)
  const [preview, setPreview] = useState<RecheckPreview | null>(null)
  const inFlightRef = useRef(false)
  const buttonRef = useRef<HTMLButtonElement>(null)
  const listRef = useRef<HTMLDivElement>(null)

  // The button was off while the check ran, so it lost the focus before the popup could note where to return it.
  useEffect(() => {
    if (!preview) return
    const button = buttonRef.current
    return () => button?.focus()
  }, [preview])

  async function handleRecheckClick() {
    if (inFlightRef.current || runActive) return
    inFlightRef.current = true
    setInFlight(true)
    setPreview(null)
    try {
      const prev = await previewQcRecheck(slug)
      if (prev.would_send_back === 0) {
        const res = await applyQcRecheck(slug)
        sayResult(res)
        onApplied()
      } else {
        setPreview(prev)
      }
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : undefined
      showError(detail || 'Could not complete QC re-check.')
    } finally {
      inFlightRef.current = false
      setInFlight(false)
    }
  }

  async function handleApply() {
    if (inFlightRef.current || runActive) return
    inFlightRef.current = true
    setInFlight(true)
    try {
      const res = await applyQcRecheck(slug)
      setPreview(null)
      sayResult(res)
      onApplied()
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : undefined
      showError(detail || 'Could not apply QC re-check.')
    } finally {
      inFlightRef.current = false
      setInFlight(false)
    }
  }

  return (
    <>
      <BusyButton
        ref={buttonRef}
        className={`ml-auto ${secondaryButton}`}
        disabled={runActive || inFlight}
        title={runActive ? 'A run is in progress' : undefined}
        onClick={handleRecheckClick}
      >
        Re-check QC
      </BusyButton>

      {preview && (
        <FormDialog
          heading={`${count(preview.would_send_back, 'accepted line')} ${preview.would_send_back === 1 ? 'fails' : 'fail'} QC`}
          dirty={false}
          busy={inFlight}
          saveLabel={`Move ${count(preview.would_send_back, 'line')} to Triage`}
          saveDisabled={runActive}
          onSave={handleApply}
          onClose={() => setPreview(null)}
          initialFocus={listRef}
        >
          <ScrollRegion innerRef={listRef} label="Lines that fail QC" className="-mx-5 -my-4 flex flex-col gap-4.5 px-5 py-4">
            {Object.entries(preview.by_reason)
              .sort(([, a], [, b]) => b - a)
              .map(([reason, total]) => (
                <FailingLines key={reason} reason={reason} total={total} samples={preview.samples.filter((s) => s.reason === reason)} />
              ))}
          </ScrollRegion>
        </FormDialog>
      )}
    </>
  )
}

/** One reason, how many lines have it, and the few the server sent as examples. */
function FailingLines({ reason, total, samples }: { reason: string; total: number; samples: RecheckPreview['samples'] }): JSX.Element {
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between gap-3">
        <h3 className="text-body font-semibold text-ink">{reason}</h3>
        <span className="text-meta text-muted">{count(total, 'line')}</span>
      </div>
      {samples.length > 0 && (
        <ul aria-label={reason} className="divide-y divide-rule rounded-control border border-rule">
          {samples.map((s) => (
            <li key={s.line_id} className="flex flex-col gap-0.5 px-3 py-2">
              <span className="truncate text-body text-ink"><MaskedText text={s.translation} /></span>
              <span className="text-meta text-muted">{s.message.replace(`${reason}: `, '')}</span>
            </li>
          ))}
        </ul>
      )}
      {samples.length > 0 && total > samples.length && (
        <p className="text-meta text-muted">and {(total - samples.length).toLocaleString('en-US')} more</p>
      )}
    </div>
  )
}
