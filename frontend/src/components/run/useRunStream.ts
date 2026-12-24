import { useCallback, useEffect, useRef, useState } from 'react'
import {
  ApiError,
  continueJob,
  getJobLog,
  getLatestJob,
  openJobStream,
  pauseJob,
  resumeJob,
  runPipeline,
  stopJob,
} from '../../services/api'
import { useShellRefresh } from '../../context'
import type { EventOut, JobOut } from '../../types'
import { useAssistantChanges } from '../assistant/assistantContext'

const LOG_PAGE = 500 // the log route's largest page: a full page means there may be more

export async function fullLog(slug: string, id: number): Promise<EventOut[]> {
  let events: EventOut[] = []
  for (;;) {
    const page = await getJobLog(slug, id, { after: events.at(-1)?.id ?? 0, limit: LOG_PAGE })
    events = [...events, ...page]
    if (page.length < LOG_PAGE) return events
  }
}

export interface RunStream {
  job: JobOut | null
  events: EventOut[]
  loaded: boolean
  historyLoaded: boolean
  failed: boolean
  start: (options?: { review_accepted?: boolean; fluency_accepted?: boolean }) => Promise<void>
  pause: () => Promise<void>
  resume: () => Promise<void>
  stop: () => Promise<void>
}

/** The latest pipeline run: its history, then live updates until the worker sets finished_at. */
export function useRunStream(slug: string): RunStream {
  const [job, setJob] = useState<JobOut | null>(null)
  const [events, setEvents] = useState<EventOut[]>([])
  const [loaded, setLoaded] = useState(false)
  const [historyLoaded, setHistoryLoaded] = useState(false)
  const [failed, setFailed] = useState(false)
  const close = useRef<() => void>(() => {})
  const started = useRef(false) // a start() while the history was downloading: that history is not the run on screen
  const refreshShell = useShellRefresh()

  const follow = useCallback(
    (id: number, after: number) => {
      close.current()
      close.current = openJobStream(slug, id, after, {
        onLog: (event) => setEvents((previous) => [...previous, event]),
        onJob: setJob,
        // A 401 means the session is gone (the server restarted): the shell reads the project again and,
        // getting the same 401, shows the start.bat link. Anything else leaves the run unreadable.
        onError: (err) => (err instanceof ApiError && err.status === 401 ? refreshShell() : setFailed(true)),
      })
    },
    [slug, refreshShell],
  )

  useEffect(() => {
    let current = true
    started.current = false
    const load = async () => {
      let latest: JobOut
      try {
        latest = await getLatestJob(slug)
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) {
          // no run yet
          if (current) {
            setLoaded(true)
            setHistoryLoaded(true)
          }
          return
        }
        throw err
      }
      if (!current) return
      // The run is shown as soon as it is known; its log follows. The stream opens only after the history,
      // from the history's last id, so no event is lost or shown twice.
      setJob(latest)
      setLoaded(true)
      const history = await fullLog(slug, latest.id)
      if (!current || started.current) return
      setEvents(history)
      setHistoryLoaded(true)
      if (latest.finished_at === null) follow(latest.id, history.at(-1)?.id ?? 0)
    }
    load().catch(() => current && setFailed(true))
    return () => {
      current = false
      close.current()
    }
  }, [slug, follow])

  const start = useCallback(
    async (options?: { review_accepted?: boolean; fluency_accepted?: boolean }) => {
      const { id } = await (options !== undefined ? runPipeline(slug, {}, options) : runPipeline(slug))
      started.current = true
      setHistoryLoaded(true)
      setEvents([])
      follow(id, 0)
      // Shows the new run at once instead of after its first stream update; if this read fails, that update still comes.
      const latest = await getLatestJob(slug).catch(() => null)
      if (latest?.id === id) setJob((previous) => (previous?.id === id ? previous : latest))
    },
    [slug, follow],
  )

  // A run the assistant started (or resumed) is not this stream's: read the latest run and follow it when it is new.
  const jobId = job?.id
  useAssistantChanges(() => {
    getLatestJob(slug).then(
      async (latest) => {
        if (latest.id === jobId) return
        const history = await fullLog(slug, latest.id)
        setJob(latest)
        setEvents(history)
        if (latest.finished_at === null) follow(latest.id, history.at(-1)?.id ?? 0)
      },
      () => {}, // no run yet, or a failed read: the run on screen stays
    )
  })

  const control = useCallback(
    async (action: typeof pauseJob) => {
      if (!job) return
      const updated = await action(slug, job.id)
      // The stream may already have delivered the finished job, or this change and then the end of its last calls;
      // an older reply must not undo either.
      setJob((previous) => (previous?.finished_at || previous?.status === updated.status ? previous : updated))
    },
    [slug, job],
  )

  // Resume on a run that ended: the same run is live again, so its stream opens again after its history.
  const reopen = useCallback(async () => {
    if (!job) return
    const updated = await continueJob(slug, job.id)
    started.current = true // the first load's history, if still downloading, must not land on top of this one
    setJob(updated)
    const history = await fullLog(slug, job.id)
    setEvents(history)
    setHistoryLoaded(true)
    follow(job.id, history.at(-1)?.id ?? 0)
  }, [slug, job, follow])

  return {
    job,
    events,
    loaded,
    historyLoaded,
    failed,
    start,
    pause: () => control(pauseJob),
    resume: () => (job?.finished_at ? reopen() : control(resumeJob)),
    stop: () => control(stopJob),
  }
}
