import { useContext, useId, useLayoutEffect, useRef, useState } from 'react'
import { HostActionsContext } from '../../context'
import { putExtractMode, putExtractRunner } from '../../services/api'
import type { RunnerView } from '../../types'
import { ModeSwitch } from '../assistant/ModeSwitch'
import { detailMessage } from '../common/errors'
import { LAN_HINT } from '../common/hostActions'
import { RunnerOptions, RunnerTypeTag } from '../common/RunnerChoices'
import { runnerTypeOf, TAGGED_SELECT } from '../common/runnerType'

export function ExtractAgentControls({ slug, runners, runner, mode, disabled, onChanged, onSavingChange, runnersLoaded = true }: {
  slug: string
  runners: RunnerView[]
  runner: string | null
  mode: 'approval' | 'yolo'
  disabled: boolean
  onSavingChange?: (saving: boolean) => void
  runnersLoaded?: boolean
  onChanged: (next: { runner: string | null; mode: 'approval' | 'yolo' }) => void
}) {
  const currentSlug = useRef(slug)
  useLayoutEffect(() => { currentSlug.current = slug }, [slug])
  const hostActions = useContext(HostActionsContext)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const selected = runners.find((item) => item.name === runner)
  const tagId = useId()
  const type = runnerTypeOf(runners, runner)
  const saveRunner = async (next: string | null) => {
    setSaving(true); onSavingChange?.(true); setError(null)
    try { await putExtractRunner(slug, next); if (currentSlug.current === slug) onChanged({ runner: next, mode }) }
    catch (err) { if (currentSlug.current === slug) setError(detailMessage(err, 'Could not save the runner.')) }
    finally { setSaving(false); if (currentSlug.current === slug) onSavingChange?.(false) }
  }
  const saveMode = async (next: 'approval' | 'yolo') => {
    setSaving(true); onSavingChange?.(true); setError(null)
    try { await putExtractMode(slug, next); if (currentSlug.current === slug) onChanged({ runner, mode: next }) }
    catch (err) { if (currentSlug.current === slug) setError(detailMessage(err, 'Could not save the mode.')) }
    finally { setSaving(false); if (currentSlug.current === slug) onSavingChange?.(false) }
  }
  return <div className="flex flex-col items-start gap-2">
    <label className="flex flex-col gap-1">Runner
      <div className="relative inline-block">
        <select aria-label="Runner" className={`rounded-control border border-rule bg-input px-2 py-1${type ? ` ${TAGGED_SELECT}` : ''}`} aria-describedby={type ? tagId : undefined} value={runner ?? ''} disabled={disabled || saving || !runnersLoaded} onChange={(event) => void saveRunner(event.target.value || null)}>
          <option value="">agy (default)</option>
          {runner && !selected && <option value={runner}>{runner}{runnersLoaded ? ' (missing)' : ''}</option>}
          <RunnerOptions runners={runners} />
        </select>
        {type && <RunnerTypeTag id={tagId} type={type} disabled={disabled || saving || !runnersLoaded} />}
      </div>
    </label>
    {selected?.type === 'api' && <><ModeSwitch mode={mode} onChange={(next) => void saveMode(next)} disabled={disabled || saving || !hostActions} />{!hostActions && <p className="text-muted">{LAN_HINT}</p>}</>}
    {error && <p role="alert" className="text-crimson">{error}</p>}
  </div>
}
