import { useState, type JSX } from 'react'
import { detailMessage } from '../common/errors'
import { showError } from '../common/toast'
import { putCliCustomAgent } from '../../services/api'
import { PartCard } from './PartCard'

const CLIS = ['agy'] as const
type Cli = (typeof CLIS)[number]

const SIDES: { custom: boolean; label: string }[] = [
  { custom: true, label: 'Custom agent' },
  { custom: false, label: 'CLI default' },
]

const FOOTNOTE =
  "A custom agent replaces the CLI's own system prompt with a short one, so the CLI works more like a plain model, which its provider's terms may not allow."

/** One app-wide switch per CLI runner type; a pick saves at once and goes back if the save fails. */
export function CliRunners({ initial }: { initial: Record<string, boolean> }): JSX.Element {
  const [values, setValues] = useState<Record<string, boolean>>(initial)
  const [busy, setBusy] = useState(false)

  const choose = async (cli: Cli, custom: boolean) => {
    const before = values[cli] ?? false
    if (busy || custom === before) return
    setValues((v) => ({ ...v, [cli]: custom }))
    setBusy(true)
    try {
      setValues((await putCliCustomAgent(cli, custom)).cli_custom_agent)
    } catch (err) {
      setValues((v) => ({ ...v, [cli]: before }))
      showError(detailMessage(err, 'Could not change the agent setting.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <PartCard title="CLI runners">
      <ul>
        {CLIS.map((cli) => (
          <li key={cli} className="flex items-center gap-3 border-t border-rule py-2.5">
            <span className="font-semibold">{cli}</span>
            <div role="radiogroup" aria-label={cli} className="ml-auto inline-flex rounded-control border border-rule bg-paper p-0.5">
              {SIDES.map(({ custom, label }) => {
                const selected = (values[cli] ?? false) === custom
                return (
                  <button
                    key={label}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    disabled={busy}
                    onClick={() => void choose(cli, custom)}
                    className={`rounded px-2 py-0.5 text-meta transition-colors disabled:opacity-50 ${
                      selected ? 'bg-surface text-ink font-medium' : 'text-muted hover:text-ink'
                    }`}
                  >
                    {label}
                  </button>
                )
              })}
            </div>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-meta text-muted">{FOOTNOTE}</p>
    </PartCard>
  )
}
