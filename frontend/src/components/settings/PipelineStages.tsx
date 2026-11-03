import { CircleAlert } from 'lucide-react'
import { useId, useState } from 'react'
import { updateProject } from '../../services/api'
import type { RunnerView } from '../../types'
import { detailMessage } from '../common/errors'

interface PipelineStagesProps {
  slug: string
  /** The project's stage -> runner name map as loaded; the saved answer takes over after a change. */
  stageRunners: Record<string, string>
  /** The project's saved "protect standalone honorifics" switch as loaded; the saved answer takes over after a change. */
  standaloneHonorifics: boolean
  runners: RunnerView[]
  onChanged?: (stageRunners: Record<string, string>) => void
}

interface StageRunnerSelectProps {
  label: string
  value: string
  disabled: boolean
  runners: RunnerView[]
  onChange: (value: string) => void
  defaultOption?: { value: string; label: string; disabled?: boolean }
}

function StageRunnerSelect({
  label,
  value,
  disabled,
  runners,
  onChange,
  defaultOption,
}: StageRunnerSelectProps) {
  const missing = value !== '' && !runners.some((runner) => runner.name === value)
  const sorted = [...runners].sort((a, b) => a.name.localeCompare(b.name))
  const missingId = useId()

  return (
    <div className="flex items-center gap-2">
      <select
        aria-label={label}
        aria-describedby={missing ? missingId : undefined}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
        className="h-8 rounded-control border border-rule bg-surface px-2 text-body disabled:opacity-50"
      >
        {defaultOption && (
          <option value={defaultOption.value} disabled={defaultOption.disabled}>
            {defaultOption.label}
          </option>
        )}
        {missing && <option value={value}>{value}</option>}
        {sorted.map((runner) => (
          <option key={runner.name} value={runner.name}>
            {runner.name}
          </option>
        ))}
      </select>
      {missing && (
        <span id={missingId} className="flex items-center gap-1 text-crimson">
          <CircleAlert size={14} aria-hidden="true" />
          Missing runner
        </span>
      )}
    </div>
  )
}

/** One row per stage the pipeline has. A runner choice is saved as soon as it is made. */
export function PipelineStages({ slug, stageRunners, standaloneHonorifics, runners, onChanged }: PipelineStagesProps) {
  const [current, setCurrent] = useState(stageRunners)
  const [honorifics, setHonorifics] = useState(standaloneHonorifics)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const draft = current.draft ?? ''
  const autofix = current.autofix ?? ''
  const review = current.review ?? ''
  const fluency = current.fluency ?? ''
  const escalate = current.escalate ?? ''
  const fallback = current.fallback ?? ''

  const choose = async (stage: string, name: string) => {
    setBusy(true)
    setError(null)
    try {
      const updated = (await updateProject(slug, { stage_runners: { ...current, [stage]: name } })).stage_runners ?? {}
      setCurrent(updated)
      onChanged?.(updated)
    } catch (err) {
      setError(detailMessage(err, 'Could not save the runner.'))
    } finally {
      setBusy(false)
    }
  }

  const chooseHonorifics = async (checked: boolean) => {
    setBusy(true)
    setError(null)
    try {
      setHonorifics((await updateProject(slug, { fluency_guard_standalone_honorifics: checked })).fluency_guard_standalone_honorifics)
    } catch (err) {
      setError(detailMessage(err, 'Could not save the setting.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="@container">
      <table className="w-full text-left @max-[720px]:block">
        <thead className="text-meta text-muted @max-[720px]:hidden">
          <tr>
            <th className="py-1 pr-4 font-medium">Stage</th>
            <th className="py-1 pr-4 font-medium">What it does</th>
            <th className="py-1 font-medium">Runner</th>
          </tr>
        </thead>
        <tbody className="@max-[720px]:block">
          <tr className="border-t border-rule @max-[720px]:grid @max-[720px]:py-2">
            <td className="py-2 pr-4 @max-[720px]:col-span-full @max-[720px]:block @max-[720px]:py-0">Draft</td>
            <td className="py-2 pr-4 @max-[720px]:col-span-full @max-[720px]:block @max-[720px]:py-0">Translates every line from the Japanese. Also the default for Auto-fix and Reference.</td>
            <td className="py-2 @max-[720px]:block @max-[720px]:pb-0">
              <StageRunnerSelect
                label="Draft runner"
                value={draft}
                disabled={busy}
                runners={runners}
                onChange={(name) => void choose('draft', name)}
                defaultOption={draft === '' ? { value: '', label: 'Choose a runner', disabled: true } : undefined}
              />
            </td>
          </tr>
          <tr className="border-t border-rule @max-[720px]:grid @max-[720px]:py-2">
            <td className="py-2 pr-4 @max-[720px]:col-span-full @max-[720px]:block @max-[720px]:py-0">Auto-fix</td>
            <td className="py-2 pr-4 @max-[720px]:col-span-full @max-[720px]:block @max-[720px]:py-0">Repairs lines that QC flags, once per run</td>
            <td className="py-2 @max-[720px]:block @max-[720px]:pb-0">
              <StageRunnerSelect
                label="Auto-fix runner"
                value={autofix}
                disabled={busy}
                runners={runners}
                onChange={(name) => void choose('autofix', name)}
                defaultOption={{ value: '', label: 'Same as draft' }}
              />
            </td>
          </tr>
          <tr className="border-t border-rule @max-[720px]:grid @max-[720px]:py-2">
            <td className="py-2 pr-4 @max-[720px]:col-span-full @max-[720px]:block @max-[720px]:py-0">Review</td>
            <td className="py-2 pr-4 @max-[720px]:col-span-full @max-[720px]:block @max-[720px]:py-0">Checks each draft against the Japanese; keeps, rewrites or flags it</td>
            <td className="py-2 @max-[720px]:block @max-[720px]:pb-0">
              <StageRunnerSelect
                label="Review runner"
                value={review}
                disabled={busy}
                runners={runners}
                onChange={(name) => void choose('review', name)}
                defaultOption={{ value: '', label: 'Off (skip review)' }}
              />
            </td>
          </tr>
          <tr className="border-t border-rule @max-[720px]:grid @max-[720px]:py-2">
            <td className="py-2 pr-4 @max-[720px]:col-span-full @max-[720px]:block @max-[720px]:py-0">Fluency</td>
            <td className="py-2 pr-4 @max-[720px]:col-span-full @max-[720px]:block @max-[720px]:py-0">
              Polishes the English alone, without the Japanese. Works best with Review on, since nothing else checks a
              rewrite against the source
              <label className="mt-2 flex items-center gap-2 text-meta text-muted">
                <input
                  type="checkbox"
                  className="accent-indigo-solid"
                  disabled={busy || fluency === ''}
                  checked={honorifics}
                  onChange={(e) => void chooseHonorifics(e.target.checked)}
                />
                Protect standalone honorifics (Senpai, Sensei)
              </label>
            </td>
            <td className="py-2 @max-[720px]:block @max-[720px]:pb-0">
              <StageRunnerSelect
                label="Fluency runner"
                value={fluency}
                disabled={busy}
                runners={runners}
                onChange={(name) => void choose('fluency', name)}
                defaultOption={{ value: '', label: 'Off (skip fluency)' }}
              />
            </td>
          </tr>
          <tr className="border-t border-rule @max-[720px]:grid @max-[720px]:py-2">
            <td className="py-2 pr-4 @max-[720px]:col-span-full @max-[720px]:block @max-[720px]:py-0">Escalate</td>
            <td className="py-2 pr-4 @max-[720px]:col-span-full @max-[720px]:block @max-[720px]:py-0">
              Re-reads each line that still holds a flag or a QC issue with up to 150 lines of the scene before it and
              50 after, and settles what it can
            </td>
            <td className="py-2 @max-[720px]:block @max-[720px]:pb-0">
              <StageRunnerSelect
                label="Escalate runner"
                value={escalate}
                disabled={busy}
                runners={runners}
                onChange={(name) => void choose('escalate', name)}
                defaultOption={{ value: '', label: 'Off (skip escalation)' }}
              />
            </td>
          </tr>
          <tr className="border-t border-rule @max-[720px]:grid @max-[720px]:py-2">
            <td className="py-2 pr-4 @max-[720px]:col-span-full @max-[720px]:block @max-[720px]:py-0">Fallback</td>
            <td className="py-2 pr-4 @max-[720px]:col-span-full @max-[720px]:block @max-[720px]:py-0">
              Answers a line any stage's runner gave up on: a prompt filter block goes here at once with the full
              prompt, a failure after the usual retries. Pick a runner on another provider
              <p className="mt-2 text-meta text-muted">Lines it answers say so in their note and History.</p>
            </td>
            <td className="py-2 @max-[720px]:block @max-[720px]:pb-0">
              <StageRunnerSelect
                label="Fallback runner"
                value={fallback}
                disabled={busy}
                runners={runners}
                onChange={(name) => void choose('fallback', name)}
                defaultOption={{ value: '', label: 'Off (no fallback)' }}
              />
            </td>
          </tr>
        </tbody>
      </table>
      {error && (
        <p role="alert" className="mt-2 text-crimson">
          {error}
        </p>
      )}
    </div>
  )
}
