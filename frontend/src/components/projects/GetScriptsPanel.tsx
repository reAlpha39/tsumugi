import { useEffect, useState } from 'react'
import { ApiError, finishDump, getDump, startDump } from '../../services/api'
import type { DumpStatus, ImportSummary } from '../../types'
import { primaryButton } from '../common/buttons'
import { detailMessage, importErrorMessage } from '../common/errors'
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

/** Starts the game with the dump switched on; Finish collects what it read and imports it. */
function DumpByPlaying({ slug, onImported }: { slug: string; onImported: (summary: ImportSummary) => void }) {
  const [status, setStatus] = useState<DumpStatus | null>(null)
  const [result, setResult] = useState<ImportSummary | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const running = status?.running ?? false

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
            <button type="button" className={primaryButton} disabled={busy} onClick={() => void start()}>
              Dump by playing
            </button>
          </div>
        </>
      )}
      {status?.running && (
        <>
          <p>{runningText(status)}</p>
          <div>
            <button type="button" className={primaryButton} disabled={busy} onClick={() => void finish()}>
              Finish dump
            </button>
          </div>
        </>
      )}
      {result && <ImportResult summary={result} />}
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
  return (
    <div className="flex flex-col gap-4">
      <DumpByPlaying slug={slug} onImported={onImported} />
    </div>
  )
}
