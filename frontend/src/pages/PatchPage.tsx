import { useCallback, useContext, useEffect, useRef, useState } from 'react'
import { useAssistantChanges } from '../components/assistant/assistantContext'
import { BuildCard } from '../components/patch/BuildCard'
import { GameCard } from '../components/patch/GameCard'
import { QcErrorsCard } from '../components/patch/QcErrorsCard'
import { actionFailure, buildFailure, type PatchFailure } from '../components/patch/failures'
import { nextStep, type Step } from '../components/patch/nextStep'
import { useLatestReply } from '../components/reference/useLatestReply'
import { EngineContext, HostActionsContext, IsHostContext } from '../context'
import { buildPatch, getReadiness, installPatch, launchGame, uninstallPatch } from '../services/api'
import type { Readiness } from '../types'

const LOOSE_NOTE = 'The patch is installed as loose script files. Check in the game that the translated text shows.'
/** What an install did to the game folder, for the engines where it is more than adding an archive. */
const INSTALL_NOTES: Record<string, string> = {
  bgi: LOOSE_NOTE,
  artemis: LOOSE_NOTE,
  siglus: "The game's Scene.pck was replaced. The original is kept beside it as Scene.pck.tsumugi-orig; Uninstall puts it back.",
  advhd: "The game's script archives were replaced. Each original is kept beside it as <name>.tsumugi-orig; Uninstall puts them back.",
}

type Action = 'build' | 'install' | 'uninstall' | 'launch'
type Failure = PatchFailure & { action: Action }

function PatchScreen({ slug }: { slug: string }) {
  const engine = useContext(EngineContext)
  const isHost = useContext(IsHostContext)
  const hostActions = useContext(HostActionsContext)
  const [readiness, setReadiness] = useState<Readiness | null>(null)
  const [loadFailed, setLoadFailed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState<Failure | null>(null)
  const [note, setNote] = useState<string | null>(null)

  const shownBuild = useRef<string | null>(null)
  const [issue] = useLatestReply(slug)

  const show = useCallback((next: Readiness) => {
    // another build than the one on screen (the assistant's) answers a failed one
    if (next.build.built_at !== shownBuild.current) setFailure((last) => (last?.action === 'build' ? null : last))
    shownBuild.current = next.build.built_at
    setReadiness(next)
  }, [])

  /** Every read goes through here, so an older reply never replaces a newer one. */
  const read = useCallback(() => {
    const apply = issue()
    return getReadiness(slug).then((loaded) => {
      if (apply()) show(loaded)
    })
  }, [slug, issue, show])

  useEffect(() => {
    read().catch(() => setLoadFailed(true))
  }, [read])

  // a read that fails keeps the last state
  useAssistantChanges(() => void read().catch(() => {}))

  /** Runs one action and reads the state after it; `run` returns the state when its reply already carries it. */
  const act = async (action: Action, run: () => Promise<Readiness | void>, fail: (err: unknown) => PatchFailure, done?: string) => {
    setBusy(true)
    setFailure(null)
    setNote(null)
    let next: Readiness | void = undefined
    let failed: Failure | null = null
    try {
      next = await run()
    } catch (err) {
      failed = { ...fail(err), action }
    }
    if (next) {
      issue()() // the reply's state counts as a read issued now
      show(next)
    } else {
      // a read that fails too keeps the last state, and the action's own error is enough
      await read().catch(() => {})
    }
    setFailure(failed)
    setNote(failed ? null : (done ?? null))
    setBusy(false)
  }

  if (loadFailed && !readiness) return <p className="p-5 text-body text-crimson max-[720px]:p-4">Could not load the patch readiness.</p>
  if (!readiness) return null

  const { build, install, errors } = readiness
  const buildFailed = failure?.action === 'build' ? failure : null
  const allowed: Record<Step, boolean> = {
    build: true,
    install: hostActions && build.installable,
    launch: isHost && !!install.exe,
  }
  const next = nextStep(build, install)
  // after a failed build the filled button is its fix (a link in the box's card), or Build when it has none
  const filled: Step | null = buildFailed ? (buildFailed.fix ? null : 'build') : allowed[next] ? next : null

  return (
    <div className="flex min-h-full flex-col gap-3.5 bg-paper p-5 max-[720px]:p-4">
      <h2 className="whitespace-nowrap text-page font-semibold">Patch</h2>
      <div className="@container flex flex-col gap-3.5">
        <div className="grid grid-cols-1 gap-3.5 @min-[760px]:grid-cols-2">
          <BuildCard
            slug={slug}
            readiness={readiness}
            failure={buildFailed}
            busy={busy}
            filled={filled === 'build'}
            onBuild={() =>
              act(
                'build',
                async () => (await buildPatch(slug)).readiness,
                (err) => buildFailure(err, slug, engine),
              )
            }
          />
          <GameCard
            slug={slug}
            readiness={readiness}
            failure={buildFailed ? null : failure}
            note={note}
            busy={busy}
            filled={filled}
            onInstall={() =>
              act(
                'install',
                async () => void (await installPatch(slug)),
                (err) => actionFailure(err, 'The install failed.'),
                INSTALL_NOTES[engine],
              )
            }
            onUninstall={() =>
              act(
                'uninstall',
                async () => void (await uninstallPatch(slug)),
                (err) => actionFailure(err, 'The uninstall failed.'),
                'Patch removed from the game folder.',
              )
            }
            onLaunch={() =>
              act(
                'launch',
                async () => void (await launchGame(slug)),
                (err) => actionFailure(err, 'The game did not start.'),
                'Game launched.',
              )
            }
          />
        </div>
        {errors > 0 && <QcErrorsCard slug={slug} readiness={readiness} />}
      </div>
    </div>
  )
}

export function PatchPage({ slug }: { slug: string }) {
  return <PatchScreen key={slug} slug={slug} />
}
