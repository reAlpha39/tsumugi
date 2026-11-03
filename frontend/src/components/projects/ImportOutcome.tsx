import { useEffect, useState, type JSX } from 'react'
import { Link } from 'react-router'
import { getFiles, getProject } from '../../services/api'
import type { ProjectOut } from '../../types'
import { Card } from '../common/Card'
import { dangerButton, primaryButton, secondaryButton } from '../common/buttons'
import { DeleteDialog } from './DeleteDialog'

type Loaded = { lines: number; files: number } | 'error' | null

/** Step 3 of the new-project page: what happened to the import, and the way on. `project` is the one the page created. */
export function ImportOutcome({
  project,
  state,
  unreadable,
  onDeleted,
}: {
  project: ProjectOut | null
  state: 'waiting' | 'imported' | 'failed'
  unreadable: string[]
  onDeleted: () => void
}): JSX.Element {
  if (state === 'waiting' || !project) return <p className="text-muted">Ready once the raw scripts are imported.</p>
  if (state === 'failed') return <Failed project={project} onDeleted={onDeleted} />
  return <Imported slug={project.id} unreadable={unreadable} />
}

function Imported({ slug, unreadable }: { slug: string; unreadable: string[] }): JSX.Element {
  const [loaded, setLoaded] = useState<Loaded>(null)
  useEffect(() => {
    let current = true
    Promise.all([getProject(slug), getFiles(slug)]).then(
      ([p, f]) => current && setLoaded({ lines: p.progress.total, files: f.length }),
      () => current && setLoaded('error'),
    )
    return () => {
      current = false
    }
  }, [slug])

  return (
    <Card className="flex flex-col gap-3 p-4">
      {loaded === 'error' && <p className="text-crimson">Could not load the project.</p>}
      {loaded && loaded !== 'error' && (
        <p className="flex flex-wrap items-baseline gap-x-3">
          <span className="text-page font-semibold">{`${loaded.lines.toLocaleString('en-GB')} lines`}</span>
          <span className="text-muted">{`from ${loaded.files.toLocaleString('en-GB')} files`}</span>
        </p>
      )}
      {unreadable.length > 0 && (
        <div role="status" className="rounded-card border border-ochre/20 bg-ochre-tint px-4 py-3 text-meta text-ochre-ink">
          <p>
            {`${unreadable.length} ${unreadable.length === 1 ? 'script' : 'scripts'} could not be read. `}
            {unreadable.length === 1 ? 'Its lines are' : 'Their lines are'} not imported:
          </p>
          <ul className="mt-1 flex flex-col">
            {unreadable.map((name) => (
              <li key={name}>{name}</li>
            ))}
          </ul>
        </div>
      )}
      <p className="text-muted">Overview shows what to set up before the first run: the text box size, characters and a glossary.</p>
      <div className="flex flex-wrap gap-2">
        <Link to={`/p/${slug}/overview`} className={primaryButton}>Open project</Link>
        <Link to="/" className={secondaryButton}>Back to projects</Link>
      </div>
    </Card>
  )
}

function Failed({ project, onDeleted }: { project: ProjectOut; onDeleted: () => void }): JSX.Element {
  const [deleting, setDeleting] = useState(false)
  return (
    <Card className="flex flex-col gap-3 p-4">
      <p className="font-medium">{`The project ${project.id} was created, but it has no lines yet.`}</p>
      <p className="text-muted">
        Try another way above. You can also leave now and get the raw scripts later in the project&apos;s Settings, under Game.
      </p>
      <div className="flex flex-wrap gap-2">
        <Link to={`/p/${project.id}/overview`} className={secondaryButton}>Open project anyway</Link>
        <button type="button" className={dangerButton} onClick={() => setDeleting(true)}>Delete project…</button>
      </div>
      {deleting && <DeleteDialog project={project} onCancel={() => setDeleting(false)} onDeleted={onDeleted} />}
    </Card>
  )
}
