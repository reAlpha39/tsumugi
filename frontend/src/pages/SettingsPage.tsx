import { useContext, useEffect, useState, type ReactNode } from 'react'
import { primaryButton } from '../components/common/buttons'
import { detailMessage } from '../components/common/errors'
import { GetScriptsPanel } from '../components/projects/GetScriptsPanel'
import { ImportPanel } from '../components/projects/ImportPanel'
import { CharactersSection } from '../components/settings/CharactersSection'
import { GlossaryEditor } from '../components/settings/GlossaryEditor'
import { HostAccess } from '../components/settings/HostAccess'
import { PipelineStages } from '../components/settings/PipelineStages'
import { RunnerEditor } from '../components/settings/RunnerEditor'
import { IsHostContext, useShellRefresh } from '../context'
import { getProject, getSettings, updateGame, updateProject } from '../services/api'
import type { ProjectOut, RunnerView, SettingsOut } from '../types'

const input = 'h-8 w-28 rounded-control border border-rule bg-surface px-2 text-body'
const pathInput = 'h-8 w-full rounded-control border border-rule bg-surface px-2 text-body'
const textarea = 'w-full max-w-3xl rounded-control border border-rule bg-surface p-2 text-body'

// The parser settings that decide where messages start and end; the lines only follow them after a re-import.
const REGION_SETTINGS: [key: string, words: string][] = [
  ['boundary_tags', 'boundary tags'],
  ['skip_blocks', 'skip blocks'],
  ['speaker_pattern', 'speaker pattern'],
  ['speaker_tag', 'speaker tag'],
  ['choice_pairs', 'choice pairs'],
  ['text_attrs', 'text attributes'],
]

/** The region-shaping settings that differ, in words: "boundary tags and skip blocks". */
function regionChanges(before: Record<string, unknown>, after: Record<string, unknown>): string | null {
  const differs = (a: unknown, b: unknown) => JSON.stringify(a) !== JSON.stringify(b)
  const ruby = (config: Record<string, unknown>) => (config.tag_classes as { ruby?: unknown } | undefined)?.ruby
  const words = REGION_SETTINGS.filter(([key]) => differs(before[key], after[key])).map(([, w]) => w)
  if (differs(ruby(before), ruby(after))) words.push('ruby tag class')
  if (!words.length) return null
  return words.length === 1 ? words[0] : `${words.slice(0, -1).join(', ')} and ${words.at(-1)}`
}

function Section({ id, title, children }: { id?: string; title: string; children: ReactNode }) {
  return (
    <section id={id} className="border-b border-rule px-6 py-4">
      <h3 className="mb-2 text-pane font-semibold">{title}</h3>
      {children}
    </section>
  )
}

/** Saves a piece of the project. `save` reports the saved project; `fail` shows a reason the page itself found. */
function useProjectSave() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)

  const save = async (send: () => Promise<ProjectOut>): Promise<ProjectOut | null> => {
    setBusy(true)
    setError(null)
    setSaved(false)
    try {
      const project = await send()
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

interface SaveRowProps {
  label: string
  state: ReturnType<typeof useProjectSave>
  onSave: () => void
  /** Said after "Saved.", e.g. that a re-import is needed. */
  note?: string | null
}

function SaveRow({ label, state, onSave, note }: SaveRowProps) {
  return (
    <div className="mt-2">
      <div className="flex items-center gap-3">
        <button type="button" className={primaryButton} disabled={state.busy} onClick={onSave}>
          {label}
        </button>
        {state.saved && <span role="status">{note ? `Saved. ${note}` : 'Saved'}</span>}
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
  const state = useProjectSave()
  const [chars, setChars] = useState(String(project.chars_per_line))
  const [lines, setLines] = useState(String(project.lines_per_box))

  const onSave = () => {
    const chars_per_line = Number(chars)
    const lines_per_box = Number(lines)
    if (![chars_per_line, lines_per_box].every((n) => Number.isInteger(n) && n >= 1)) {
      state.fail('Both sizes must be whole numbers of at least 1.')
      return
    }
    void state.save(() => updateProject(project.id, { chars_per_line, lines_per_box }))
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
  const state = useProjectSave()
  const [text, setText] = useState(project.style_guide)
  const onSave = () => void state.save(() => updateProject(project.id, { style_guide: text }))
  return (
    <Section title="Style guide">
      <textarea aria-label="Style guide" rows={6} className={textarea} value={text} onChange={(e) => setText(e.target.value)} />
      <SaveRow label="Save style guide" state={state} onSave={onSave} />
    </Section>
  )
}

function Path({ id, label, help, value, onChange }: { id: string; label: string; help?: string; value: string; onChange: (value: string) => void }) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-meta text-muted">
        {label}
      </label>
      <input id={id} className={pathInput} value={value} onChange={(e) => onChange(e.target.value)} />
      {help && <p className="text-meta text-muted">{help}</p>}
    </div>
  )
}

/** Where the game and its scripts are. Host only: these are paths the server reads and runs. */
function GameSection({ project }: { project: ProjectOut }) {
  const isHost = useContext(IsHostContext)
  const state = useProjectSave()
  const [gamePath, setGamePath] = useState(project.game_path)
  const [extracted, setExtracted] = useState(project.extracted_dir ?? '')
  const [exe, setExe] = useState(project.game_exe ?? '')
  const [current, setCurrent] = useState(project) // as last saved
  const [moved, setMoved] = useState(false)

  const onSave = async () => {
    const body = { game_path: gamePath.trim(), extracted_dir: extracted.trim() || null, game_exe: exe.trim() || null }
    const saved = await state.save(() => updateGame(project.id, body))
    if (!saved) return
    setMoved(saved.game_path !== current.game_path || saved.extracted_dir !== current.extracted_dir)
    setCurrent(saved)
  }

  return (
    <Section id="game" title="Game">
      {isHost ? (
        <>
          <div className="flex max-w-xl flex-col gap-3">
            <Path id="game-path" label="Game folder" value={gamePath} onChange={setGamePath} />
            <Path
              id="extracted-dir"
              label="Extracted scripts folder"
              help="Only for encrypted games. Get the scripts first: dump by playing, or extract with GARbro or KrkrExtract."
              value={extracted}
              onChange={setExtracted}
            />
            <Path id="game-exe" label="Game exe" help="Inside the game folder. Launch starts it." value={exe} onChange={setExe} />
          </div>
          <SaveRow
            label="Save game"
            state={state}
            onSave={() => void onSave()}
            note={moved ? 'Import again below to read the scripts from the new folder.' : null}
          />
        </>
      ) : (
        <p className="text-muted">The game folders can be changed only on the machine that runs the server.</p>
      )}
    </Section>
  )
}

function ParserSection({ project }: { project: ProjectOut }) {
  const state = useProjectSave()
  const [text, setText] = useState(JSON.stringify(project.parser_config, null, 2))
  const [current, setCurrent] = useState(project.parser_config) // as last saved
  const [reimport, setReimport] = useState<string | null>(null)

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
    const saved = await state.save(() => updateProject(project.id, { parser_config: parsed as Record<string, unknown> }))
    if (!saved) return
    setText(JSON.stringify(saved.parser_config, null, 2))
    const changed = regionChanges(current, saved.parser_config)
    setReimport(changed && `Import again below to apply the new ${changed}.`)
    setCurrent(saved.parser_config)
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
      <p className="mt-1 text-muted">
        Boundary tags, skip blocks, the speaker pattern and tag, choice pairs, text attributes and the ruby tag class take
        effect after a re-import.
      </p>
      <SaveRow label="Save parser" state={state} onSave={() => void onSave()} note={reimport} />
    </Section>
  )
}

/** The script import again, after the game folders or the parser settings changed. */
function ReimportSection({ slug, onImported }: { slug: string; onImported: () => void }) {
  return (
    <Section id="reimport" title="Re-import">
      <p className="mb-3 text-muted">Reads the game&apos;s scripts again with the folders and parser settings above.</p>
      <ImportPanel slug={slug} onImported={onImported} />
    </Section>
  )
}

/** Gets the scripts of an encrypted game out of its archives, then imports them. Host only: it starts the game. */
function GetScriptsSection({ slug, onImported }: { slug: string; onImported: () => void }) {
  const isHost = useContext(IsHostContext)
  return (
    <Section id="get-scripts" title="Get the scripts">
      {isHost ? (
        <>
          <p className="mb-3 text-muted">For encrypted games. The scripts are imported as soon as you have them.</p>
          <GetScriptsPanel slug={slug} onImported={onImported} />
        </>
      ) : (
        <p className="text-muted">Getting the scripts works only on the machine that runs the server.</p>
      )}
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
  const refreshShell = useShellRefresh() // the nav rail's counts follow an import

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

  // An import, and a dump above all, can change the project's extracted folder. Read it again so the Game section
  // does not keep, and on its next save clear, the old one.
  const imported = () => {
    refreshShell()
    getProject(slug).then(
      (project) => setLoaded((prev) => prev && { ...prev, project }),
      () => {}, // the Game section then keeps showing the old folder until the page is opened again
    )
  }

  // A link such as settings#reimport lands on its section once the page has loaded.
  const ready = loaded !== null
  useEffect(() => {
    if (ready && location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView()
  }, [ready])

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
      <Section title="Characters">
        <CharactersSection slug={slug} vndbId={project.vndb_id} />
      </Section>
      <Section title="Glossary">
        <GlossaryEditor slug={slug} />
      </Section>
      <p className="border-b border-rule px-6 py-3 text-muted">
        Characters and terms apply to chunks sent from now on. Lines already drafted keep their text until you draft them again.
      </p>
      <TextBoxSection project={project} />
      <StyleGuideSection project={project} />
      <GameSection key={project.extracted_dir ?? ''} project={project} />
      <ParserSection project={project} />
      <ReimportSection slug={slug} onImported={imported} />
      <GetScriptsSection slug={slug} onImported={imported} />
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
