import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { ApiError, createProject } from '../../services/api'
import type { ProjectIn, ProjectOut } from '../../types'
import { Card } from '../common/Card'
import { primaryButton, secondaryButton } from '../common/buttons'

const inputClass = 'h-8 w-full max-w-lg rounded-control border border-rule bg-surface px-2 text-body'

function Field({
  id,
  label,
  help,
  placeholder,
  value,
  required,
  disabled,
  onChange,
}: {
  id: string
  label: string
  help?: string
  placeholder?: string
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
        placeholder={placeholder}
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

/** Step 1: the create form. `onCreated` gets the project the server made. */
export function NewProjectForm({ onCreated }: { onCreated: (project: ProjectOut) => void }) {
  const [title, setTitle] = useState('')
  const [gamePath, setGamePath] = useState('')
  const [extractedDir, setExtractedDir] = useState('')
  const [gameExe, setGameExe] = useState('')
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!gameExe.trim()) {
      setError('Enter the game exe inside the game folder.')
      return
    }
    const body: ProjectIn = { title: title.trim(), game_path: gamePath.trim() }
    if (extractedDir.trim()) body.extracted_dir = extractedDir.trim()
    if (gameExe.trim()) body.game_exe = gameExe.trim()
    setCreating(true)
    setError(null)
    try {
      onCreated(await createProject(body))
    } catch (err) {
      setError(err instanceof ApiError && err.detail ? err.detail : 'Could not create the project.')
      setCreating(false)
    }
  }

  return (
    <Card as="section" className="p-4">
      <form onSubmit={submit} className="flex flex-col gap-3">
        <Field id="title" label="Title" value={title} required disabled={creating} onChange={setTitle} />
        <Field
          id="game-path"
          label="Game folder"
          help="The folder with the game's .exe and its archives. Your game files are never changed."
          value={gamePath}
          required
          disabled={creating}
          onChange={setGamePath}
        />
        <Field id="game-exe" label="Game exe" help="Inside the game folder, for example game.exe. You can change it later in Settings → Game." value={gameExe} required disabled={creating} onChange={setGameExe} />
        <details>
          <summary className="w-fit cursor-pointer text-indigo">More options</summary>
          <div className="mt-3 flex flex-col gap-3">
            <Field
              id="extracted-dir"
              label="Raw scripts folder"
              placeholder="Leave empty to get them in the next step"
              help="Only for encrypted games. Get the raw scripts first: dump by playing, or extract with GARbro or KrkrExtract."
              value={extractedDir}
              disabled={creating}
              onChange={setExtractedDir}
            />
          </div>
        </details>
        {error && (
          <p role="alert" className="text-crimson">
            {error}
          </p>
        )}
        <div className="flex gap-2">
          <button type="submit" className={primaryButton} disabled={creating}>
            Create project
          </button>
          <Link to="/" className={secondaryButton}>
            Cancel
          </Link>
        </div>
      </form>
    </Card>
  )
}
