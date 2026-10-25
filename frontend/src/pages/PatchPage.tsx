import { Check, CheckCheck, CircleAlert, Diamond, Flag, Minus, type LucideIcon } from 'lucide-react'
import { useContext, useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { primaryButton, secondaryButton } from '../components/common/buttons'
import { detailMessage } from '../components/common/errors'
import { IsHostContext } from '../context'
import { ApiError, buildPatch, getReadiness, installPatch, launchGame, uninstallPatch } from '../services/api'
import type { Readiness } from '../types'

const HOST_ONLY = 'host only'
const NO_EXE = 'set the game executable first'
const link = 'text-indigo underline'

/** What the backend's build answers mean, in words for the person. */
function buildError(err: unknown, slug: string): ReactNode {
  if (err instanceof ApiError && err.detail === 'stale') {
    const file = (err.body as { file?: unknown }).file
    const where = typeof file === 'string' ? ` Changed file: ${file}.` : ''
    return (
      <>
        {`Settings changed since import: import again first.${where} `}
        <Link to={`/p/${slug}/settings#reimport`} className={link}>
          Import again
        </Link>
      </>
    )
  }
  if (err instanceof ApiError && err.detail === 'nothing_to_export') {
    return 'Nothing is translated yet, so there is nothing to build.'
  }
  return detailMessage(err, 'The build failed.')
}

function launchError(err: unknown, slug: string): ReactNode {
  if (!(err instanceof ApiError && err.detail === NO_EXE)) return detailMessage(err, 'The game did not start.')
  return (
    <>
      {'Set the game executable first. '}
      <Link to={`/p/${slug}/settings#game`} className={link}>
        Game settings
      </Link>
    </>
  )
}

interface Share {
  key: string
  count: number
  icon: LucideIcon
  bar: string
  text: ReactNode
}

function shares(readiness: Readiness, slug: string): Share[] {
  const { total, translated, accepted, reviewed, approved, needs_you, errors } = readiness
  return [
    { key: 'accepted', count: accepted, icon: Check, bar: 'bg-moss', text: `${accepted} accepted by the pipeline` },
    { key: 'reviewed', count: reviewed, icon: Diamond, bar: 'bg-indigo-solid/60', text: `${reviewed} edited by you` },
    { key: 'approved', count: approved, icon: CheckCheck, bar: 'bg-indigo-solid', text: `${approved} approved by you` },
    {
      key: 'needs',
      count: needs_you,
      icon: Flag,
      bar: 'bg-ochre',
      text: (
        <>
          {`${needs_you} still need you. They ship as the agent's current version. `}
          <Link to={`/p/${slug}/needs-you`} className="text-indigo underline">
            Needs you
          </Link>
        </>
      ),
    },
    { key: 'errors', count: errors, icon: CircleAlert, bar: 'bg-crimson', text: `${errors} errors. They ship as the original Japanese.` },
    { key: 'untranslated', count: total - translated, icon: Minus, bar: 'bg-rule', text: `${total - translated} untranslated` },
  ]
}

function WhatShips({ readiness, slug }: { readiness: Readiness; slug: string }) {
  const items = shares(readiness, slug)
  // The counts can overlap (a line with an error can also need you), so the bar is scaled to whichever is larger.
  const scale = Math.max(readiness.total, items.reduce((sum, item) => sum + item.count, 0))
  return (
    <section aria-labelledby="what-ships" className="border-b border-rule px-6 py-4">
      <h3 id="what-ships" className="mb-2 text-pane font-semibold">
        What ships
      </h3>
      <ul className="flex flex-col gap-1">
        {items.map(({ key, icon: Icon, text }) => (
          <li key={key} className="flex items-center gap-2">
            <Icon size={14} aria-hidden="true" className="shrink-0 text-muted" />
            <span>{text}</span>
          </li>
        ))}
      </ul>
      <div aria-hidden="true" className="mt-3 flex h-2 overflow-hidden rounded-control bg-paper">
        {scale > 0 &&
          items.map(({ key, count, bar }) => <div key={key} className={bar} style={{ width: `${(count / scale) * 100}%` }} />)}
      </div>
    </section>
  )
}

type Outcome = { kind: 'ok'; message: string } | { kind: 'error'; message: ReactNode }

/** Readiness, the build, and the host-only install, uninstall and launch actions for one project. */
function PatchScreen({ slug }: { slug: string }) {
  const isHost = useContext(IsHostContext)
  const [readiness, setReadiness] = useState<Readiness | null>(null)
  const [loadFailed, setLoadFailed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [outcome, setOutcome] = useState<Outcome | null>(null)

  useEffect(() => {
    let current = true
    getReadiness(slug).then(
      (loaded) => current && setReadiness(loaded),
      () => current && setLoadFailed(true),
    )
    return () => {
      current = false
    }
  }, [slug])

  const act = async (run: () => Promise<string>, fail: (err: unknown) => ReactNode) => {
    setBusy(true)
    setOutcome(null)
    try {
      setOutcome({ kind: 'ok', message: await run() })
    } catch (err) {
      setOutcome({ kind: 'error', message: fail(err) })
    } finally {
      setBusy(false)
    }
  }

  const build = () =>
    act(async () => {
      const built = await buildPatch(slug)
      setReadiness(built.readiness)
      return built.patch
    }, (err) => buildError(err, slug))
  const hostAction = (run: () => Promise<string>, failure: string) => act(run, (err) => detailMessage(err, failure))

  if (loadFailed) return <p className="p-6 text-body text-crimson">Could not load the patch readiness.</p>
  if (!readiness) return null
  const hostProps = { disabled: !isHost || busy, title: isHost ? undefined : HOST_ONLY }
  return (
    <div className="h-full bg-surface">
      <header className="border-b border-rule px-6 py-4">
        <h2 className="text-page font-semibold">Patch</h2>
      </header>
      <WhatShips readiness={readiness} slug={slug} />
      <section aria-labelledby="build-install" className="px-6 py-4">
        <h3 id="build-install" className="mb-2 text-pane font-semibold">
          Build and install
        </h3>
        <div className="flex flex-wrap gap-2">
          <button type="button" className={primaryButton} disabled={busy} onClick={() => void build()}>
            Build
          </button>
          <button
            type="button"
            className={secondaryButton}
            {...hostProps}
            onClick={() => void hostAction(async () => `Installed as ${(await installPatch(slug)).name}`, 'The install failed.')}
          >
            Install
          </button>
          <button
            type="button"
            className={secondaryButton}
            {...hostProps}
            onClick={() =>
              void hostAction(async () => {
                await uninstallPatch(slug)
                return 'Patch removed from the game folder.'
              }, 'The uninstall failed.')
            }
          >
            Uninstall
          </button>
          <button
            type="button"
            className={secondaryButton}
            {...hostProps}
            onClick={() =>
              void act(async () => {
                await launchGame(slug)
                return 'Game launched.'
              }, (err) => launchError(err, slug))
            }
          >
            Launch
          </button>
        </div>
        {!isHost && (
          <p className="mt-2 text-muted">Install, uninstall and launch work only on the machine that runs the server.</p>
        )}
        {outcome?.kind === 'ok' && (
          <p role="status" className="mt-3">
            {outcome.message}
          </p>
        )}
        {outcome?.kind === 'error' && (
          <p role="alert" className="mt-3 text-crimson">
            {outcome.message}
          </p>
        )}
      </section>
    </div>
  )
}

export function PatchPage({ slug }: { slug: string }) {
  return <PatchScreen key={slug} slug={slug} />
}
