import { useState, type JSX } from 'react'
import { detailMessage } from '../common/errors'
import { showError } from '../common/toast'
import { putCliContentGuard, putCliCustomAgent } from '../../services/api'
import { PartCard } from './PartCard'

const CLIS = ['agy', 'codex'] as const
type Cli = (typeof CLIS)[number]

const SIDES: { custom: boolean; label: string }[] = [
  { custom: true, label: 'Custom agent' },
  { custom: false, label: 'CLI default' },
]

const FOOTNOTE =
  "A custom agent replaces the CLI's own system prompt with a short one, so the CLI works more like a plain model, which its provider's terms may not allow."
const GUARD_NOTE =
  'The content guard keeps prompts with explicit words away from the CLI, retrying with less context and then sending them to the Fallback runner. It does not cover the assistant chat or agent extraction.'

/** App-wide switches per CLI runner type; a change saves at once and goes back if the save fails. */
export function CliRunners({ agent, guard }: { agent: Record<string, boolean>; guard: Record<string, boolean> }): JSX.Element {
  const [agents, setAgents] = useState<Record<string, boolean>>(agent)
  const [guards, setGuards] = useState<Record<string, boolean>>(guard)
  const [busy, setBusy] = useState(false)

  const save = async <T,>(
    values: Record<string, boolean>, set: (fn: (v: Record<string, boolean>) => Record<string, boolean>) => void,
    cli: Cli, on: boolean, put: () => Promise<T>, read: (reply: T) => Record<string, boolean>, failed: string,
  ) => {
    const before = values[cli] ?? false
    if (busy || on === before) return
    set((v) => ({ ...v, [cli]: on }))
    setBusy(true)
    try {
      const reply = read(await put())
      set(() => reply)
    } catch (err) {
      set((v) => ({ ...v, [cli]: before }))
      showError(detailMessage(err, failed))
    } finally {
      setBusy(false)
    }
  }
  const chooseAgent = (custom: boolean) =>
    save(agents, setAgents, 'agy', custom, () => putCliCustomAgent('agy', custom), (r) => r.cli_custom_agent, 'Could not change the agent setting.')
  const toggleGuard = (cli: Cli) => {
    const on = !(guards[cli] ?? false)
    return save(guards, setGuards, cli, on, () => putCliContentGuard(cli, on), (r) => r.cli_content_guard, 'Could not change the content guard.')
  }

  return (
    <PartCard title="CLI runners">
      <ul>
        {CLIS.map((cli) => {
          const guarded = guards[cli] ?? false
          return (
            <li key={cli} className="flex flex-wrap items-center gap-3 border-t border-rule py-2.5">
              <span className="font-semibold">{cli}</span>
              <div className="ml-auto flex flex-wrap items-center gap-3">
                {cli === 'agy' && (
                  <div role="radiogroup" aria-label={cli} className="inline-flex rounded-control border border-rule bg-paper p-0.5">
                    {SIDES.map(({ custom, label }) => {
                      const selected = (agents[cli] ?? false) === custom
                      return (
                        <button
                          key={label}
                          type="button"
                          role="radio"
                          aria-checked={selected}
                          disabled={busy}
                          onClick={() => void chooseAgent(custom)}
                          className={`rounded px-2 py-0.5 text-meta transition-colors disabled:opacity-50 ${
                            selected ? 'bg-surface text-ink font-medium' : 'text-muted hover:text-ink'
                          }`}
                        >
                          {label}
                        </button>
                      )
                    })}
                  </div>
                )}
                <button
                  type="button"
                  role="switch"
                  aria-checked={guarded}
                  aria-label={`Content guard for ${cli}`}
                  disabled={busy}
                  onClick={() => void toggleGuard(cli)}
                  className="inline-flex items-center gap-2 rounded-control text-meta disabled:opacity-50"
                >
                  <span
                    aria-hidden="true"
                    className={`relative h-4 w-7 rounded-full border transition-colors ${guarded ? 'border-indigo-solid bg-indigo-solid' : 'border-rule bg-paper'}`}
                  >
                    <span className={`absolute top-1/2 size-2.5 -translate-y-1/2 rounded-full transition-all ${guarded ? 'left-3.5 bg-surface' : 'left-0.5 bg-muted'}`} />
                  </span>
                  <span className={guarded ? 'text-ink' : 'text-muted'}>Content guard</span>
                </button>
              </div>
            </li>
          )
        })}
      </ul>
      <p className="mt-2 text-meta text-muted">{FOOTNOTE}</p>
      <p className="mt-1 text-meta text-muted">{GUARD_NOTE}</p>
    </PartCard>
  )
}
