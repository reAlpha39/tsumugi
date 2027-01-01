import { Activity, useCallback, useEffect, useRef, useState, type JSX } from 'react'
import { NoticeBox } from '../components/common/NoticeBox'
import { useBlocker } from 'react-router'
import { useAssistantChanges } from '../components/assistant/assistantContext'
import { ActivityPill } from '../components/reference/ActivityPill'
import { AuditTab } from '../components/reference/AuditTab'
import { GlossaryTab } from '../components/reference/GlossaryTab'
import { CharactersTab } from '../components/reference/CharactersTab'
import { PageHead } from '../components/reference/PageHead'
import { ReferenceHeader } from '../components/reference/ReferenceHeader'
import { ReferenceHome } from '../components/reference/ReferenceHome'
import { REFERENCE_PAGES } from '../components/reference/referencePages'
import { RoutesTab } from '../components/reference/RoutesTab'
import { StyleGuideTab } from '../components/reference/StyleGuideTab'
import { isLive } from '../components/reference/runLine'
import { useLatestReply } from '../components/reference/useLatestReply'
import { useReferenceUrl } from '../components/reference/referenceUrl'
import { UnsavedPrompt } from '../components/settings/UnsavedPrompt'
import { useShellRefresh } from '../context'
import {
  acceptAllProposals, ApiError, getReferenceState, rejectRemaining, startAudit, startPrepare, stopJob,
} from '../services/api'
import type { ReferenceState } from '../types'
import { showError, showInfo, showSuccess } from '../components/common/toast'

const POLL_MS = 2000

const errorMessage = (err: unknown, fallback: string) =>
  err instanceof ApiError && err.detail ? err.detail : err instanceof Error ? err.message : fallback

export function ReferencePage({ slug }: { slug: string }): JSX.Element {
  const { view } = useReferenceUrl()
  const [state, setState] = useState<ReferenceState | null>(null)
  const [loadFailed, setLoadFailed] = useState(false)
  const [pollKey, setPollKey] = useState(0)
  // Goes up when a header action or the assistant changed something, not on a poll.
  const [changeKey, setChangeKey] = useState(0)
  const reloadKey = pollKey + changeKey
  // How often Reference itself has been shown for this project; 0: it is not mounted at all.
  const [shown, setShown] = useState(() => ({ slug, view, visits: view === 'home' ? 1 : 0 }))
  if (shown.slug !== slug || shown.view !== view) {
    setShown({ slug, view, visits: (shown.slug === slug ? shown.visits : 0) + (view === 'home' ? 1 : 0) })
  }
  const [busy, setBusy] = useState(false)
  const [dirty, setDirty] = useState(false)

  const refreshShell = useShellRefresh()
  const refreshRef = useRef(refreshShell)
  useEffect(() => {
    refreshRef.current = refreshShell
  })

  // `reloadKey` also reloads the open tab; `stateKey` is for a write the tab already knows about.
  const [stateKey, setStateKey] = useState(0)
  const [issueState] = useLatestReply(slug)
  useEffect(() => {
    const apply = issueState()
    getReferenceState(slug).then(
      (next) => {
        if (!apply()) return
        setState(next)
        setLoadFailed(false)
      },
      () => apply() && setLoadFailed(true),
    )
  }, [slug, view, reloadKey, stateKey, issueState])

  const polling = isLive(state?.job ?? null) || isLive(state?.audit_job ?? null)
  useEffect(() => {
    if (!polling) return
    const timer = setInterval(() => setPollKey((k) => k + 1), POLL_MS)
    return () => clearInterval(timer)
  }, [polling])

  // The sidebar follows the counts, and a move between the pages reads them again: the path stays, so the shell would not.
  const tabsKey = state ? JSON.stringify(state.tabs) : null
  useEffect(() => {
    if (tabsKey !== null) refreshRef.current()
  }, [tabsKey, view])

  useAssistantChanges(() => setChangeKey((k) => k + 1))

  const onChanged = useCallback(() => {
    setStateKey((k) => k + 1)
    refreshRef.current()
  }, [])

  // The ref, not `dirty`: a save clears it and navigates in one handler, before a render.
  const dirtyRef = useRef(false)
  const onDirtyChange = useCallback((value: boolean) => {
    dirtyRef.current = value
    setDirty(value)
  }, [])
  const blocker = useBlocker(
    ({ currentLocation: a, nextLocation: b }) => dirtyRef.current && (a.pathname !== b.pathname || a.search !== b.search),
  )
  useEffect(() => {
    if (!dirty) return
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault()
      e.returnValue = ''
    }
    window.addEventListener('beforeunload', onBeforeUnload)
    return () => window.removeEventListener('beforeunload', onBeforeUnload)
  }, [dirty])

  async function act(call: () => Promise<void>, fallback: string, started?: string) {
    if (busy) return
    setBusy(true)
    try {
      await call()
      if (started) showInfo(started)
      setChangeKey((k) => k + 1)
      refreshRef.current()
    } catch (err) {
      showError(errorMessage(err, fallback))
    } finally {
      setBusy(false)
    }
  }

  const tabProps = { slug, reloadKey, onChanged, onDirtyChange }

  // Every page fills the window and scrolls inside; under 1000 px of width Reference itself scrolls with the window's main area.
  return (
    <div className={`flex h-full min-h-0 flex-col gap-3.5 p-5 max-[720px]:p-4 ${view === 'home' ? 'max-[1000px]:h-auto max-[1000px]:min-h-full' : ''}`}>
      {view === 'home' ? (
        <ReferenceHeader
          slug={slug}
          state={state}
          busy={busy}
          onRun={(includeDeclined) => act(async () => void (await startPrepare(slug, includeDeclined)), 'Could not start Reference.', 'Reference started.')}
          onStop={() => state?.job && act(async () => void (await stopJob(slug, state.job!.id)), 'Could not stop Reference.', 'Stopping Reference.')}
          onAudit={() => act(async () => void (await startAudit(slug)), 'Could not start the term audit.', 'Term audit started.')}
          onStopAudit={() => state?.audit_job && act(async () => void (await stopJob(slug, state.audit_job!.id)), 'Could not stop the term audit.', 'Stopping the term audit.')}
          onAcceptAll={() =>
            act(async () => {
              const res = await acceptAllProposals(slug)
              const said = [res.accepted > 0 && `${res.accepted} accepted`, res.skipped > 0 && `${res.skipped} skipped`].filter(Boolean).join(', ')
              if (res.accepted > 0) showSuccess(`${said}.`)
              else showInfo(said ? `${said}.` : 'Nothing was waiting.')
            }, 'Could not accept all proposals.')
          }
          onRejectAll={() => act(async () => {
            await rejectRemaining(slug)
            showSuccess('Waiting proposals rejected.')
          }, 'Could not reject all proposals.')}
        />
      ) : view !== 'routes' && (
        <PageHead title={REFERENCE_PAGES.find(({ key }) => key === view)!.label}>
          <ActivityPill slug={slug} view={view} state={state} />
        </PageHead>
      )}

      {/* Routes draws its own title and shows nothing of the state. */}
      {loadFailed && !state && view !== 'routes' && <NoticeBox tone="error">Could not load Reference.</NoticeBox>}

      {/* Hidden, not unmounted, so Back finds the same place. No effects run while hidden; a new visit changes the key, so it reads anew. */}
      {shown.visits > 0 && !(loadFailed && !state) && (
        <Activity mode={view === 'home' ? 'visible' : 'hidden'}>
          {/* The key is inside: beside the pages, which are keyed by slug too, two siblings would share one. */}
          <ReferenceHome key={slug} slug={slug} state={state} changeKey={changeKey + shown.visits} />
        </Activity>
      )}
      {view === 'glossary' && <GlossaryTab key={slug} {...tabProps} />}
      {view === 'characters' && <CharactersTab key={slug} {...tabProps} />}
      {view === 'style-guide' && <StyleGuideTab key={slug} {...tabProps} />}
      {view === 'audit' && <AuditTab key={slug} {...tabProps} />}
      {view === 'routes' && <RoutesTab key={slug} {...tabProps} />}

      {blocker.state === 'blocked' && (
        <UnsavedPrompt
          onStay={() => blocker.reset()}
          onDiscard={() => {
            dirtyRef.current = false
            setDirty(false)
            blocker.proceed()
          }}
        />
      )}
    </div>
  )
}
