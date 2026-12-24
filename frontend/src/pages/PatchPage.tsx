import { Check, CheckCheck, CircleAlert, Diamond, Flag, Minus, type LucideIcon } from 'lucide-react'
import { useContext, useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { BusyButton } from '../components/common/BusyButton'
import { Card } from '../components/common/Card'
import { primaryButton, secondaryButton } from '../components/common/buttons'
import { detailMessage } from '../components/common/errors'
import { LAN_HINT, LAUNCH_HOST_ONLY } from '../components/common/hostActions'
import { EngineContext, HostActionsContext, IsHostContext, extractsByJob, importsDirectly } from '../context'
import { ApiError, buildPatch, getReadiness, installPatch, launchGame, uninstallPatch } from '../services/api'
import type { Readiness } from '../types'

const HOST_ONLY = 'host only'
const NO_EXE = 'set the game executable first'
const link = 'text-indigo underline'
/** The engines whose install is loose script files in the game folder rather than one archive. */
const LOOSE_SCRIPTS = new Set(['bgi', 'artemis'])

/** What the backend's build answers mean, in words for the person. */
function buildError(err: unknown, slug: string, engine: string): ReactNode {
  if (err instanceof ApiError && err.detail === 'stale') {
    const file = (err.body as { file?: unknown }).file
    const where = typeof file === 'string' ? ` Changed file: ${file}.` : ''
    // a game whose scripts come from a job has no Re-import: its extraction job reads the scripts again and imports them
    const byJob = extractsByJob(engine)
    const again = byJob && !importsDirectly(engine) ? 'Extract' : 'Import'
    return (
      <>
        {`Settings changed since import: ${again.toLowerCase()} again first.${where} `}
        <Link to={`/p/${slug}/settings/game#${byJob ? 'get-scripts' : 'reimport'}`} className={link}>
          {`${again} again`}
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
      <Link to={`/p/${slug}/settings/game`} className={link}>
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
  detail?: ReactNode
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
          {`${needs_you} still in triage. They ship as the agent's current version. `}
          <Link to={`/p/${slug}/triage`} className="text-indigo underline">
            Triage
          </Link>
        </>
      ),
    },
    {
      key: 'errors',
      count: errors,
      icon: CircleAlert,
      bar: 'bg-crimson',
      text: `${errors} ${errors === 1 ? 'error' : 'errors'}. They ship as the original Japanese.`,
      detail: errorLinesList(readiness, slug),
    },
    { key: 'untranslated', count: total - translated, icon: Minus, bar: 'bg-rule', text: `${total - translated} untranslated` },
  ]
}

function errorLinesList({ errors, error_lines }: Readiness, slug: string): ReactNode {
  if (error_lines.length === 0) return null
  return (
    <ul className="mt-1 flex flex-col gap-0.5 pl-[22px]">
      {error_lines.map(({ id, file, label }) => (
        <li key={id}>
          <Link to={`/p/${slug}/lines?line=${id}`} className="text-indigo underline">
            {`#${id}`}
          </Link>
          <span className="text-muted [overflow-wrap:anywhere]">{` ${file} · ${label}`}</span>
        </li>
      ))}
      {errors > error_lines.length && <li className="text-muted">{`and ${errors - error_lines.length} more`}</li>}
    </ul>
  )
}

/** The Build and Install outcomes' note on lines that went out as the original Japanese. */
function leftOutNote(count: number | undefined): ReactNode {
  if (!count) return null
  const subject = count === 1 ? '1 line has' : `${count} lines have`
  return (
    <span className="mt-2 block text-muted">{`${subject} QC errors and ship${count === 1 ? 's' : ''} as the original Japanese.`}</span>
  )
}

/** The Build outcome's note on BGI messages drawn at a smaller font because a message under their `_Font` call did not fit. */
function fontLoweredNote(count: number | undefined): ReactNode {
  if (!count) return null
  return (
    <span className="mt-2 block text-muted">{`${count === 1 ? '1 message is' : `${count} messages are`} drawn at a smaller font so the text fits the box.`}</span>
  )
}

function WhatShips({ readiness, slug }: { readiness: Readiness; slug: string }) {
  const items = shares(readiness, slug)
  // The counts can overlap (a line with an error can also be in triage), so the bar is scaled to whichever is larger.
  const scale = Math.max(readiness.total, items.reduce((sum, item) => sum + item.count, 0))
  return (
    <Card as="section" aria-labelledby="what-ships" className="px-5 py-4">
      <h3 id="what-ships" className="mb-2 text-pane font-semibold">
        What ships
      </h3>
      <ul className="flex flex-col gap-1">
        {items.map(({ key, icon: Icon, text, detail }) => (
          <li key={key}>
            <div className="flex items-center gap-2">
              <Icon size={14} aria-hidden="true" className="shrink-0 text-muted" />
              <span>{text}</span>
            </div>
            {detail}
          </li>
        ))}
      </ul>
      <div aria-hidden="true" className="mt-3 flex h-2 overflow-hidden rounded-control bg-paper">
        {scale > 0 &&
          items.map(({ key, count, bar }) => <div key={key} className={bar} style={{ width: `${(count / scale) * 100}%` }} />)}
      </div>
    </Card>
  )
}

type Outcome = { kind: 'ok'; message: ReactNode } | { kind: 'error'; message: ReactNode }

/** Readiness, the build, and the install, uninstall and launch actions for one project. Install and uninstall follow the
 * host-actions switch; launch stays on the host. */
function PatchScreen({ slug }: { slug: string }) {
  const engine = useContext(EngineContext)
  const isHost = useContext(IsHostContext)
  const hostActions = useContext(HostActionsContext)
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

  const act = async (run: () => Promise<ReactNode>, fail: (err: unknown) => ReactNode) => {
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
      return (
        <>
          {built.patch}
          {leftOutNote(built.readiness.errors)}
          {fontLoweredNote(built.font_lowered)}
        </>
      )
    }, (err) => buildError(err, slug, engine))
  const hostAction = (run: () => Promise<string>, failure: string) => act(run, (err) => detailMessage(err, failure))
  // A BGI or Artemis install is loose scripts rather than an archive, which the engine may or may not pick up: say so
  // plainly. A Siglus install replaces the game's own Scene.pck, so say where the original went.
  const install = () =>
    act(async () => {
      const installed = await installPatch(slug)
      return (
        <>
          {`Installed as ${installed.name}`}
          {leftOutNote(installed.errors_left_out)}
          {LOOSE_SCRIPTS.has(engine) && (
            <span className="mt-2 block text-muted">
              The patch is installed as loose script files. Check in the game that the translated text shows.
            </span>
          )}
          {engine === 'siglus' && (
            <span className="mt-2 block text-muted">
              {"The game's Scene.pck was replaced. The original is kept beside it as Scene.pck.tsumugi-orig; Uninstall puts it back."}
            </span>
          )}
          {engine === 'advhd' && (
            <span className="mt-2 block text-muted">
              {"The game's script archives were replaced. Each original is kept beside it as <name>.tsumugi-orig; Uninstall puts them back."}
            </span>
          )}
        </>
      )
    }, (err) => detailMessage(err, 'The install failed.'))

  if (loadFailed) return <p className="p-5 text-body text-crimson max-[720px]:p-4">Could not load the patch readiness.</p>
  if (!readiness) return null
  const gate = (allowed: boolean) => ({ disabled: !allowed || busy, title: allowed ? undefined : HOST_ONLY })
  const actionProps = gate(hostActions)
  const launchProps = gate(isHost)
  return (
    <div className="flex min-h-full flex-col gap-3.5 bg-paper p-5 max-[720px]:p-4">
      <h2 className="whitespace-nowrap text-page font-semibold">Patch</h2>
      <WhatShips readiness={readiness} slug={slug} />
      <Card as="section" aria-labelledby="build-install" className="px-5 py-4">
        <h3 id="build-install" className="mb-2 text-pane font-semibold">
          Build and install
        </h3>
        <div className="flex flex-wrap gap-2">
          <BusyButton className={primaryButton} disabled={busy} onClick={() => build()}>
            Build
          </BusyButton>
          <BusyButton className={secondaryButton} {...actionProps} onClick={() => install()}>
            Install
          </BusyButton>
          <BusyButton
            className={secondaryButton}
            {...actionProps}
            onClick={() =>
              hostAction(async () => {
                await uninstallPatch(slug)
                return 'Patch removed from the game folder.'
              }, 'The uninstall failed.')
            }
          >
            Uninstall
          </BusyButton>
          <BusyButton
            className={secondaryButton}
            {...launchProps}
            onClick={() =>
              act(async () => {
                await launchGame(slug)
                return 'Game launched.'
              }, (err) => launchError(err, slug))
            }
          >
            Launch
          </BusyButton>
        </div>
        {!hostActions && (
          <p className="mt-2 text-muted">
            Install, uninstall and launch work only on the machine that runs the server. {LAN_HINT}
          </p>
        )}
        {hostActions && !isHost && <p className="mt-2 text-muted">{LAUNCH_HOST_ONLY}</p>}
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
      </Card>
    </div>
  )
}

export function PatchPage({ slug }: { slug: string }) {
  return <PatchScreen key={slug} slug={slug} />
}
