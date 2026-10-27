import { CircleAlert } from 'lucide-react'
import { useState } from 'react'
import { updateProject } from '../../services/api'
import type { RunnerView } from '../../types'
import { detailMessage } from '../common/errors'

interface PipelineStagesProps {
  slug: string
  /** The project's stage -> runner name map as loaded; the saved answer takes over after a change. */
  stageRunners: Record<string, string>
  runners: RunnerView[]
  onChanged?: (stageRunners: Record<string, string>) => void
}

/** One row per stage the pipeline has. A runner choice is saved as soon as it is made. */
export function PipelineStages({ slug, stageRunners, runners, onChanged }: PipelineStagesProps) {
  const [current, setCurrent] = useState(stageRunners)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const draft = current.draft ?? ''
  const missingDraft = draft !== '' && !runners.some((runner) => runner.name === draft)
  const autofix = current.autofix ?? ''
  const missingAutofix = autofix !== '' && !runners.some((runner) => runner.name === autofix)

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

  return (
    <div>
      <table className="w-full text-left">
        <thead className="text-meta text-muted">
          <tr>
            <th className="py-1 pr-4 font-medium">Stage</th>
            <th className="py-1 pr-4 font-medium">What it does</th>
            <th className="py-1 font-medium">Runner</th>
          </tr>
        </thead>
        <tbody>
          <tr className="border-t border-rule">
            <td className="py-2 pr-4">Draft</td>
            <td className="py-2 pr-4">Translates every line from the Japanese</td>
            <td className="py-2">
              <div className="flex items-center gap-2">
                <select
                  aria-label="Draft runner"
                  value={draft}
                  disabled={busy}
                  onChange={(e) => void choose('draft', e.target.value)}
                  className="h-8 rounded-control border border-rule bg-surface px-2 text-body disabled:opacity-50"
                >
                  {draft === '' && (
                    <option value="" disabled>
                      Choose a runner
                    </option>
                  )}
                  {missingDraft && <option value={draft}>{draft}</option>}
                  {runners.map((runner) => (
                    <option key={runner.name} value={runner.name}>
                      {runner.name}
                    </option>
                  ))}
                </select>
                {missingDraft && (
                  <span className="flex items-center gap-1 text-crimson">
                    <CircleAlert size={14} aria-hidden="true" />
                    Missing runner
                  </span>
                )}
              </div>
            </td>
          </tr>
          <tr className="border-t border-rule">
            <td className="py-2 pr-4">Auto-fix</td>
            <td className="py-2 pr-4">Repairs lines that QC flags, once per run</td>
            <td className="py-2">
              <div className="flex items-center gap-2">
                <select
                  aria-label="Auto-fix runner"
                  value={autofix}
                  disabled={busy}
                  onChange={(e) => void choose('autofix', e.target.value)}
                  className="h-8 rounded-control border border-rule bg-surface px-2 text-body disabled:opacity-50"
                >
                  <option value="">Same as draft</option>
                  {missingAutofix && <option value={autofix}>{autofix}</option>}
                  {runners.map((runner) => (
                    <option key={runner.name} value={runner.name}>
                      {runner.name}
                    </option>
                  ))}
                </select>
                {missingAutofix && (
                  <span className="flex items-center gap-1 text-crimson">
                    <CircleAlert size={14} aria-hidden="true" />
                    Missing runner
                  </span>
                )}
              </div>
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
