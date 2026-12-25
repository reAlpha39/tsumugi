import { useCallback, useContext, useEffect, useRef, useState } from 'react'
import {
  ApiError,
  finishDump,
  getDump,
  getExtract,
  getSettings,
  openJobStream,
  startDump,
  startCxdecExtract,
  startExtract,
  stopJob,
} from '../../services/api'
import { EngineContext, HostActionsContext, IsHostContext, importsDirectly } from '../../context'
import type { DumpStatus, EventOut, ImportSummary, JobOut } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { NoticeBox } from '../common/NoticeBox'
import { primaryButton, secondaryButton } from '../common/buttons'
import { detailMessage, importErrorMessage } from '../common/errors'
import { DUMP_HOST_ONLY, LAN_HINT } from '../common/hostActions'
import { ActivityLog, type LogView } from '../run/ActivityLog'
import { ImportResult } from './ImportResult'
import { ExtractAgentControls } from './ExtractAgentControls'
import { ApprovalCard } from './ApprovalCard'
import type { ExtractApproval } from '../../services/api'
import type { RunnerView } from '../../types'
import { showError } from '../common/toast'

const POLL_MS = 5000
const NOT_RUNNING: DumpStatus = { running: false, started_at: null, scripts_seen: 0 }
const GAME_STILL_OPEN = 'close the game first'

function runningText({ started_at, scripts_seen }: DumpStatus): string {
  const since = started_at
    ? ` since ${new Date(started_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`
    : ''
  const scripts = `${scripts_seen} ${scripts_seen === 1 ? 'raw script' : 'raw scripts'}`
  return `Dump running${since}, ${scripts} so far. Skip through every route, then close the game.`
}

/** Starts the game with the dump switched on; Finish collects what it read and imports it. `locked` is for as long
 * as an agent works on the same folder; `onRunningChange` tells the panel while a dump is going. */
function DumpByPlaying({
  slug,
  onImported,
  onFailed,
  locked,
  onRunningChange,
  onReady,
  ready,
}: {
  slug: string
  onImported: (summary: ImportSummary) => void
  onFailed?: () => void
  locked: boolean
  onRunningChange: (running: boolean) => void
  onReady: () => void
  ready: boolean
}) {
  const isHost = useContext(IsHostContext) // the dump starts and ends the game on the server's own screen
  const [status, setStatus] = useState<DumpStatus | null>(null)
  const [result, setResult] = useState<ImportSummary | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const running = status?.running ?? false

  useEffect(() => { onRunningChange(status === null || running || busy); if (status !== null) onReady() }, [onRunningChange, onReady, status, running, busy])

  useEffect(() => {
    let live = true
    getDump(slug).then(
      (s) => live && setStatus(s),
      (err) => { if (live) { setError(detailMessage(err, 'Could not read the dump status.')); setStatus(NOT_RUNNING) } },
    )
    return () => {
      live = false
    }
  }, [slug])

  useEffect(() => {
    if (!running) return
    let live = true
    const timer = setInterval(() => {
      getDump(slug).then((s) => live && setStatus(s), () => {}) // a missed poll is tried again in 5 s
    }, POLL_MS)
    return () => {
      live = false
      clearInterval(timer)
    }
  }, [slug, running])

  const start = async () => {
    setBusy(true)
    setError(null)
    setResult(null)
    try {
      setStatus(await startDump(slug))
    } catch (err) {
      showError(detailMessage(err, 'Could not start the dump.'))
    } finally {
      setBusy(false)
    }
  }

  const finish = async () => {
    setBusy(true)
    setError(null)
    try {
      const done = await finishDump(slug)
      setStatus(NOT_RUNNING)
      setResult(done.import)
      onImported(done.import)
    } catch (err) {
      setError(importErrorMessage(err))
      if (!(err instanceof ApiError && err.detail === GAME_STILL_OPEN)) {
        onFailed?.()
        // The dump itself may be done while the import failed; a second Finish would answer "no dump is running".
        await getDump(slug).then(setStatus, () => {}) // if this fails too, the panel keeps what it showed
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-col gap-2">
      {ready && status && !running && (
        <>
          <div>
            <BusyButton className={primaryButton} disabled={busy || locked || !isHost} onClick={() => start()}>
              Dump by playing
            </BusyButton>
          </div>
        </>
      )}
      {ready && status?.running && (
        <>
          <p>{runningText(status)}</p>
          <div>
            <BusyButton className={primaryButton} disabled={busy || locked || !isHost} onClick={() => finish()}>
              Finish dump
            </BusyButton>
          </div>
        </>
      )}
      {status && !isHost && <NoticeBox>{DUMP_HOST_ONLY}</NoticeBox>}
      {result && <ImportResult summary={result} />}
      {error && <NoticeBox tone="error">{error}</NoticeBox>}
    </div>
  )
}

/** What the agent's import recorded as an `info` event: the import route's own answer, as the event's data. */
function importedBy(events: EventOut[]): ImportSummary | null {
  const recorded = events.filter((event) => typeof event.data.kept === 'number').at(-1)
  return recorded ? (recorded.data as unknown as ImportSummary) : null
}

/** How a finished extract job ended: the notes the agent left, then the import or the reason there is none. */
function Outcome({ status, events, summary, failureText, showNotes }: { status: JobOut['status']; events: EventOut[]; summary: ImportSummary | null; failureText: string; showNotes: boolean }) {
  const note = events.filter((event) => event.kind === 'extracted').at(-1)?.data.note
  const failure = events.filter((event) => event.kind === 'failed').at(-1)?.message
  return (
    <>
      {status === 'cancelled' && <p role="status">Stopped. Nothing was imported.</p>}
      {(status === 'done_with_errors' || status === 'failed') && (
        <NoticeBox tone="error">{failure ?? failureText}</NoticeBox>
      )}
      {showNotes && typeof note === 'string' && (
        <section aria-labelledby="agent-notes">
          <h4 id="agent-notes" className="text-body font-semibold">
            The agent&apos;s notes
          </h4>
          <p className="whitespace-pre-wrap">{note}</p>
        </section>
      )}
      {summary && <ImportResult summary={summary} />}
    </>
  )
}

/** Runs an extract job (an agent, or the bundled tools) that gets the scripts out of the archives and imports them;
 * follows its log until it ends, and picks it up again when the panel is opened while it works. `onBusyChange` tells
 * the panel when the other way has to wait; `locked` is for as long as the other way is going. `needsHost` false
 * leaves the button on whatever the host-actions switch says (a BGI, Yu-ris or Artemis extraction reads files and starts
 * no game or download); `autoStart` starts the job once, on mount. */
function ExtractJob({ slug, onImported, onFailed, onBusyChange, locked, followJobId, intro, buttonLabel, workingText, failureText, showNotes, startJob, method, controls, controlsSaving = false, needsHost = true, autoStart = false }: {
  slug: string
  onImported: (summary: ImportSummary) => void
  onFailed?: () => void
  onBusyChange: (busy: boolean) => void
  locked: boolean
  followJobId: number | null
  intro?: string
  buttonLabel: string
  workingText: string
  failureText: string
  showNotes: boolean
  startJob: (slug: string) => Promise<{ job_id: number }>
  method: 'agent' | 'cxdec'
  controls?: (disabled: boolean) => React.ReactNode
  controlsSaving?: boolean
  needsHost?: boolean
  autoStart?: boolean
}) {
  const hostActions = useContext(HostActionsContext) || !needsHost
  const [jobId, setJobId] = useState<number | null>(null)
  const [job, setJob] = useState<JobOut | null>(null)
  const [events, setEvents] = useState<EventOut[]>([])
  const [view, setView] = useState<LogView>('verbose')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [pending, setPending] = useState<{ slug: string; jobId: number; card: ExtractApproval } | null>(null)
  const [stopping, setStopping] = useState(false) // stays set until the job ends, so a Stop is sent once
  const answered = useRef(new Set<string>())
  const reported = useRef<number | null>(null) // the job whose import onImported has been told
  const reportedFailure = useRef<number | null>(null) // the job whose end without an import onFailed has been told
  const autoStarted = useRef(false) // React runs an effect twice in development; the job starts once
  const finishedAt = job?.finished_at
  const activeId = jobId ?? followJobId
  const running = activeId !== null && !finishedAt
  const approval = pending?.slug === slug && pending.jobId === activeId ? pending.card : null
  const summary = job?.status === 'done' ? importedBy(events) : null

  useEffect(() => onBusyChange(busy || running), [onBusyChange, busy, running])

  useEffect(() => {
    if (followJobId !== null) setJobId((current) => current ?? followJobId)
  }, [followJobId])

  // openJobStream closes itself once the job has finished; this closes it for a new run and on leaving.
  useEffect(() => {
    if (activeId === null) return
    return openJobStream(slug, activeId, 0, {
      onLog: (event) => setEvents((previous) => [...previous, event]),
      onJob: setJob,
      onError: (err) => setError(detailMessage(err, method === 'agent' ? 'Could not follow the agent.' : 'Could not follow the bundled tools.')),
    })
  }, [slug, activeId, method])

  useEffect(() => {
    if (!running || method !== 'agent' || activeId === null) return
    let live = true
    let sequence = 0
    let received = 0
    const poll = () => {
      const current = ++sequence
      getExtract(slug).then((result) => {
        if (live && current > received) {
          received = current
          const card = result.job_id === activeId ? result.approval : null
          setPending(card && !answered.current.has(`${slug}:${activeId}:${card.id}`) ? { slug, jobId: activeId, card } : null)
        }
      }, () => {})
    }
    poll()
    const timer = setInterval(poll, POLL_MS)
    return () => { live = false; clearInterval(timer) }
  }, [slug, activeId, running, method])

  // Once, when the job ends: its events are all in by then, as the stream sends them before the job's last update.
  useEffect(() => {
    if (!summary || reported.current === jobId) return
    reported.current = jobId
    onImported(summary)
  }, [summary, jobId, onImported])

  // Once, when the job has ended and left no import (failed, stopped, or done with nothing imported).
  useEffect(() => {
    if (!finishedAt || summary || jobId === null || reportedFailure.current === jobId) return
    reportedFailure.current = jobId
    onFailed?.()
  }, [finishedAt, summary, jobId, onFailed])

  const start = async () => {
    setBusy(true)
    setError(null)
    setJobId(null)
    setPending(null)
    setJob(null)
    setEvents([])
    setStopping(false)
    try {
      setJobId((await startJob(slug)).job_id)
    } catch (err) {
      showError(detailMessage(err, method === 'agent' ? 'Could not start the agent.' : 'Could not start the bundled tools.'))
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    if (!autoStart || autoStarted.current) return
    autoStarted.current = true
    void start()
  }, [autoStart]) // eslint-disable-line react-hooks/exhaustive-deps -- start() is read once, on mount

  const stop = async () => {
    if (jobId === null) return
    setStopping(true)
    setError(null)
    try {
      await stopJob(slug, jobId) // the job's end comes through the stream
    } catch (err) {
      setStopping(false)
      showError(detailMessage(err, method === 'agent' ? 'Could not stop the agent.' : 'Could not stop the bundled tools.'))
    }
  }

  return (
    <div className="flex flex-col gap-2">
      {intro && <p className="text-muted">{intro}</p>}
      {controls?.(busy || running || locked)}
      <div className="flex gap-2">
        <BusyButton
          className={primaryButton}
          disabled={busy || running || locked || controlsSaving || !hostActions}
          onClick={() => start()}
        >
          {buttonLabel}
        </BusyButton>
        {running && (
          <BusyButton className={secondaryButton} disabled={stopping} onClick={() => stop()}>
            Stop
          </BusyButton>
        )}
      </div>
      {!hostActions && <NoticeBox>{LAN_HINT}</NoticeBox>}
      {running && <p role="status">{workingText}</p>}
      {running && !stopping && activeId !== null && approval && <ApprovalCard key={`${activeId}:${approval.id}`} slug={slug} jobId={activeId} approval={approval} onAnswered={() => { answered.current.add(`${slug}:${activeId}:${approval.id}`); setPending((current) => current?.slug === slug && current.jobId === activeId && current.card.id === approval.id ? null : current) }} />}
      {jobId !== null && (
        <div className="flex h-96 border border-rule">
          <ActivityLog events={events} view={view} onViewChange={setView} slug={slug} />
        </div>
      )}
      {job?.finished_at && <Outcome status={job.status} events={events} summary={summary} failureText={failureText} showNotes={showNotes} />}
      {error && <NoticeBox tone="error">{error}</NoticeBox>}
    </div>
  )
}

/** The ways to get the raw scripts of a game. `onImported` gets the import the chosen way ended with; `onFailed`
 * hears when a way ends without one (a failed or stopped job, a dump whose import failed). A Kirikiri
 * project has three; a BGI, Yu-ris, Artemis or Siglus project has Extract with bundled tools only, and `autoStart`
 * begins it. Any other engine gets no panel. */
export function GetScriptsPanel({ slug, onImported, autoStart = false, onFailed }: { slug: string; onImported: (summary: ImportSummary) => void; autoStart?: boolean; onFailed?: () => void }) {
  const engine = useContext(EngineContext)
  if (engine === 'bgi') return <JobWays slug={slug} onImported={onImported} onFailed={onFailed} autoStart={autoStart} intro={BGI_INTRO} />
  if (engine === 'yuris') return <JobWays slug={slug} onImported={onImported} onFailed={onFailed} autoStart={autoStart} intro={YURIS_INTRO} />
  if (engine === 'artemis') return <JobWays slug={slug} onImported={onImported} onFailed={onFailed} autoStart={autoStart} intro={ARTEMIS_INTRO} />
  if (engine === 'siglus') return <JobWays slug={slug} onImported={onImported} onFailed={onFailed} autoStart={autoStart} intro={SIGLUS_INTRO} />
  if (engine === 'advhd') return <JobWays slug={slug} onImported={onImported} onFailed={onFailed} autoStart={autoStart} intro={ADVHD_INTRO} />
  if (importsDirectly(engine)) return <JobWays slug={slug} onImported={onImported} onFailed={onFailed} autoStart={autoStart} intro={DIRECT_INTROS[engine]} buttonLabel="Import raw scripts" workingText="Reading and importing the scripts. Stop ends it without importing anything." failureText="No story script could be imported." />
  if (engine !== 'kirikiri') return null
  return <KirikiriWays slug={slug} onImported={onImported} onFailed={onFailed} autoStart={autoStart} />
}

const BGI_INTRO = "Reads the game's archives with GARbro and VNTextPatch and saves each story script for import, without running the game. The game folder is not changed."
const YURIS_INTRO = "Reads the game's .ypf archives and each story script with VNTextPatch and saves them for import, without running the game. The game folder is not changed."
const ARTEMIS_INTRO = "Reads the game's .pfs archives with GARbro and saves each story script for import, without running the game. Scripts are .ast scenes or scenario/*.lua; both come through this button. The game folder is not changed."
const SIGLUS_INTRO = "Reads Scene.pck with siglus-ssu and saves each scene's source and text table for import, without running the game. The game folder is not changed."
const ADVHD_INTRO = "Reads the story scripts out of the game's .arc archives with VNTextPatch and saves each one for import, without running the game. The game folder is not changed."
const HIBIKI_INTRO = "Reads the game's executable and .dat archives directly and imports each .ks script, without running or changing the game."
const CATSYSTEM2_INTRO = "Reads the game's executable and .int archives directly and imports each .cst script, without running or changing the game."
const NSCRIPTER2_INTRO = "Reads the game's .ns2 archives and loose .txt scripts directly and imports each scene, without running or changing the game."
const TYRANOSCRIPT_INTRO = "Reads the game's app.asar directly and imports each .ks script, without running or changing the game."
const DIRECT_INTROS: Record<string, string> = { hibiki: HIBIKI_INTRO, catsystem2: CATSYSTEM2_INTRO, nscripter2: NSCRIPTER2_INTRO, tyranoscript: TYRANOSCRIPT_INTRO }

/** A BGI, Yu-ris, Artemis or Siglus game's scripts are read out of its archives by the bundled tools as a job. It needs
 * no host: nothing runs the game, and the game folder is not changed. */
function JobWays({ slug, onImported, onFailed, autoStart, intro, buttonLabel = 'Extract with bundled tools', workingText = 'The bundled tools are working. Stop ends it without importing anything.', failureText = 'No story script could be extracted.' }: { slug: string; onImported: (summary: ImportSummary) => void; onFailed?: () => void; autoStart: boolean; intro: string; buttonLabel?: string; workingText?: string; failureText?: string }) {
  const [loading, setLoading] = useState(true)
  const [follow, setFollow] = useState<number | null>(null)
  const [idle, setIdle] = useState(false) // decided once, from the answer: nothing was running, so autoStart may start
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let live = true
    getExtract(slug).then(
      (result) => { if (live) { setFollow(result.job_id); setIdle(result.job_id === null) } },
      (err) => { if (live) setError(detailMessage(err, 'Could not check whether an extraction is running.')) },
    ).finally(() => { if (live) setLoading(false) })
    return () => { live = false }
  }, [slug])
  const onBusyChange = useCallback((busy: boolean) => { if (busy) setFollow(null) }, []) // ExtractJob has taken the job up
  return (
    <div className="flex flex-col gap-4">
      {!loading && <ExtractJob method="cxdec" slug={slug} onImported={onImported} onFailed={onFailed} onBusyChange={onBusyChange} locked={false} followJobId={follow} startJob={(slug) => startCxdecExtract(slug)} needsHost={false} autoStart={autoStart && idle}
        intro={intro}
        buttonLabel={buttonLabel} workingText={workingText} failureText={failureText} showNotes={false} />}
      {error && <NoticeBox tone="error">{error}</NoticeBox>}
    </div>
  )
}

/** Dump by playing, the bundled tools, and the agent: none of them reads another engine's archive. */
function KirikiriWays({ slug, onImported, onFailed, autoStart }: { slug: string; onImported: (summary: ImportSummary) => void; onFailed?: () => void; autoStart: boolean }) {
  const kirikiri = true
  const [runners, setRunners] = useState<RunnerView[] | null>(null)
  const [controlsSaving, setControlsSaving] = useState(false)
  const [extractSettings, setExtractSettings] = useState<{ runner: string | null; mode: 'approval' | 'yolo' }>({ runner: null, mode: 'approval' })
  const [agentBusy, setAgentBusy] = useState(false)
  const [cxdecBusy, setCxdecBusy] = useState(false)
  const [dumping, setDumping] = useState(kirikiri) // nothing to wait for without a dump
  const [dumpReady, setDumpReady] = useState(false)
  const [loading, setLoading] = useState(true)
  const [follow, setFollow] = useState<{ job_id: number | null; method?: 'agent' | 'cxdec' | null }>({ job_id: null })
  const [idle, setIdle] = useState(false)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let live = true
    setLoading(true)
    setError(null)
    setRunners(null)
    setControlsSaving(false)
    getExtract(slug).then(
      (result) => { if (live) { setFollow(result); setIdle(result.job_id === null); setExtractSettings({ runner: result.runner ?? null, mode: result.mode ?? 'approval' }) } },
      (err) => { if (live) setError(detailMessage(err, 'Could not check whether an agent is working.')) },
    ).finally(() => { if (live) setLoading(false) })
    getSettings().then((result) => { if (live) setRunners(result.runners) }, (err) => { if (live) setError(detailMessage(err, 'Could not load runners.')) })
    return () => { live = false }
  }, [slug])
  useEffect(() => {
    if (follow.job_id !== null && ((follow.method === 'cxdec' && cxdecBusy) || (follow.method !== 'cxdec' && agentBusy))) setFollow({ job_id: null })
  }, [follow, agentBusy, cxdecBusy])
  const markDumpReady = useCallback(() => setDumpReady(true), [])
  const agentId = follow.method !== 'cxdec' ? follow.job_id : null
  const cxdecId = follow.method === 'cxdec' ? follow.job_id : null
  if (!kirikiri) return null // the agent-extract path for another engine is a separate part, not a working button
  return (
    <div className="flex flex-col gap-4">
      {kirikiri && <DumpByPlaying slug={slug} onImported={onImported} onFailed={onFailed} locked={loading || agentBusy || cxdecBusy || !!follow.job_id} onRunningChange={setDumping} onReady={markDumpReady} ready={!loading && dumpReady} />}
      {!loading && (dumpReady || !kirikiri) && <>{kirikiri && <ExtractJob method="cxdec" slug={slug} onImported={onImported} onFailed={onFailed} onBusyChange={setCxdecBusy} locked={loading || dumping || agentBusy || agentId !== null} followJobId={cxdecId} autoStart={autoStart && idle && !dumping && follow.job_id === null} startJob={(slug) => startCxdecExtract(slug)}
        buttonLabel="Extract with bundled tools" workingText="The bundled tools are working. Stop ends it without importing anything." failureText="No bundled tool could extract the raw scripts." showNotes={false} />}
      <ExtractJob controlsSaving={controlsSaving || runners === null} controls={(disabled) => <ExtractAgentControls slug={slug} runners={runners ?? []} runnersLoaded={runners !== null} {...extractSettings} disabled={disabled} onChanged={setExtractSettings} onSavingChange={setControlsSaving} />} method="agent" slug={slug} onImported={onImported} onFailed={onFailed} onBusyChange={setAgentBusy} locked={loading || dumping || cxdecBusy || cxdecId !== null} followJobId={agentId} startJob={(slug) => startExtract(slug)}
        intro="An agent works out how to get the raw scripts out of the archives, without playing the game. It may download tools, and everything it downloads is logged."
        buttonLabel="Let an agent extract" workingText="The agent is working. Stop ends it without importing anything." failureText="The agent run failed." showNotes /></>}
      {error && <NoticeBox tone="error">{error}</NoticeBox>}
    </div>
  )
}
