import { useContext, useEffect, useRef, useState } from 'react'
import {
  ApiError,
  finishDump,
  getDump,
  getExtract,
  openJobStream,
  startDump,
  startExtract,
  stopJob,
} from '../../services/api'
import { IsHostContext } from '../../context'
import type { DumpStatus, EventOut, ImportSummary, JobOut } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { detailMessage, importErrorMessage } from '../common/errors'
import { DUMP_HOST_ONLY } from '../common/hostActions'
import { ActivityLog, type LogView } from '../run/ActivityLog'
import { ImportResult } from './ImportResult'

const POLL_MS = 5000
const NOT_RUNNING: DumpStatus = { running: false, started_at: null, scripts_seen: 0 }
const GAME_STILL_OPEN = 'close the game first'

function runningText({ started_at, scripts_seen }: DumpStatus): string {
  const since = started_at
    ? ` since ${new Date(started_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`
    : ''
  const scripts = `${scripts_seen} ${scripts_seen === 1 ? 'script' : 'scripts'}`
  return `Dump running${since}, ${scripts} so far. Skip through every route, then close the game.`
}

/** Starts the game with the dump switched on; Finish collects what it read and imports it. `locked` is for as long
 * as an agent works on the same folder; `onRunningChange` tells the panel while a dump is going. */
function DumpByPlaying({
  slug,
  onImported,
  locked,
  onRunningChange,
}: {
  slug: string
  onImported: (summary: ImportSummary) => void
  locked: boolean
  onRunningChange: (running: boolean) => void
}) {
  const isHost = useContext(IsHostContext) // the dump starts and ends the game on the server's own screen
  const [status, setStatus] = useState<DumpStatus | null>(null)
  const [result, setResult] = useState<ImportSummary | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const running = status?.running ?? false

  useEffect(() => onRunningChange(running), [onRunningChange, running])

  useEffect(() => {
    let live = true
    getDump(slug).then(
      (s) => live && setStatus(s),
      (err) => live && setError(detailMessage(err, 'Could not read the dump status.')),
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
      setError(detailMessage(err, 'Could not start the dump.'))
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
        // The dump itself may be done while the import failed; a second Finish would answer "no dump is running".
        await getDump(slug).then(setStatus, () => {}) // if this fails too, the panel keeps what it showed
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-col gap-2">
      {status && !running && (
        <>
          <p className="text-muted">Starts the game and saves the scripts it reads while you play.</p>
          <div>
            <button type="button" className={primaryButton} disabled={busy || locked || !isHost} onClick={() => void start()}>
              Dump by playing
            </button>
          </div>
        </>
      )}
      {status?.running && (
        <>
          <p>{runningText(status)}</p>
          <div>
            <button type="button" className={primaryButton} disabled={busy || locked || !isHost} onClick={() => void finish()}>
              Finish dump
            </button>
          </div>
        </>
      )}
      {status && !isHost && <p className="text-muted">{DUMP_HOST_ONLY}</p>}
      {result && <ImportResult summary={result} />}
      {error && (
        <p role="alert" className="text-crimson">
          {error}
        </p>
      )}
    </div>
  )
}

/** What the agent's import recorded as an `info` event: the import route's own answer, as the event's data. */
function importedBy(events: EventOut[]): ImportSummary | null {
  const recorded = events.filter((event) => typeof event.data.kept === 'number').at(-1)
  return recorded ? (recorded.data as unknown as ImportSummary) : null
}

/** How a finished extract job ended: the notes the agent left, then the import or the reason there is none. */
function Outcome({ status, events, summary }: { status: JobOut['status']; events: EventOut[]; summary: ImportSummary | null }) {
  const note = events.filter((event) => event.kind === 'extracted').at(-1)?.data.note
  const failure = events.filter((event) => event.kind === 'failed').at(-1)?.message
  return (
    <>
      {status === 'cancelled' && <p role="status">Stopped. Nothing was imported.</p>}
      {(status === 'done_with_errors' || status === 'failed') && (
        <p role="alert" className="text-crimson">
          {failure ?? 'The agent run failed.'}
        </p>
      )}
      {typeof note === 'string' && (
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

/** Runs an agent as a job that gets the scripts out of the archives and imports them; follows its log until it
 * ends, and picks it up again when the panel is opened while it works. `onBusyChange` tells the panel when the other
 * way has to wait; `disabled` is for as long as the other way is going. */
function AgentExtract({
  slug,
  onImported,
  onBusyChange,
  disabled,
}: {
  slug: string
  onImported: (summary: ImportSummary) => void
  onBusyChange: (busy: boolean) => void
  disabled: boolean
}) {
  const [jobId, setJobId] = useState<number | null>(null)
  const [job, setJob] = useState<JobOut | null>(null)
  const [events, setEvents] = useState<EventOut[]>([])
  const [view, setView] = useState<LogView>('verbose')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [stopping, setStopping] = useState(false) // stays set until the job ends, so a Stop is sent once
  const reported = useRef<number | null>(null) // the job whose import onImported has been told
  const finishedAt = job?.finished_at
  const running = jobId !== null && !finishedAt
  const summary = job?.status === 'done' ? importedBy(events) : null

  useEffect(() => onBusyChange(busy || running), [onBusyChange, busy, running])

  // An agent that was started before this panel opened: follow it, as the stream replays its log from the start.
  useEffect(() => {
    let live = true
    getExtract(slug).then(
      ({ job_id }) => live && setJobId((current) => current ?? job_id), // not over a start made meanwhile
      (err) => live && setError(detailMessage(err, 'Could not check whether an agent is working.')),
    )
    return () => {
      live = false
    }
  }, [slug])

  // openJobStream closes itself once the job has finished; this closes it for a new run and on leaving.
  useEffect(() => {
    if (jobId === null) return
    return openJobStream(slug, jobId, 0, {
      onLog: (event) => setEvents((previous) => [...previous, event]),
      onJob: setJob,
      onError: (err) => setError(detailMessage(err, 'Could not follow the agent.')),
    })
  }, [slug, jobId])

  // Once, when the job ends: its events are all in by then, as the stream sends them before the job's last update.
  useEffect(() => {
    if (!summary || reported.current === jobId) return
    reported.current = jobId
    onImported(summary)
  }, [summary, jobId, onImported])

  const start = async () => {
    setBusy(true)
    setError(null)
    setJobId(null)
    setJob(null)
    setEvents([])
    setStopping(false)
    try {
      setJobId((await startExtract(slug)).job_id)
    } catch (err) {
      setError(detailMessage(err, 'Could not start the agent.'))
    } finally {
      setBusy(false)
    }
  }

  const stop = async () => {
    if (jobId === null) return
    setStopping(true)
    setError(null)
    try {
      await stopJob(slug, jobId) // the job's end comes through the stream
    } catch (err) {
      setStopping(false)
      setError(detailMessage(err, 'Could not stop the agent.'))
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <p className="text-muted">
        An agent works out how to get the scripts out of the archives, without playing the game. It may download tools,
        and everything it downloads is logged.
      </p>
      <div className="flex gap-2">
        <button
          type="button"
          className={primaryButton}
          disabled={busy || running || disabled}
          onClick={() => void start()}
        >
          Let an agent extract
        </button>
        {running && (
          <button type="button" className={secondaryButton} disabled={stopping} onClick={() => void stop()}>
            Stop
          </button>
        )}
      </div>
      {running && <p role="status">The agent is working. Stop ends it without importing anything.</p>}
      {jobId !== null && (
        <div className="flex h-96 border border-rule">
          <ActivityLog events={events} view={view} onViewChange={setView} slug={slug} />
        </div>
      )}
      {job?.finished_at && <Outcome status={job.status} events={events} summary={summary} />}
      {error && (
        <p role="alert" className="text-crimson">
          {error}
        </p>
      )}
    </div>
  )
}

/** The ways to get the scripts of an encrypted game. `onImported` gets the import the chosen way ended with. */
export function GetScriptsPanel({ slug, onImported }: { slug: string; onImported: (summary: ImportSummary) => void }) {
  const [agentBusy, setAgentBusy] = useState(false)
  const [dumping, setDumping] = useState(false)
  return (
    <div className="flex flex-col gap-4">
      <DumpByPlaying slug={slug} onImported={onImported} locked={agentBusy} onRunningChange={setDumping} />
      <AgentExtract slug={slug} onImported={onImported} onBusyChange={setAgentBusy} disabled={dumping} />
    </div>
  )
}
