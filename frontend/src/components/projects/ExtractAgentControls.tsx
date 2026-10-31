import { useContext, useState } from 'react'
import { HostActionsContext } from '../../context'
import { putExtractMode, putExtractRunner } from '../../services/api'
import type { RunnerView } from '../../types'
import { ModeSwitch } from '../assistant/ModeSwitch'
import { detailMessage } from '../common/errors'
import { LAN_HINT } from '../common/hostActions'

export function ExtractAgentControls({ slug, runners, runner, mode, disabled, onChanged }: {
  slug: string
  runners: RunnerView[]
  runner: string | null
  mode: 'approval' | 'yolo'
  disabled: boolean
  onChanged: (next: { runner: string | null; mode: 'approval' | 'yolo' }) => void
}) {
  const hostActions = useContext(HostActionsContext)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const selected = runners.find((item) => item.name === runner)
  const sorted = [...runners].sort((a, b) => (a.type === b.type ? a.name.localeCompare(b.name) : a.type === 'agy' ? -1 : 1))
  const saveRunner = async (next: string | null) => {
    setSaving(true); setError(null)
    try { await putExtractRunner(slug, next); onChanged({ runner: next, mode }) }
    catch (err) { setError(detailMessage(err, 'Could not save the runner.')) }
    finally { setSaving(false) }
  }
  const saveMode = async (next: 'approval' | 'yolo') => {
    setSaving(true); setError(null)
    try { await putExtractMode(slug, next); onChanged({ runner, mode: next }) }
    catch (err) { setError(detailMessage(err, 'Could not save the mode.')) }
    finally { setSaving(false) }
  }
  return <div className="flex flex-col items-start gap-2">
    <label className="flex flex-col gap-1">Runner
      <select className="rounded-control border border-rule bg-paper px-2 py-1" value={runner ?? ''} disabled={disabled || saving} onChange={(event) => void saveRunner(event.target.value || null)}>
        <option value="">agy (default)</option>
        {runner && !selected && <option value={runner}>{runner} (missing)</option>}
        {sorted.map((item) => <option key={item.name} value={item.name}>{item.name}</option>)}
      </select>
    </label>
    {selected?.type === 'api' && <><ModeSwitch mode={mode} onChange={(next) => void saveMode(next)} disabled={disabled || saving || !hostActions} />{!hostActions && <p className="text-muted">{LAN_HINT}</p>}</>}
    {error && <p role="alert" className="text-crimson">{error}</p>}
  </div>
}
