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
import { NoticeBox } from '../components/common/NoticeBox'
import { showError, showSuccess } from '../components/common/toast'

type Action = 'build' | 'install' | 'uninstall' | 'launch'
type Failure = PatchFailure & { action: Action }

const DONE: Record<Action, string> = { build: 'Patch built.', install: 'Patch installed.', uninstall: 'Patch uninstalled.', launch: 'Game started.' }
const FAILED: Record<Action, string> = { build: 'The build failed.', install: 'The install failed.', uninstall: 'The uninstall failed.', launch: 'The game did not start.' }

function PatchScreen({ slug }: { slug: string }) {
  const engine = useContext(EngineContext)
  const isHost = useContext(IsHostContext)
  const hostActions = useContext(HostActionsContext)
  const [readiness, setReadiness] = useState<Readiness | null>(null)
  const [loadFailed, setLoadFailed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState<Failure | null>(null)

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
  const act = async (action: Action, run: () => Promise<Readiness | void>, fail: (err: unknown) => PatchFailure) => {
    setBusy(true)
    setFailure(null)
    let next: Readiness | void = undefined
    let failed: Failure | null = null
    try {
      next = await run()
      showSuccess(DONE[action])
    } catch (err) {
      failed = { ...fail(err), action }
      showError(FAILED[action]) // the card holds the reason and its fix
    }
    if (next) {
      issue()() // the reply's state counts as a read issued now
      show(next)
    } else {
      // a read that fails too keeps the last state, and the action's own error is enough
      await read().catch(() => {})
    }
    setFailure(failed)
    setBusy(false)
  }

  if (loadFailed && !readiness) return <div className="p-5 max-[720px]:p-4"><NoticeBox tone="error">Could not load the patch readiness.</NoticeBox></div>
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
            busy={busy}
            filled={filled}
            onInstall={() =>
              act(
                'install',
                async () => void (await installPatch(slug)),
                (err) => actionFailure(err, FAILED.install),
              )
            }
            onUninstall={() =>
              act(
                'uninstall',
                async () => void (await uninstallPatch(slug)),
                (err) => actionFailure(err, FAILED.uninstall),
              )
            }
            onLaunch={() =>
              act(
                'launch',
                async () => void (await launchGame(slug)),
                (err) => actionFailure(err, FAILED.launch),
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
