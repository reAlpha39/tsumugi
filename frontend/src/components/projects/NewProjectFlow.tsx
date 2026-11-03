import { useContext, useState, type FormEvent, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router'
import { EngineContext, HostActionsContext, extractsByJob } from '../../context'
import { ApiError, createProject } from '../../services/api'
import type { ProjectIn } from '../../types'
import { LAN_HINT } from '../common/hostActions'
import { GetScriptsPanel } from './GetScriptsPanel'
import { buttonClass, ImportPanel } from './ImportPanel'

const inputClass = 'h-8 w-full max-w-lg rounded-control border border-rule bg-surface px-2 text-body'

function Field({
  id,
  label,
  help,
  value,
  required,
  disabled,
  onChange,
}: {
  id: string
  label: string
  help?: string
  value: string
  required?: boolean
  disabled: boolean
  onChange: (value: string) => void
}) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="font-medium">
        {label}
      </label>
      <input
        id={id}
        className={inputClass}
        value={value}
        required={required}
        disabled={disabled}
        aria-describedby={help ? `${id}-help` : undefined}
        onChange={(e) => onChange(e.target.value)}
      />
      {help && (
        <p id={`${id}-help`} className="text-meta text-muted">
          {help}
        </p>
      )}
    </div>
  )
}

function Step({ number, title, children }: { number: number; title: string; children: ReactNode }) {
  return (
    <li className="flex gap-4 border-t border-rule py-4">
      <span className="w-6 text-pane font-semibold text-indigo" aria-hidden="true">
        {number}
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-3">
        <h3 className="text-pane font-semibold">
          <span className="sr-only">Step {number}: </span>
          {title}
        </h3>
        {children}
      </div>
    </li>
  )
}

export function NewProjectFlow() {
  const hostActions = useContext(HostActionsContext)
  const navigate = useNavigate()
  const [title, setTitle] = useState('')
  const [gamePath, setGamePath] = useState('')
  const [extractedDir, setExtractedDir] = useState('')
  const [gameExe, setGameExe] = useState('')
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [slug, setSlug] = useState<string | null>(null)
  const [engine, setEngine] = useState('')
  const [importFailed, setImportFailed] = useState(false)
  const [droppedScripts, setDroppedScripts] = useState(false)

  if (!hostActions) {
    return (
      <section aria-labelledby="new-project">
        <h2 id="new-project" className="text-pane font-semibold">
          New project
        </h2>
        <p className="mt-2 text-muted">Creating projects works only on the PC running Game Translator. {LAN_HINT}</p>
      </section>
    )
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    const body: ProjectIn = { title: title.trim(), game_path: gamePath.trim() }
    if (extractedDir.trim()) body.extracted_dir = extractedDir.trim()
    if (gameExe.trim()) body.game_exe = gameExe.trim()
    setCreating(true)
    setError(null)
    try {
      const created = await createProject(body)
      setEngine(created.engine)
      setSlug(created.id)
    } catch (err) {
      setError(err instanceof ApiError && err.detail ? err.detail : 'Could not create the project.')
      setCreating(false)
    }
  }

  return (
    <section aria-labelledby="new-project">
      <h2 id="new-project" className="text-pane font-semibold">
        New project
      </h2>
      <form onSubmit={submit}>
        <ol className="mt-2">
          <Step number={1} title="Point at the game">
            <Field id="title" label="Title" value={title} required disabled={creating} onChange={setTitle} />
            <Field
              id="game-path"
              label="Game folder"
              help="The folder with the game's .exe and its archives"
              value={gamePath}
              required
              disabled={creating}
              onChange={setGamePath}
            />
            <Field
              id="extracted-dir"
              label="Raw scripts folder (optional)"
              help="Only for encrypted games. Get the raw scripts first: dump by playing, or extract with GARbro or KrkrExtract."
              value={extractedDir}
              disabled={creating}
              onChange={setExtractedDir}
            />
            <Field id="game-exe" label="Game exe (optional)" value={gameExe} disabled={creating} onChange={setGameExe} />
          </Step>
          <Step number={2} title="Import and prepare">
            <p className="text-muted">
              The game's raw scripts are read and split into lines. Your game files are never changed.
            </p>
            {slug && extractsByJob(engine) && (
              // This page is outside the project shell, so the panel is told the engine here.
              <EngineContext.Provider value={engine}>
                <GetScriptsPanel
                  slug={slug}
                  autoStart
                  onImported={(summary) => {
                    // Leaving now would hide the list of scripts that were dropped.
                    if (summary.unreadable?.length) setDroppedScripts(true)
                    else navigate(`/p/${slug}/overview`)
                  }}
                />
              </EngineContext.Provider>
            )}
            {slug && droppedScripts && (
              <p>
                <Link to={`/p/${slug}/overview`} className="text-indigo underline">
                  Open the project overview
                </Link>
              </p>
            )}
            {slug && !extractsByJob(engine) && (
              <ImportPanel
                slug={slug}
                autoStart
                onImported={() => navigate(`/p/${slug}/overview`)}
                onFailed={() => setImportFailed(true)}
              />
            )}
            {slug && !extractsByJob(engine) && importFailed && (
              <p>
                {'The project was created, but its raw scripts were not imported. '}
                <Link to={`/p/${slug}/settings/game`} className="text-indigo underline">
                  Open its settings
                </Link>
                {' to change the game folders, then import again there.'}
              </p>
            )}
          </Step>
          <Step number={3} title="Run the pipeline">
            <p className="text-muted">
              Translate the lines, then triage the ones the agents hold back.
            </p>
          </Step>
        </ol>
        {error && (
          <p role="alert" className="mb-3 text-crimson">
            {error}
          </p>
        )}
        <button type="submit" className={buttonClass} disabled={creating}>
          Create project and import
        </button>
      </form>
    </section>
  )
}
