import { useContext, useEffect, useState, type ReactNode } from 'react'
import { primaryButton } from '../components/common/buttons'
import { detailMessage } from '../components/common/errors'
import { HostAccess } from '../components/settings/HostAccess'
import { PipelineStages } from '../components/settings/PipelineStages'
import { RunnerEditor } from '../components/settings/RunnerEditor'
import { IsHostContext } from '../context'
import { getProject, getSettings, updateProject } from '../services/api'
import type { ProjectOut, ProjectPatch, RunnerView, SettingsOut } from '../types'

const input = 'h-8 w-28 rounded-control border border-rule bg-surface px-2 text-body'
const textarea = 'w-full max-w-3xl rounded-control border border-rule bg-surface p-2 text-body'

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-b border-rule px-6 py-4">
      <h3 className="mb-2 text-pane font-semibold">{title}</h3>
      {children}
    </section>
  )
}

/** Saves a piece of the project. `save` reports the saved project; `fail` shows a reason the page itself found. */
function useProjectSave(slug: string) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)

  const save = async (patch: ProjectPatch): Promise<ProjectOut | null> => {
    setBusy(true)
    setError(null)
    setSaved(false)
    try {
      const project = await updateProject(slug, patch)
      setSaved(true)
      return project
    } catch (err) {
      setError(detailMessage(err, 'Could not save.'))
      return null
    } finally {
      setBusy(false)
    }
  }
  const fail = (message: string) => {
    setError(message)
    setSaved(false)
  }
  return { busy, error, saved, save, fail }
}

function SaveRow({ label, state, onSave }: { label: string; state: ReturnType<typeof useProjectSave>; onSave: () => void }) {
  return (
    <div className="mt-2">
      <div className="flex items-center gap-3">
        <button type="button" className={primaryButton} disabled={state.busy} onClick={onSave}>
          {label}
        </button>
        {state.saved && <span role="status">Saved</span>}
      </div>
      {state.error && (
        <p role="alert" className="mt-2 text-crimson">
          {state.error}
        </p>
      )}
    </div>
  )
}

function TextBoxSection({ project }: { project: ProjectOut }) {
  const state = useProjectSave(project.id)
  const [chars, setChars] = useState(String(project.chars_per_line))
  const [lines, setLines] = useState(String(project.lines_per_box))

  const onSave = () => {
    const chars_per_line = Number(chars)
    const lines_per_box = Number(lines)
    if (![chars_per_line, lines_per_box].every((n) => Number.isInteger(n) && n >= 1)) {
      state.fail('Both sizes must be whole numbers of at least 1.')
      return
    }
    void state.save({ chars_per_line, lines_per_box })
  }

  return (
    <Section title="Text box">
      <div className="flex gap-4">
        <label className="flex flex-col gap-1">
          <span className="text-meta text-muted">Characters per line</span>
          <input type="number" className={input} value={chars} onChange={(e) => setChars(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-meta text-muted">Lines per box</span>
          <input type="number" className={input} value={lines} onChange={(e) => setLines(e.target.value)} />
        </label>
      </div>
      <SaveRow label="Save text box" state={state} onSave={onSave} />
    </Section>
  )
}

function StyleGuideSection({ project }: { project: ProjectOut }) {
  const state = useProjectSave(project.id)
  const [text, setText] = useState(project.style_guide)
  return (
    <Section title="Style guide">
      <textarea aria-label="Style guide" rows={6} className={textarea} value={text} onChange={(e) => setText(e.target.value)} />
      <SaveRow label="Save style guide" state={state} onSave={() => void state.save({ style_guide: text })} />
    </Section>
  )
}

function ParserSection({ project }: { project: ProjectOut }) {
  const state = useProjectSave(project.id)
  const [text, setText] = useState(JSON.stringify(project.parser_config, null, 2))

  const onSave = async () => {
    let parsed: unknown
    try {
      parsed = JSON.parse(text)
    } catch {
      state.fail('The parser settings are not valid JSON.')
      return
    }
    if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
      state.fail('The parser settings must be a JSON object.')
      return
    }
    const saved = await state.save({ parser_config: parsed as Record<string, unknown> })
    if (saved) setText(JSON.stringify(saved.parser_config, null, 2))
  }

  return (
    <Section title="Parser">
      <textarea
        aria-label="Parser settings"
        rows={12}
        spellCheck={false}
        className={textarea}
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <p className="mt-1 text-muted">Changing boundaries or choice tags needs a new import.</p>
      <SaveRow label="Save parser" state={state} onSave={() => void onSave()} />
    </Section>
  )
}

interface Loaded {
  project: ProjectOut
  settings: SettingsOut
}

function SettingsScreen({ slug }: { slug: string }) {
  const isHost = useContext(IsHostContext)
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let current = true
    Promise.all([getProject(slug), getSettings()]).then(
      ([project, settings]) => current && setLoaded({ project, settings }),
      () => current && setFailed(true),
    )
    return () => {
      current = false
    }
  }, [slug])

  const runnersSaved = (runners: RunnerView[]) =>
    setLoaded((prev) => prev && { ...prev, settings: { ...prev.settings, runners } })

  if (failed) return <p className="p-6 text-body text-crimson">Could not load the settings.</p>
  if (!loaded) return null
  const { project, settings } = loaded
  return (
    <div className="min-h-full bg-surface">
      <header className="border-b border-rule px-6 py-4">
        <h2 className="text-page font-semibold">Settings</h2>
      </header>
      <Section title="Pipeline">
        <PipelineStages slug={slug} stageRunners={project.stage_runners} runners={settings.runners} />
      </Section>
      <Section title="Runners">
        <RunnerEditor runners={settings.runners} onSaved={runnersSaved} />
      </Section>
      <TextBoxSection project={project} />
      <StyleGuideSection project={project} />
      <ParserSection project={project} />
      <Section title="Host and access">
        {isHost ? (
          <HostAccess host={settings.host} />
        ) : (
          <p className="text-muted">Host settings and the access token can be changed only on the machine that runs the server.</p>
        )}
      </Section>
    </div>
  )
}

export function SettingsPage({ slug }: { slug: string }) {
  return <SettingsScreen key={slug} slug={slug} />
}
