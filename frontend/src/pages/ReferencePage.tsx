import { useCallback, useEffect, useRef, useState, type JSX, type KeyboardEvent as ReactKeyboardEvent } from 'react'
import { NoticeBox } from '../components/common/NoticeBox'
import { revealTab } from '../components/common/revealTab'
import { useBlocker } from 'react-router'
import { useAssistantChanges } from '../components/assistant/assistantContext'
import { AuditTab } from '../components/reference/AuditTab'
import { GlossaryTab } from '../components/reference/GlossaryTab'
import { CharactersTab } from '../components/reference/CharactersTab'
import { ReferenceHeader } from '../components/reference/ReferenceHeader'
import { RoutesTab } from '../components/reference/RoutesTab'
import { StyleGuideTab } from '../components/reference/StyleGuideTab'
import { isActive } from '../components/reference/runLine'
import { useLatestReply } from '../components/reference/useLatestReply'
import { TAB_COUNT, useReferenceUrl, type TabKey } from '../components/reference/referenceUrl'
import { UnsavedPrompt } from '../components/settings/UnsavedPrompt'
import { useShellRefresh } from '../context'
import {
  acceptAllProposals, ApiError, getReferenceState, rejectRemaining, startAudit, startPrepare, stopJob,
} from '../services/api'
import type { ReferenceState } from '../types'
import { showError, showInfo, showSuccess } from '../components/common/toast'

const POLL_MS = 2000
const PANEL_ID = 'reference-tabpanel'
const tabId = (key: TabKey) => `reference-tab-${key}`
const TABS: { key: TabKey; label: string }[] = [
  { key: 'glossary', label: 'Glossary' },
  { key: 'characters', label: 'Characters' },
  { key: 'style-guide', label: 'Style guide' },
  { key: 'audit', label: 'Audit' },
  { key: 'routes', label: 'Routes' },
]

const errorMessage = (err: unknown, fallback: string) =>
  err instanceof ApiError && err.detail ? err.detail : err instanceof Error ? err.message : fallback

export function ReferencePage({ slug }: { slug: string }): JSX.Element {
  const { view, setTab } = useReferenceUrl()
  const tab = view === 'home' ? 'glossary' : view
  const [state, setState] = useState<ReferenceState | null>(null)
  const [loadFailed, setLoadFailed] = useState(false)
  const [reloadKey, setReloadKey] = useState(0)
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
  }, [slug, reloadKey, stateKey, issueState])

  const polling = isActive(state?.job ?? null) || isActive(state?.audit_job ?? null)
  useEffect(() => {
    if (!polling) return
    const timer = setInterval(() => setReloadKey((k) => k + 1), POLL_MS)
    return () => clearInterval(timer)
  }, [polling])

  // The nav badge follows the tab counts.
  const tabsKey = state ? JSON.stringify(state.tabs) : null
  useEffect(() => {
    if (tabsKey !== null) refreshRef.current()
  }, [tabsKey])

  useAssistantChanges(() => setReloadKey((k) => k + 1))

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
      setReloadKey((k) => k + 1)
      refreshRef.current()
    } catch (err) {
      showError(errorMessage(err, fallback))
    } finally {
      setBusy(false)
    }
  }

  const handleTab = (next: TabKey) => {
    if (next !== tab) setTab(next)
  }

  const handleTabKeyDown = (e: ReactKeyboardEvent<HTMLButtonElement>, index: number) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return
    const last = TABS.length - 1
    const target =
      e.key === 'ArrowRight' ? (index + 1) % TABS.length
      : e.key === 'ArrowLeft' ? (index + last) % TABS.length
      : e.key === 'Home' ? 0
      : e.key === 'End' ? last
      : null
    if (target === null) return
    e.preventDefault()
    handleTab(TABS[target].key)
    document.getElementById(tabId(TABS[target].key))?.focus()
  }

  const tabProps = { slug, reloadKey, onChanged, onDirtyChange }

  return (
    <div className="flex h-full min-h-0 flex-col gap-3.5 p-5 max-[720px]:p-4">
      <ReferenceHeader
        slug={slug}
        state={state}
        busy={busy}
        onRun={(includeDeclined) => act(async () => void (await startPrepare(slug, includeDeclined)), 'Could not start Reference.', 'Reference started.')}
        onStop={() => state?.job && act(async () => void (await stopJob(slug, state.job!.id)), 'Could not stop Reference.', 'Stopping Reference.')}
        onAudit={() =>
          act(async () => {
            await startAudit(slug)
            setTab('audit')
          }, 'Could not start the term audit.', 'Term audit started.')
        }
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

      {loadFailed && !state && <NoticeBox tone="error">Could not load Reference.</NoticeBox>}

      <div data-layout-scroll role="tablist" aria-label="Reference tabs" className="flex items-center gap-1 overflow-x-auto border-b border-rule">
        {TABS.map(({ key, label }, index) => {
          const active = tab === key
          const count = TAB_COUNT[key]
          const waiting = count ? state?.tabs[count] ?? 0 : 0
          return (
            <button
              key={key}
              ref={active ? revealTab : undefined}
              id={tabId(key)}
              role="tab"
              type="button"
              aria-selected={active}
              aria-controls={PANEL_ID}
              tabIndex={active ? 0 : -1}
              className={`flex shrink-0 items-center gap-2 whitespace-nowrap border-b-2 px-3 py-2 text-body font-medium ${active ? 'border-indigo-solid text-indigo' : 'border-transparent text-muted hover:text-ink'}`}
              onClick={() => handleTab(key)}
              onKeyDown={(e) => handleTabKeyDown(e, index)}
            >
              <span>{label}</span>
              {waiting > 0 && (
                <span className="min-w-5 rounded-full bg-ochre-tint px-1.5 text-center text-meta font-semibold text-ochre-ink">
                  {waiting}
                </span>
              )}
            </button>
          )
        })}
      </div>

      <div id={PANEL_ID} role="tabpanel" aria-labelledby={tabId(tab)} className="flex min-h-0 flex-1 flex-col">
        {tab === 'glossary' && <GlossaryTab key={slug} {...tabProps} />}
        {tab === 'characters' && <CharactersTab key={slug} {...tabProps} />}
        {tab === 'style-guide' && <StyleGuideTab key={slug} {...tabProps} />}
        {tab === 'audit' && <AuditTab key={slug} {...tabProps} />}
        {tab === 'routes' && <RoutesTab key={slug} slug={slug} onDirtyChange={onDirtyChange} />}
      </div>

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
