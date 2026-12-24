import { useId, useState } from 'react'
import { ApiError, clearAllChats, putAssistantSettings } from '../../services/api'
import type { AssistantGroups, AssistantMode, AssistantSettingsOut, RunnerView } from '../../types'
import { useAssistant } from '../assistant/assistantContext'
import { BusyButton } from '../common/BusyButton'
import { NoticeBox } from '../common/NoticeBox'
import { RunnerOptions, RunnerTypeTag } from '../common/RunnerChoices'
import { runnerTypeOf, TAGGED_SELECT } from '../common/runnerType'
import { dangerButton, primaryButton, secondaryButton } from '../common/buttons'
import { detailMessage } from '../common/errors'
import { fieldLabel, input } from './fieldStyles'
import { PartCard } from './PartCard'
import { useBaseline, useReportDirty } from './useDirty'
import { showError } from '../common/toast'

const MIN_TOOL_CALLS = 1
const MAX_TOOL_CALLS = 30

interface Row { key: keyof AssistantGroups | null; label: string; what: string; approval: string; yolo: string }

const ROWS: Row[] = [
  { key: null, label: 'Read', what: 'Project status, Triage, lines, runs, characters, glossary, Reference proposals, style guide.', approval: 'Runs', yolo: 'Runs' },
  { key: 'run_control', label: 'Run control', what: 'Start, pause, resume and stop runs, prepare, Re-check QC.', approval: 'Asks', yolo: 'Runs' },
  { key: 'setup_names', label: 'Reference and names', what: 'Name speakers, proposals, glossary, characters, VNDB import.', approval: 'Asks', yolo: 'Runs' },
  { key: 'line_repair', label: 'Line repair', what: 'Re-translate, auto-fix, Dismiss, Fix punctuation. Asks on a line you reviewed or approved.', approval: 'Asks', yolo: 'Runs' },
  { key: 'line_edit', label: 'Line edit and approve', what: 'Change a translation, approve a line.', approval: 'Always asks', yolo: 'Always asks' },
  { key: 'try_prompt', label: 'Try a prompt', what: 'Prompt Studio Try it, writes nothing.', approval: 'Runs', yolo: 'Runs' },
  { key: 'spot_check', label: 'Spot-check', what: 'Draw a sample, report what is left.', approval: 'Asks', yolo: 'Runs' },
]

const NEVER =
  'Launch, Dump by playing, install and uninstall, the token, API keys, the LAN switch, prompt template saves, text box and parser settings, new projects, game paths, extracting raw scripts, Spot-check verdicts.'

function ChatsBlock() {
  const { reload } = useAssistant()
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<string | null>(null)

  const clearAll = async () => {
    setBusy(true)
    setResult(null)
    try {
      const { cleared } = await clearAllChats()
      setResult(`Cleared ${cleared} messages.`)
      reload() // an open panel holds this project's rows: read again so it empties
    } catch (err) {
      showError(err instanceof ApiError && err.status === 409 ? 'A turn is running in a project. Stop it first.' : detailMessage(err, 'Could not clear the chats.'))
    } finally {
      setBusy(false)
      setAsking(false)
    }
  }

  return (
    <PartCard title="Chats">
      <p className="text-muted">Chats are stored per project on the server.</p>
      <div className="mt-2 flex items-center gap-2">
        {asking ? (
          <>
            <BusyButton className={dangerButton} disabled={busy} onClick={() => clearAll()}>Clear</BusyButton>
            <button type="button" className={secondaryButton} disabled={busy} onClick={() => setAsking(false)}>Keep</button>
          </>
        ) : (
          <button type="button" className={dangerButton} disabled={busy} onClick={() => setAsking(true)}>
            Clear every project&apos;s chat
          </button>
        )}
        {result && <span role="status" className="text-muted">{result}</span>}
      </div>
    </PartCard>
  )
}

/** The assistant's runner, mode, tool budget and rights, saved as one block, plus clearing every chat. */
export function AssistantSettingsForm({
  value,
  runners,
  onSaved,
  onDirtyChange,
}: {
  value: AssistantSettingsOut
  runners: RunnerView[]
  onSaved: (saved: AssistantSettingsOut) => void
  onDirtyChange?: (dirty: boolean) => void
}) {
  const { reload } = useAssistant()
  const [runner, setRunner] = useState<string | null>(value.runner)
  const [mode, setMode] = useState<AssistantMode>(value.default_mode)
  const [maxCalls, setMaxCalls] = useState(String(value.max_tool_calls))
  const [groups, setGroups] = useState<AssistantGroups>(value.groups)
  // runner_ok describes the saved runner only, so the note shows only while that runner is still selected.
  const [badRunner, setBadRunner] = useState(value.runner_ok ? null : value.runner)
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const { dirty, markSaved } = useBaseline([runner, mode, maxCalls, groups])
  useReportDirty(dirty, onDirtyChange)

  const save = async () => {
    setSaved(false)
    const calls = Number(maxCalls)
    if (!maxCalls.trim() || !Number.isInteger(calls) || calls < MIN_TOOL_CALLS || calls > MAX_TOOL_CALLS) {
      setError(`Between ${MIN_TOOL_CALLS} and ${MAX_TOOL_CALLS}.`)
      return
    }
    setError(null)
    setBusy(true)
    try {
      const out = await putAssistantSettings({ runner, default_mode: mode, max_tool_calls: calls, groups })
      setRunner(out.runner)
      setMode(out.default_mode)
      setMaxCalls(String(out.max_tool_calls))
      setGroups(out.groups)
      setBadRunner(out.runner_ok ? null : out.runner)
      markSaved([out.runner, out.default_mode, String(out.max_tool_calls), out.groups])
      setSaved(true)
      onSaved(out)
      reload()
    } catch (err) {
      showError(detailMessage(err, 'Could not save the assistant settings.'))
    } finally {
      setBusy(false)
    }
  }

  const known = runner === null || runners.some((r) => r.name === runner)
  // The assistant cannot run on Codex: the server refuses it.
  const choices = runners.filter((r) => r.type !== 'codex').map((r) => (r.batch ? { ...r, disabled: true, label: `${r.name} (batch)` } : r))
  const tagId = useId()
  const selectId = useId()
  const type = runnerTypeOf(runners, runner)

  return (
    <>
      <PartCard title="Runner and rights">
        <div className="flex flex-col gap-4">
          <div className="grid max-w-xl grid-cols-1 gap-3">
            <div className="flex flex-col gap-1">
              <label htmlFor={selectId} className={fieldLabel}>Assistant runner</label>
              <div className="relative">
                <select
                  id={selectId}
                  className={type ? `${input} ${TAGGED_SELECT}` : input}
                  aria-describedby={type ? tagId : undefined}
                  value={runner ?? ''}
                  onChange={(e) => setRunner(e.target.value || null)}
                >
                  <option value="">Off</option>
                  <RunnerOptions runners={choices} />
                  {!known && <option value={runner ?? ''} disabled>{runner}</option>}
                </select>
                {type && <RunnerTypeTag id={tagId} type={type} />}
              </div>
            </div>
            {runners.some((r) => r.name === runner && r.type === 'agy') && (
              <p className="mt-1 text-meta text-muted">With an agy runner: agy runs with its own tools off (no shell, no files). The check fails if agy tries to use one.</p>
            )}
            {runner && runner === badRunner && (
              <p role="alert" className="text-crimson">The runner {runner} cannot be used. Pick another.</p>
            )}
            <fieldset className="flex flex-col gap-1">
              <legend className={fieldLabel}>New chats start in</legend>
              <div className="flex gap-4">
                {([['approval', 'Approval'], ['yolo', 'Yolo']] as const).map(([id, label]) => (
                  <label key={id} className="flex items-center gap-2">
                    <input type="radio" name="assistant-mode" className="accent-indigo-solid" checked={mode === id} onChange={() => setMode(id)} />
                    {label}
                  </label>
                ))}
              </div>
            </fieldset>
            <label className="flex max-w-40 flex-col gap-1">
              <span className={fieldLabel}>Tool calls per message</span>
              <input className={input} inputMode="numeric" value={maxCalls} onChange={(e) => setMaxCalls(e.target.value)} />
            </label>
          </div>
          <div>
            <h4 className="text-body font-semibold">What it can do</h4>
            <table className="mt-2 w-full border-collapse text-left">
              <thead>
                <tr className="border-b border-rule text-meta text-muted">
                  <th className="py-1.5 pr-3 font-normal">What</th>
                  <th className="px-3 py-1.5 font-normal">In Approval</th>
                  <th className="py-1.5 pl-3 font-normal">In Yolo</th>
                </tr>
              </thead>
              <tbody>
                {ROWS.map((row) => (
                  <tr key={row.label} className="border-b border-rule align-top">
                    <td className="py-2 pr-3">
                      <label className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          className="accent-indigo-solid"
                          checked={row.key ? groups[row.key] : true}
                          disabled={row.key === null}
                          onChange={(e) => row.key && setGroups({ ...groups, [row.key]: e.target.checked })}
                        />
                        {row.label}
                      </label>
                      <p className="ml-6 text-muted">{row.what}</p>
                    </td>
                    <td className="px-3 py-2">{row.approval}</td>
                    <td className="py-2 pl-3">{row.yolo}</td>
                  </tr>
                ))}
                <tr>
                  <td className="py-2 pr-3" colSpan={3}>
                    <span className="font-medium">Never</span>
                    <p className="text-muted">{NEVER}</p>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div className="flex items-center gap-3">
            <BusyButton className={primaryButton} disabled={busy} onClick={() => save()}>Save</BusyButton>
            {saved && !dirty && <span role="status" className="text-muted">Saved</span>}
          </div>
          {error && <NoticeBox tone="error">{error}</NoticeBox>}
        </div>
      </PartCard>
      <ChatsBlock />
    </>
  )
}
