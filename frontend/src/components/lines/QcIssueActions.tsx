import { useRef, useState } from 'react'
import { ApiError, dismissQcIssue, fixPunctuation } from '../../services/api'
import type { LineOut } from '../../types'
import { secondaryButton } from '../common/buttons'

export interface QcIssueActionsProps {
  slug: string
  lineId: number
  rule: string
  issueKey?: string
  severity: 'error' | 'warning'
  disabled?: boolean
  onChanged: (line: LineOut, action?: 'fix' | 'dismiss') => void
}

/** Action buttons for QC warnings: Fix punctuation (for JP_PUNCTUATION) and Dismiss. */
export function QcIssueActions({
  slug,
  lineId,
  rule,
  issueKey,
  severity,
  disabled = false,
  onChanged,
}: QcIssueActionsProps) {
  const [inFlight, setInFlight] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const inFlightRef = useRef(false)

  if (severity === 'error') return null

  const isPunctuation = rule === 'JP_PUNCTUATION'
  const buttonStyle = `${secondaryButton} h-6 px-2 text-meta`

  async function handleFix() {
    if (inFlightRef.current || disabled) return
    inFlightRef.current = true
    setInFlight(true)
    setError(null)
    try {
      const updated = await fixPunctuation(slug, lineId)
      onChanged(updated, 'fix')
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : undefined
      setError(detail || 'Could not fix punctuation.')
    } finally {
      inFlightRef.current = false
      setInFlight(false)
    }
  }

  async function handleDismiss() {
    if (inFlightRef.current || disabled) return
    inFlightRef.current = true
    setInFlight(true)
    setError(null)
    try {
      const updated = await dismissQcIssue(slug, lineId, rule, issueKey)
      onChanged(updated, 'dismiss')
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : undefined
      setError(detail || 'Could not dismiss issue.')
    } finally {
      inFlightRef.current = false
      setInFlight(false)
    }
  }

  return (
    <div className="flex flex-col items-end gap-1">
      <div className="flex items-center gap-1.5">
        {isPunctuation && (
          <button
            type="button"
            className={buttonStyle}
            disabled={disabled || inFlight}
            onClick={handleFix}
          >
            Fix punctuation
          </button>
        )}
        <button
          type="button"
          className={buttonStyle}
          disabled={disabled || inFlight}
          onClick={handleDismiss}
        >
          Dismiss
        </button>
      </div>
      {error && (
        <p role="alert" className="text-meta text-crimson">
          {error}
        </p>
      )}
    </div>
  )
}
