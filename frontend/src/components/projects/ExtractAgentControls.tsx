import { useContext, useId, useLayoutEffect, useRef, useState } from 'react'
import { HostActionsContext } from '../../context'
import { putExtractMode, putExtractRunner } from '../../services/api'
import type { RunnerView } from '../../types'
import { ModeSwitch } from '../assistant/ModeSwitch'
import { NoticeBox } from '../common/NoticeBox'
import { detailMessage } from '../common/errors'
import { LAN_HINT } from '../common/hostActions'
import { RunnerOptions, RunnerTypeTag } from '../common/RunnerChoices'
import { TAGGED_SELECT } from '../common/runnerType'
import { showError, showSuccess } from '../common/toast'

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
  const selected = runners.find((item) => item.name === runner)
  const tagId = useId()
  const type = selected?.type ?? null
  const saveRunner = async (next: string | null) => {
    setSaving(true); onSavingChange?.(true)
    try { await putExtractRunner(slug, next); if (currentSlug.current === slug) { onChanged({ runner: next, mode }); showSuccess('Saved.') } }
    catch (err) { if (currentSlug.current === slug) showError(detailMessage(err, 'Could not save the runner.')) }
    finally { setSaving(false); if (currentSlug.current === slug) onSavingChange?.(false) }
  }
  const saveMode = async (next: 'approval' | 'yolo') => {
    setSaving(true); onSavingChange?.(true)
    try { await putExtractMode(slug, next); if (currentSlug.current === slug) { onChanged({ runner, mode: next }); showSuccess('Saved.') } }
    catch (err) { if (currentSlug.current === slug) showError(detailMessage(err, 'Could not save the mode.')) }
    finally { setSaving(false); if (currentSlug.current === slug) onSavingChange?.(false) }
  }
  return <div className="flex flex-col items-start gap-2">
    <label className="flex flex-col gap-1">Runner
      <span className="relative inline-block">
        <select aria-label="Runner" className={`rounded-control border border-field bg-input px-2 py-1${type ? ` ${TAGGED_SELECT}` : ''}`} aria-describedby={type ? tagId : undefined} value={runner ?? ''} disabled={disabled || saving || !runnersLoaded} onChange={(event) => void saveRunner(event.target.value || null)}>
          <option value="">agy (default)</option>
          {runner && !selected && <option value={runner}>{runner}{runnersLoaded ? ' (missing)' : ''}</option>}
          <RunnerOptions runners={runners.filter((r) => r.type !== 'codex')} />
        </select>
        {type && <RunnerTypeTag id={tagId} type={type} disabled={disabled || saving || !runnersLoaded} />}
      </span>
    </label>
    {selected?.type === 'api' && <><ModeSwitch mode={mode} onChange={(next) => void saveMode(next)} disabled={disabled || saving || !hostActions} />{!hostActions && <NoticeBox>{LAN_HINT}</NoticeBox>}</>}
  </div>
}
