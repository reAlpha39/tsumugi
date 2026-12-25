import { beforeEach } from 'vitest'
import { act, render as rtlRender, screen, waitFor, within } from '@testing-library/react'
import type { ReactElement } from 'react'
import userEvent from '@testing-library/user-event'
import { EngineContext, HostActionsContext, IsHostContext } from '../../context'
import { ApiError } from '../../services/api'
import * as api from '../../services/api'
import { ev, job } from '../../test/factories'
import type { EventOut, JobOut } from '../../types'
import { GetScriptsPanel } from './GetScriptsPanel'
import { findToast, mountToaster } from '../../test/toast'

const idle = { running: false, started_at: null, scripts_seen: 0 }
const running = (scripts_seen: number) => ({ running: true, started_at: '2026-10-22T14:05:00+00:00', scripts_seen })
const summary = { kept: 1, moved: 0, new: 5, orphaned: 0, needs_unencrypted_dll: false }
const finished = { dump: { moved: 0, copied: 5, deleted: 5 }, import: summary }

/** The panel on the host by default; `isHost` false is a LAN device with host actions on. */
function render(ui: ReactElement, { isHost = true, engine = 'kirikiri', hostActions = true }: { isHost?: boolean; engine?: string; hostActions?: boolean } = {}) {
  return rtlRender(
    <IsHostContext.Provider value={isHost}>
      <HostActionsContext.Provider value={hostActions}>
        <EngineContext.Provider value={engine}>{ui}</EngineContext.Provider>
      </HostActionsContext.Provider>
    </IsHostContext.Provider>,
  )
}

beforeEach(() => {
  vi.spyOn(api, 'getSettings').mockResolvedValue({ runners: [], host: {} as import('../../types').HostSettings })
  vi.spyOn(api, 'getExtract').mockResolvedValue({ job_id: null, runner: null, mode: 'approval', approval: null }) // no agent is working, unless a test says so
})
afterEach(() => vi.useRealTimers())

const BGI_INTRO = "Reads the game's archives with GARbro and VNTextPatch and saves each story script for import, without running the game. The game folder is not changed."

test('a bgi project is offered only Extract with bundled tools', async () => {
  const dump = vi.spyOn(api, 'getDump')
  const settings = vi.mocked(api.getSettings)
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />, { engine: 'bgi' })
  expect(await screen.findByRole('button', { name: 'Extract with bundled tools' })).toBeEnabled()
  expect(screen.getByText(BGI_INTRO)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Dump by playing' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Let an agent extract' })).not.toBeInTheDocument()
  expect(dump).not.toHaveBeenCalled()
  expect(settings).not.toHaveBeenCalled()
  expect(api.getExtract).toHaveBeenCalledWith('s')
})

test('a bgi project on a LAN device without host actions can start the extraction', async () => {
  const start = vi.spyOn(api, 'startCxdecExtract').mockResolvedValue({ job_id: 7 })
  vi.spyOn(api, 'openJobStream').mockReturnValue(() => {})
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />, { engine: 'bgi', isHost: false, hostActions: false })
  const button = await screen.findByRole('button', { name: 'Extract with bundled tools' })
  expect(button).toBeEnabled()
  expect(screen.queryByText(/Turn on Allow host actions from the LAN/)).not.toBeInTheDocument()
  await userEvent.click(button)
  expect(start).toHaveBeenCalledWith('s')
  expect(await screen.findByText('The bundled tools are working. Stop ends it without importing anything.')).toBeInTheDocument()
})

test('a kirikiri project without host actions keeps Extract with bundled tools disabled and shows the hint', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />, { engine: 'kirikiri', hostActions: false })
  expect(await screen.findByRole('button', { name: 'Extract with bundled tools' })).toBeDisabled()
  expect(screen.getAllByText(/Turn on Allow host actions from the LAN/).length).toBeGreaterThan(0)
})

test('a finished bgi job lists its unreadable scripts', async () => {
  vi.spyOn(api, 'getExtract').mockResolvedValue({ job_id: 7, method: 'cxdec', runner: null, mode: 'approval', approval: null })
  let stream: Stream | undefined
  vi.spyOn(api, 'openJobStream').mockImplementation((_slug, _id, _after, handlers) => { stream = handlers; return () => {} })
  const onImported = vi.fn()
  render(<GetScriptsPanel slug="s" onImported={onImported} />, { engine: 'bgi' })
  await screen.findByText(/The bundled tools are working/)
  const result = { ...summary, unreadable: ['broken'] }
  act(() => { stream!.onLog(ev({ id: 5, stage: 'extract', kind: 'info', data: result })); stream!.onJob(finish('done')) })
  expect(screen.getByText('1 script could not be read. Its lines are not imported:')).toBeInTheDocument()
  expect(screen.getByText('broken')).toBeInTheDocument()
  expect(onImported).toHaveBeenCalledTimes(1)
})

test('autoStart starts the bgi extraction once', async () => {
  const start = vi.spyOn(api, 'startCxdecExtract').mockResolvedValue({ job_id: 7 })
  vi.spyOn(api, 'openJobStream').mockReturnValue(() => {})
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} autoStart />, { engine: 'bgi' })
  expect(await screen.findByText(/The bundled tools are working/)).toBeInTheDocument()
  expect(start).toHaveBeenCalledTimes(1)
})

test('autoStart does not start the bgi extraction when a job is already running', async () => {
  vi.spyOn(api, 'getExtract').mockResolvedValue({ job_id: 7, method: 'cxdec', runner: null, mode: 'approval', approval: null })
  const start = vi.spyOn(api, 'startCxdecExtract').mockResolvedValue({ job_id: 8 })
  vi.spyOn(api, 'openJobStream').mockReturnValue(() => {})
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} autoStart />, { engine: 'bgi' })
  expect(await screen.findByText(/The bundled tools are working/)).toBeInTheDocument()
  await act(() => new Promise((resolve) => setTimeout(resolve, 100))) // the panel lets go of the job it follows; that must not start another
  expect(start).not.toHaveBeenCalled()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('a kirikiri project still gets the dump and both extract ways', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />, { engine: 'kirikiri' })
  expect(await screen.findByRole('button', { name: 'Dump by playing' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Extract with bundled tools' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeInTheDocument()
})

test('a LAN device with host actions on can use the agent but not play the dump', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />, { isHost: false })
  expect(await screen.findByRole('button', { name: 'Dump by playing' })).toBeDisabled()
  expect(screen.getByText('Dump by playing works only on the machine that runs the server.')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeEnabled()
})

test('a dump started at the host cannot be finished from a LAN device', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(running(3))
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />, { isHost: false })
  expect(await screen.findByRole('button', { name: 'Finish dump' })).toBeDisabled()
  expect(screen.getByText('Dump by playing works only on the machine that runs the server.')).toBeInTheDocument()
})

test('on the host the dump note is not shown', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  expect(await screen.findByRole('button', { name: 'Dump by playing' })).toBeEnabled()
  expect(screen.queryByText(/works only on the machine that runs the server/)).toBeNull()
})

test('starting a dump says what to do next and offers to finish it', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  const start = vi.spyOn(api, 'startDump').mockResolvedValue(running(0))
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Dump by playing' }))
  expect(start).toHaveBeenCalledWith('s')
  expect(
    await screen.findByText(/^Dump running since .+, 0 raw scripts so far\. Skip through every route, then close the game\.$/),
  ).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Finish dump' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Dump by playing' })).not.toBeInTheDocument()
})

test('a dump already running is shown, and its count follows every 5 seconds', async () => {
  vi.useFakeTimers()
  const get = vi.spyOn(api, 'getDump').mockResolvedValueOnce(running(1)).mockResolvedValue(running(4))
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await act(() => vi.advanceTimersByTimeAsync(0))
  expect(screen.getByText(/1 raw script so far/)).toBeInTheDocument()
  await act(() => vi.advanceTimersByTimeAsync(4900))
  expect(get).toHaveBeenCalledTimes(1)
  await act(() => vi.advanceTimersByTimeAsync(100))
  expect(get).toHaveBeenCalledTimes(2)
  expect(screen.getByText(/4 raw scripts so far/)).toBeInTheDocument()
})

test('finishing the dump shows what was imported and reports it', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(running(5))
  const finish = vi.spyOn(api, 'finishDump').mockResolvedValue(finished)
  const onImported = vi.fn()
  render(<GetScriptsPanel slug="s" onImported={onImported} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Finish dump' }))
  expect(finish).toHaveBeenCalledWith('s')
  expect(await screen.findByText('Kept 1, moved 0, new 5, orphaned 0')).toBeInTheDocument()
  expect(onImported).toHaveBeenCalledWith(summary)
  expect(screen.queryByRole('button', { name: 'Finish dump' })).not.toBeInTheDocument()
})

test('a game that still holds a file says so and keeps Finish dump', async () => {
  const get = vi.spyOn(api, 'getDump').mockResolvedValue(running(2))
  vi.spyOn(api, 'finishDump').mockRejectedValue(new ApiError(409, { detail: 'close the game first' }))
  const onImported = vi.fn()
  render(<GetScriptsPanel slug="s" onImported={onImported} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Finish dump' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('close the game first')
  expect(screen.getByRole('button', { name: 'Finish dump' })).toBeEnabled()
  expect(get).toHaveBeenCalledTimes(1)
  expect(onImported).not.toHaveBeenCalled()
})

test('a finish that fails after the dump is done shows the error and goes back to not running', async () => {
  const get = vi.spyOn(api, 'getDump').mockResolvedValueOnce(running(2)).mockResolvedValue(idle)
  vi.spyOn(api, 'finishDump').mockRejectedValue(
    new ApiError(422, { detail: 'parse_error', file: 'a.ks', line: 2, reason: 'unclosed tag' }),
  )
  const onImported = vi.fn()
  render(<GetScriptsPanel slug="s" onImported={onImported} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Finish dump' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('a.ks:2 unclosed tag')
  expect(await screen.findByRole('button', { name: 'Dump by playing' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Finish dump' })).not.toBeInTheDocument()
  expect(get).toHaveBeenCalledTimes(2)
  expect(onImported).not.toHaveBeenCalled()
})

test('a refused start shows the reason', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'startDump').mockRejectedValue(new ApiError(409, { detail: 'uninstall the patch first' }))
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Dump by playing' }))
  expect(await findToast()).toHaveTextContent('uninstall the patch first')
  expect(screen.getByRole('button', { name: 'Dump by playing' })).toBeEnabled()
})

interface Stream {
  onLog: (event: EventOut) => void
  onJob: (job: JobOut) => void
  onError: (err: unknown) => void
}

/** An idle panel whose extract job 7 streams what the test sends. */
async function startAgent(onImported = vi.fn()) {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'startExtract').mockResolvedValue({ job_id: 7 })
  const close = vi.fn()
  let stream: Stream | undefined
  const open = vi.spyOn(api, 'openJobStream').mockImplementation((_slug, _id, _after, handlers) => {
    stream = handlers
    return close
  })
  const view = render(<GetScriptsPanel slug="s" onImported={onImported} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Let an agent extract' }))
  await screen.findByRole('button', { name: 'Stop' })
  return { ...view, open, close, onImported, stream: stream! }
}

const notes = 'Tried KrkrDump, then the dll. Only the first route came out.'
const extracted = ev({ id: 3, stage: 'extract', kind: 'extracted', decision: true, message: "The agent's notes (extract-notes.md)", data: { note: notes } })
const finish = (status: JobOut['status']) => job({ id: 7, stage: 'extract', status, finished_at: '2026-10-22T15:00:00Z' })

test('letting an agent extract shows its live log, Verbose, and leaves only Stop to press', async () => {
  const { open, stream } = await startAgent()
  expect(api.startExtract).toHaveBeenCalledWith('s')
  expect(open).toHaveBeenCalledWith('s', 7, 0, expect.any(Object))
  act(() => stream.onLog(ev({ id: 1, stage: 'extract', kind: 'output', message: '{"type":"assistant","text":"Looking at the archives"}' })))
  expect(screen.getByRole('button', { name: 'Verbose' })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByText(/Looking at the archives/)).toBeInTheDocument()
  expect(screen.getByRole('status')).toHaveTextContent('The agent is working.')
  expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Dump by playing' })).toBeDisabled()
  expect(screen.queryByRole('button', { name: 'Pause' })).not.toBeInTheDocument()
})

test('a second click while the agent is starting does not start another', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  const start = vi.spyOn(api, 'startExtract').mockReturnValue(new Promise(() => {}))
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await userEvent.dblClick(await screen.findByRole('button', { name: 'Let an agent extract' }))
  expect(start).toHaveBeenCalledTimes(1)
})

test('Stop ends the job and cannot be pressed twice', async () => {
  const { stream } = await startAgent()
  const stop = vi.spyOn(api, 'stopJob').mockResolvedValue(job({ id: 7, status: 'cancelled' }))
  await userEvent.dblClick(screen.getByRole('button', { name: 'Stop' }))
  expect(stop).toHaveBeenCalledTimes(1)
  expect(stop).toHaveBeenCalledWith('s', 7)
  act(() => stream.onJob(finish('cancelled')))
  expect(screen.getByRole('status')).toHaveTextContent('Stopped. Nothing was imported.')
  expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Dump by playing' })).toBeEnabled()
  expect(screen.queryByRole('button', { name: 'Stop' })).not.toBeInTheDocument()
})

test('a Stop that is refused shows why and can be tried again', async () => {
  await startAgent()
  vi.spyOn(api, 'stopJob').mockRejectedValue(new ApiError(409, { detail: 'the job already ended' }))
  await userEvent.click(screen.getByRole('button', { name: 'Stop' }))
  expect(await findToast()).toHaveTextContent('the job already ended')
  expect(screen.getByRole('button', { name: 'Stop' })).toBeEnabled()
})

test('a job that ends done shows the agent notes and the import, and reports it', async () => {
  const { stream, close, onImported, rerender } = await startAgent()
  act(() => {
    stream.onLog(ev({ id: 1, stage: 'extract', kind: 'output', message: 'working' }))
    stream.onLog(extracted)
    stream.onLog(ev({ id: 4, stage: 'extract', kind: 'info', message: 'Downloaded: tool.zip (SHA-256 abc)', data: { downloads: { 'tool.zip': 'abc' } } }))
    stream.onLog(ev({ id: 5, stage: 'extract', kind: 'info', message: 'Imported: 5 new, 1 kept, 0 moved, 0 orphaned lines', data: summary }))
    stream.onJob(finish('done'))
  })
  expect(within(screen.getByRole('region', { name: "The agent's notes" })).getByText(notes)).toBeInTheDocument()
  expect(screen.getByText('Kept 1, moved 0, new 5, orphaned 0')).toBeInTheDocument()
  expect(onImported).toHaveBeenCalledTimes(1)
  expect(onImported).toHaveBeenCalledWith(summary)
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Dump by playing' })).toBeEnabled()
  expect(close).not.toHaveBeenCalled() // openJobStream closes itself once the job has finished
  const again = vi.fn()
  rerender(<GetScriptsPanel slug="s" onImported={again} />) // the page re-renders with a new callback
  expect(again).not.toHaveBeenCalled()
  expect(onImported).toHaveBeenCalledTimes(1)
})

test('a job that ends with errors says why, keeps the notes, and keeps both ways open', async () => {
  const { stream, onImported } = await startAgent()
  act(() => {
    stream.onLog(extracted)
    stream.onLog(ev({ id: 4, stage: 'extract', kind: 'failed', decision: true, message: 'No raw scripts were found.' }))
    stream.onJob(finish('done_with_errors'))
  })
  expect(screen.getByRole('alert')).toHaveTextContent('No raw scripts were found.')
  expect(within(screen.getByRole('region', { name: "The agent's notes" })).getByText(notes)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Dump by playing' })).toBeEnabled()
  expect(onImported).not.toHaveBeenCalled()
})

test('a failed job shows its last failure and offers both ways again', async () => {
  const { stream, onImported } = await startAgent()
  act(() => {
    stream.onLog(ev({ id: 1, stage: 'extract', kind: 'failed', decision: true, message: 'The agent timed out after 30 minutes and was stopped.' }))
    stream.onJob(finish('failed'))
  })
  expect(screen.getByRole('alert')).toHaveTextContent('The agent timed out after 30 minutes and was stopped.')
  expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Dump by playing' })).toBeEnabled()
  expect(onImported).not.toHaveBeenCalled()
})

test('a start refused for the missing agy path shows that message and opens no stream', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'startExtract').mockRejectedValue(new ApiError(422, { detail: 'set the agy path in Settings' }))
  const open = vi.spyOn(api, 'openJobStream')
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Let an agent extract' }))
  expect(await findToast()).toHaveTextContent('set the agy path in Settings')
  expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeEnabled()
  expect(open).not.toHaveBeenCalled()
})

test('a stream that cannot be read shows an error, and leaving closes the stream', async () => {
  const { stream, close, unmount } = await startAgent()
  act(() => stream.onError(new ApiError(500, null)))
  expect(screen.getByRole('alert')).toHaveTextContent('Could not follow the agent.')
  unmount()
  expect(close).toHaveBeenCalledTimes(1)
})

test('another run after one ended starts with an empty log', async () => {
  const { stream } = await startAgent()
  act(() => {
    stream.onLog(ev({ id: 1, stage: 'extract', kind: 'output', message: 'first run line' }))
    stream.onJob(finish('cancelled'))
  })
  vi.spyOn(api, 'startExtract').mockResolvedValue({ job_id: 8 })
  await userEvent.click(screen.getByRole('button', { name: 'Let an agent extract' }))
  await screen.findByRole('button', { name: 'Stop' })
  expect(api.openJobStream).toHaveBeenLastCalledWith('s', 8, 0, expect.any(Object))
  expect(screen.queryByText('first run line')).not.toBeInTheDocument()
})

test('opening the panel while an agent works follows that job, and only Stop can be pressed', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'getExtract').mockResolvedValue({ job_id: 7, runner: null, mode: 'approval', approval: null })
  let stream: Stream | undefined
  const open = vi.spyOn(api, 'openJobStream').mockImplementation((_slug, _id, _after, handlers) => {
    stream = handlers
    return () => {}
  })
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  expect(await screen.findByRole('button', { name: 'Stop' })).toBeEnabled()
  expect(open).toHaveBeenCalledWith('s', 7, 0, expect.any(Object)) // the whole log again, from its first event
  expect(screen.getByRole('status')).toHaveTextContent('The agent is working.')
  expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeDisabled()
  expect(await screen.findByRole('button', { name: 'Dump by playing' })).toBeDisabled()
  act(() => stream!.onLog(ev({ id: 1, stage: 'extract', kind: 'output', message: 'still reading the archives' })))
  expect(screen.getByText('still reading the archives')).toBeInTheDocument()
  const stop = vi.spyOn(api, 'stopJob').mockResolvedValue(job({ id: 7, status: 'cancelled' }))
  await userEvent.click(screen.getByRole('button', { name: 'Stop' }))
  expect(stop).toHaveBeenCalledWith('s', 7)
})

test('no agent working leaves the panel idle, and opens no stream', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  const open = vi.spyOn(api, 'openJobStream')
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  expect(await screen.findByRole('button', { name: 'Dump by playing' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeEnabled()
  expect(screen.queryByRole('button', { name: 'Stop' })).not.toBeInTheDocument()
  expect(open).not.toHaveBeenCalled()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('a failed check for a running agent says so, and the panel still works', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'getExtract').mockRejectedValue(new ApiError(500, null))
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not check whether an agent is working.')
  // the alert can land before the dump status is in and the agent button appears
  expect(await screen.findByRole('button', { name: 'Let an agent extract' })).toBeEnabled()
})

test('a dump in progress keeps the agent from starting until the dump is finished', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(running(2))
  vi.spyOn(api, 'finishDump').mockResolvedValue(finished)
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  const finish = await screen.findByRole('button', { name: 'Finish dump' }) // the dump status is in
  await waitFor(() => expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeDisabled())
  await userEvent.click(finish)
  expect(await screen.findByText('Kept 1, moved 0, new 5, orphaned 0')).toBeInTheDocument()
  await waitFor(() => expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeEnabled())
})

test('shows and starts the bundled tools, locking the other ways', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  const start = vi.spyOn(api, 'startCxdecExtract').mockResolvedValue({ job_id: 7 })
  const open = vi.spyOn(api, 'openJobStream').mockReturnValue(() => {})
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Extract with bundled tools' }))
  expect(start).toHaveBeenCalledWith('s')
  expect(await screen.findByText(/The bundled tools are working/)).toBeInTheDocument()
  expect(open).toHaveBeenCalledWith('s', 7, 0, expect.any(Object))
  expect(screen.getByRole('button', { name: 'Dump by playing' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeDisabled()
})

test('a kirikiri project keeps all three ways, with no explainer lines', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  render(<GetScriptsPanel slug="s" engine="kirikiri" onImported={vi.fn()} />)
  expect(await screen.findByRole('button', { name: 'Dump by playing' })).toBeEnabled()
  expect(screen.queryByText(/Tries GARbro/)).not.toBeInTheDocument()
  expect(screen.queryByText(/saves the raw scripts it reads while you play/)).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Extract with bundled tools' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeEnabled()
})

const YURIS_INTRO = "Reads the game's .ypf archives and each story script with VNTextPatch and saves them for import, without running the game. The game folder is not changed."

test('a yu-ris project is offered only Extract with bundled tools, with its own intro, without host actions', async () => {
  const dump = vi.spyOn(api, 'getDump')
  const settings = vi.mocked(api.getSettings)
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />, { engine: 'yuris', isHost: false, hostActions: false })
  expect(await screen.findByRole('button', { name: 'Extract with bundled tools' })).toBeEnabled()
  expect(screen.getByText(YURIS_INTRO)).toBeInTheDocument()
  expect(screen.queryByText(/GARbro/)).not.toBeInTheDocument()
  expect(screen.queryByText(/Turn on Allow host actions from the LAN/)).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Dump by playing' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Let an agent extract' })).not.toBeInTheDocument()
  expect(dump).not.toHaveBeenCalled()
  expect(settings).not.toHaveBeenCalled()
})

test('autoStart starts the yu-ris extraction once', async () => {
  const start = vi.spyOn(api, 'startCxdecExtract').mockResolvedValue({ job_id: 7 })
  vi.spyOn(api, 'openJobStream').mockReturnValue(() => {})
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} autoStart />, { engine: 'yuris' })
  expect(await screen.findByText(/The bundled tools are working/)).toBeInTheDocument()
  expect(start).toHaveBeenCalledTimes(1)
})

const HIBIKI_INTRO = "Reads the game's executable and .dat archives directly and imports each .ks script, without running or changing the game."

test('a hibiki project imports its raw scripts as a streaming job', async () => {
  const start = vi.spyOn(api, 'startCxdecExtract').mockResolvedValue({ job_id: 7 })
  let stream!: Stream
  const open = vi.spyOn(api, 'openJobStream').mockImplementation((_slug, _id, _after, handlers) => {
    stream = handlers
    return () => {}
  })
  const onImported = vi.fn()
  render(<GetScriptsPanel slug="s" onImported={onImported} />, { engine: 'hibiki', isHost: false, hostActions: false })
  expect(await screen.findByRole('button', { name: 'Import raw scripts' })).toBeEnabled()
  expect(screen.getByText(HIBIKI_INTRO)).toBeInTheDocument()
  expect(screen.queryByText(/Turn on Allow host actions from the LAN/)).not.toBeInTheDocument()
  expect(open).not.toHaveBeenCalled() // nothing was running, so the panel opens no stream yet
  await userEvent.click(screen.getByRole('button', { name: 'Import raw scripts' }))
  expect(start).toHaveBeenCalledWith('s')
  expect(await screen.findByText('Reading and importing the scripts. Stop ends it without importing anything.')).toBeInTheDocument()
  expect(open).toHaveBeenCalledWith('s', 7, 0, expect.any(Object))
  act(() => stream.onLog(ev({ id: 1, stage: 'extract', kind: 'output', message: 'reading the game executable' })))
  expect(screen.getByText('reading the game executable')).toBeInTheDocument()
  act(() => {
    stream.onLog(ev({ id: 2, stage: 'extract', kind: 'info', message: 'Imported: 5 new, 1 kept, 0 moved, 0 orphaned lines', data: summary }))
    stream.onJob(finish('done'))
  })
  expect(await screen.findByText('Kept 1, moved 0, new 5, orphaned 0')).toBeInTheDocument()
  expect(onImported).toHaveBeenCalledWith(summary)
})

test('a catsystem2 project imports its raw scripts with its own intro, without host actions', async () => {
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />, { engine: 'catsystem2', isHost: false, hostActions: false })
  expect(await screen.findByRole('button', { name: 'Import raw scripts' })).toBeEnabled()
  expect(screen.getByText("Reads the game's executable and .int archives directly and imports each .cst script, without running or changing the game.")).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Extract with bundled tools' })).not.toBeInTheDocument()
})

test('an nscripter2 project imports its raw scripts with its own intro, without host actions', async () => {
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />, { engine: 'nscripter2', isHost: false, hostActions: false })
  expect(await screen.findByRole('button', { name: 'Import raw scripts' })).toBeEnabled()
  expect(screen.getByText("Reads the game's .ns2 archives and loose .txt scripts directly and imports each scene, without running or changing the game.")).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Extract with bundled tools' })).not.toBeInTheDocument()
})

test('a tyranoscript project imports its raw scripts with its own intro, without host actions', async () => {
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />, { engine: 'tyranoscript', isHost: false, hostActions: false })
  expect(await screen.findByRole('button', { name: 'Import raw scripts' })).toBeEnabled()
  expect(screen.getByText("Reads the game's app.asar directly and imports each .ks script, without running or changing the game.")).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Extract with bundled tools' })).not.toBeInTheDocument()
})

const ARTEMIS_INTRO = "Reads the game's .pfs archives with GARbro and saves each story script for import, without running the game. Scripts are .ast scenes or scenario/*.lua; both come through this button. The game folder is not changed."

test('an artemis project is offered only Extract with bundled tools, with its own intro, without host actions', async () => {
  const dump = vi.spyOn(api, 'getDump')
  const settings = vi.mocked(api.getSettings)
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />, { engine: 'artemis', isHost: false, hostActions: false })
  expect(await screen.findByRole('button', { name: 'Extract with bundled tools' })).toBeEnabled()
  expect(screen.getByText(ARTEMIS_INTRO)).toBeInTheDocument()
  expect(screen.queryByText(/Turn on Allow host actions from the LAN/)).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Dump by playing' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Let an agent extract' })).not.toBeInTheDocument()
  expect(dump).not.toHaveBeenCalled()
  expect(settings).not.toHaveBeenCalled()
})

const SIGLUS_INTRO = "Reads Scene.pck with siglus-ssu and saves each scene's source and text table for import, without running the game. The game folder is not changed."

test('an AdvHD project gets Extract with bundled tools only', async () => {
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />, { engine: 'advhd', isHost: false, hostActions: false })
  expect(await screen.findByRole('button', { name: 'Extract with bundled tools' })).toBeInTheDocument()
  expect(screen.queryByText(/Dump by playing/)).not.toBeInTheDocument()
})

test('an AdvHD extraction needs no host', async () => {
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />, { engine: 'advhd' })
  expect(await screen.findByRole('button', { name: 'Extract with bundled tools' })).toBeEnabled()
})

test('a siglus project is offered only Extract with bundled tools, with its own intro, without host actions', async () => {
  const dump = vi.spyOn(api, 'getDump')
  const settings = vi.mocked(api.getSettings)
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />, { engine: 'siglus', isHost: false, hostActions: false })
  expect(await screen.findByRole('button', { name: 'Extract with bundled tools' })).toBeEnabled()
  expect(screen.getByText(SIGLUS_INTRO)).toBeInTheDocument()
  expect(screen.queryByText(/GARbro/)).not.toBeInTheDocument()
  expect(screen.queryByText(/Turn on Allow host actions from the LAN/)).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Dump by playing' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Let an agent extract' })).not.toBeInTheDocument()
  expect(dump).not.toHaveBeenCalled()
  expect(settings).not.toHaveBeenCalled()
})

test('autoStart starts the siglus extraction once', async () => {
  const start = vi.spyOn(api, 'startCxdecExtract').mockResolvedValue({ job_id: 7 })
  vi.spyOn(api, 'openJobStream').mockReturnValue(() => {})
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} autoStart />, { engine: 'siglus' })
  expect(await screen.findByText(/The bundled tools are working/)).toBeInTheDocument()
  expect(start).toHaveBeenCalledTimes(1)
})

test('lists Let an agent extract last', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await screen.findByRole('button', { name: 'Let an agent extract' })
  expect(screen.getAllByRole('button').map((b) => b.textContent)).toEqual(['Dump by playing', 'Extract with bundled tools', 'Let an agent extract'])
})

test('follows a running cxdec job in its own section', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'getExtract').mockResolvedValue({ job_id: 7, method: 'cxdec', runner: null, mode: 'approval', approval: null })
  let stream: Stream | undefined
  vi.spyOn(api, 'openJobStream').mockImplementation((_slug, _id, _after, handlers) => { stream = handlers; return () => {} })
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  expect(await screen.findByText(/The bundled tools are working/)).toBeInTheDocument()
  expect(screen.queryByText(/The agent is working/)).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeDisabled()
  expect(await screen.findByRole('button', { name: 'Dump by playing' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Stop' })).toBeEnabled()
  act(() => stream!.onLog(ev({ id: 1, stage: 'extract', kind: 'output', message: 'cxdec output' })))
  expect(screen.getByText('cxdec output')).toBeInTheDocument()
})

test('cxdec failure omits agent notes and a done job reports its import', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'getExtract').mockResolvedValue({ job_id: 7, method: 'cxdec', runner: null, mode: 'approval', approval: null })
  vi.spyOn(api, 'startCxdecExtract').mockResolvedValue({ job_id: 8 })
  let stream: Stream | undefined
  vi.spyOn(api, 'openJobStream').mockImplementation((_slug, _id, _after, handlers) => { stream = handlers; return () => {} })
  const onImported = vi.fn()
  render(<GetScriptsPanel slug="s" onImported={onImported} />)
  await screen.findByText(/The bundled tools are working/)
  act(() => { stream!.onLog(extracted); stream!.onJob(finish('failed')) })
  expect(screen.getByRole('alert')).toHaveTextContent('No bundled tool could extract the raw scripts.')
  expect(screen.queryByRole('region', { name: "The agent's notes" })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Extract with bundled tools' }))
  await screen.findByText(/The bundled tools are working/)
  act(() => { stream!.onLog(ev({ id: 5, stage: 'extract', kind: 'info', data: summary })); stream!.onJob(finish('done')) })
  expect(onImported).toHaveBeenCalledWith(summary)
})

test('both extract methods are locked while a dump starts', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'startDump').mockReturnValue(new Promise(() => {}))
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Dump by playing' }))
  expect(screen.getByRole('button', { name: 'Extract with bundled tools' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeDisabled()
})

test('host actions off disables both extract methods with the LAN note', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  rtlRender(<IsHostContext.Provider value={false}><HostActionsContext.Provider value={false}><GetScriptsPanel slug="s" onImported={vi.fn()} /></HostActionsContext.Provider></IsHostContext.Provider>)
  expect(await screen.findByRole('button', { name: 'Extract with bundled tools' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeDisabled()
  expect(screen.getAllByText(/Turn on Allow host actions from the LAN/).length).toBeGreaterThan(0)
})

test('all ways wait for both initial status checks', async () => {
  let resolveExtract!: (value: { job_id: number | null }) => void
  vi.spyOn(api, 'getExtract').mockReturnValue(new Promise((resolve) => { resolveExtract = resolve }))
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  expect(screen.queryByRole('button', { name: 'Dump by playing' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Let an agent extract' })).not.toBeInTheDocument()
  act(() => resolveExtract({ job_id: null }))
  expect(await screen.findByRole('button', { name: 'Extract with bundled tools' })).toBeEnabled()
})

test('cxdec and dump are locked while the agent is starting', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'startExtract').mockReturnValue(new Promise(() => {}))
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Let an agent extract' }))
  expect(screen.getByRole('button', { name: 'Extract with bundled tools' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Dump by playing' })).toBeDisabled()
})

test('agent start waits for runner save', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'getSettings').mockResolvedValue({ runners: [{ name: 'api', type: 'api', base_url: null, model: '', json_mode: false, max_concurrency: 1, chunk_size: 30, timeout_s: 60, reasoning: 'default', batch: false, has_key: false }], host: {} as import('../../types').HostSettings })
  let finish!: (value: { runner: string | null }) => void
  vi.spyOn(api, 'putExtractRunner').mockReturnValue(new Promise(resolve => { finish = resolve }))
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await screen.findByRole('option', { name: 'api' })
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Runner' }), 'api')
  expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeDisabled()
  await act(async () => finish({ runner: 'api' }))
  expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeEnabled()
})

test('a failed settings load disables runner controls without claiming the saved runner is missing', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'getExtract').mockResolvedValue({ job_id: null, runner: 'saved', mode: 'approval', approval: null })
  vi.spyOn(api, 'getSettings').mockRejectedValue(new ApiError(500, { detail: 'settings unavailable' }))
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  expect(await screen.findByRole('alert')).toHaveTextContent('settings unavailable')
  expect(screen.queryByRole('option', { name: 'saved (missing)' })).toBeNull()
  expect(await screen.findByRole('combobox', { name: 'Runner' })).toBeDisabled()
})

test('a settings failure preserves the saved runner identity and blocks agent start', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'getExtract').mockResolvedValue({ job_id: null, runner: 'saved-api', mode: 'yolo', approval: null })
  vi.spyOn(api, 'getSettings').mockRejectedValue(new ApiError(500, { detail: 'settings unavailable' }))
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  expect(await screen.findByRole('combobox', { name: 'Runner' })).toHaveValue('saved-api')
  expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeDisabled()
})

test('a settings load error clears when switching projects and the next load succeeds', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'getSettings').mockRejectedValueOnce(new ApiError(500, { detail: 'settings unavailable' })).mockResolvedValue({ runners: [], host: {} as import('../../types').HostSettings })
  const { rerender } = render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  expect(await screen.findByRole('alert')).toHaveTextContent('settings unavailable')
  rerender(<IsHostContext.Provider value><HostActionsContext.Provider value><GetScriptsPanel slug="next" onImported={vi.fn()} /></HostActionsContext.Provider></IsHostContext.Provider>)
  await waitFor(() => expect(screen.queryByText('settings unavailable')).toBeNull())
})

test('a pending approval from getExtract shows the card while the agent runs, and it goes when the next poll has none', async () => {
  vi.useFakeTimers()
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'openJobStream').mockReturnValue(() => {})
  const approval = { id: 3, program: 'tool.exe', sha256: 'abc', url: null, args: [], reason: 'Extract', state: 'pending' as const }
  vi.spyOn(api, 'getExtract').mockResolvedValueOnce({ job_id: 7, method: 'agent', runner: null, mode: 'approval', approval }).mockResolvedValueOnce({ job_id: 7, method: 'agent', runner: null, mode: 'approval', approval }).mockResolvedValue({ job_id: 7, method: 'agent', runner: null, mode: 'approval', approval: null })
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await act(() => vi.advanceTimersByTimeAsync(0))
  expect(screen.getByText('The agent wants to run a downloaded program')).toBeInTheDocument()
  await act(() => vi.advanceTimersByTimeAsync(5000))
  expect(screen.queryByText('The agent wants to run a downloaded program')).not.toBeInTheDocument()
})

test('an older poll cannot bring back an answered approval', async () => {
  vi.useFakeTimers()
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'openJobStream').mockReturnValue(() => {})
  const approval = { id: 3, program: 'tool.exe', sha256: 'abc', url: null, args: [], reason: 'Extract', state: 'pending' as const }
  const response = { job_id: 7, method: 'agent' as const, runner: null, mode: 'approval' as const, approval }
  let resolve!: (value: typeof response) => void
  vi.spyOn(api, 'getExtract').mockResolvedValueOnce(response).mockResolvedValueOnce(response).mockReturnValueOnce(new Promise(r => { resolve = r }))
  vi.spyOn(api, 'answerExtractApproval').mockResolvedValue(undefined)
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await act(() => vi.advanceTimersByTimeAsync(0))
  await act(() => vi.advanceTimersByTimeAsync(5000))
  await act(async () => { screen.getByRole('button', { name: 'Allow' }).click() })
  await act(async () => resolve(response))
  expect(screen.queryByText('The agent wants to run a downloaded program')).not.toBeInTheDocument()
})

test('Stop hides approval during and after a successful request despite a stale poll', async () => {
  vi.useFakeTimers()
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'openJobStream').mockReturnValue(() => {})
  const approval = { id: 3, program: 'tool.exe', sha256: 'abc', url: null, args: [], reason: 'Extract', state: 'pending' as const }
  const response = { job_id: 7, method: 'agent' as const, runner: null, mode: 'approval' as const, approval }
  let resolvePoll!: (value: typeof response) => void
  let resolveStop!: () => void
  vi.spyOn(api, 'getExtract').mockResolvedValueOnce(response).mockResolvedValueOnce(response).mockReturnValue(new Promise(r => { resolvePoll = r }))
  vi.spyOn(api, 'stopJob').mockReturnValue(new Promise(r => { resolveStop = r }))
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await act(() => vi.advanceTimersByTimeAsync(0))
  await act(() => vi.advanceTimersByTimeAsync(5000))
  await act(async () => { screen.getByRole('button', { name: 'Stop' }).click() })
  expect(screen.queryByRole('button', { name: 'Allow' })).toBeNull()
  await act(async () => { resolveStop(); resolvePoll(response) })
  await act(() => vi.advanceTimersByTimeAsync(5000))
  expect(screen.queryByRole('button', { name: 'Allow' })).toBeNull()
})

test('a failed Stop restores the approval', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'openJobStream').mockReturnValue(() => {})
  const approval = { id: 3, program: 'tool.exe', sha256: 'abc', url: null, args: [], reason: 'Extract', state: 'pending' as const }
  vi.spyOn(api, 'getExtract').mockResolvedValue({ job_id: 7, method: 'agent', runner: null, mode: 'approval', approval })
  let reject!: (error: Error) => void
  vi.spyOn(api, 'stopJob').mockReturnValue(new Promise((_, r) => { reject = r }))
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await screen.findByRole('button', { name: 'Allow' })
  await userEvent.click(screen.getByRole('button', { name: 'Stop' }))
  expect(screen.queryByRole('button', { name: 'Allow' })).toBeNull()
  await act(async () => reject(new Error('failed')))
  expect(await screen.findByRole('button', { name: 'Allow' })).toBeEnabled()
})

test('an answer to an old approval does not remove its replacement', async () => {
  vi.useFakeTimers()
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'openJobStream').mockReturnValue(() => {})
  const approval = { id: 3, program: 'first.exe', sha256: 'abc', url: null, args: [], reason: 'Extract', state: 'pending' as const }
  const response = { job_id: 7, method: 'agent' as const, runner: null, mode: 'approval' as const, approval }
  vi.spyOn(api, 'getExtract').mockResolvedValueOnce(response).mockResolvedValueOnce(response).mockResolvedValue({ ...response, approval: { ...approval, id: 4, program: 'second.exe' } })
  let resolve!: () => void
  vi.spyOn(api, 'answerExtractApproval').mockReturnValue(new Promise(r => { resolve = r }))
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await act(() => vi.advanceTimersByTimeAsync(0))
  await act(async () => { screen.getByRole('button', { name: 'Allow' }).click() })
  await act(() => vi.advanceTimersByTimeAsync(5000))
  expect(screen.getByText('second.exe')).toBeInTheDocument()
  await act(async () => resolve())
  expect(screen.getByText('second.exe')).toBeInTheDocument()
})

test('a slow poll can show approval even after the next poll has started', async () => {
  vi.useFakeTimers()
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'openJobStream').mockReturnValue(() => {})
  const approval = { id: 3, program: 'tool.exe', sha256: 'abc', url: null, args: [], reason: 'Extract', state: 'pending' as const }
  const response = { job_id: 7, method: 'agent' as const, runner: null, mode: 'approval' as const, approval }
  let resolve!: (value: typeof response) => void
  vi.spyOn(api, 'getExtract').mockResolvedValueOnce(response).mockReturnValueOnce(new Promise(r => { resolve = r })).mockReturnValue(new Promise(() => {}))
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await act(() => vi.advanceTimersByTimeAsync(0))
  await act(() => vi.advanceTimersByTimeAsync(5000))
  await act(async () => resolve(response))
  expect(screen.getByRole('button', { name: 'Allow' })).toBeInTheDocument()
})

test('out-of-order answers cannot restore an already answered replacement', async () => {
  vi.useFakeTimers()
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'openJobStream').mockReturnValue(() => {})
  const approval = { id: 3, program: 'first.exe', sha256: 'abc', url: null, args: [], reason: 'Extract', state: 'pending' as const }
  const first = { job_id: 7, method: 'agent' as const, runner: null, mode: 'approval' as const, approval }
  const second = { ...first, approval: { ...approval, id: 4, program: 'second.exe' } }
  let resolvePoll!: (value: typeof second) => void
  vi.spyOn(api, 'getExtract').mockResolvedValueOnce(first).mockResolvedValueOnce(first).mockResolvedValueOnce(second).mockReturnValueOnce(new Promise(r => { resolvePoll = r }))
  let resolveFirst!: () => void
  let resolveSecond!: () => void
  vi.spyOn(api, 'answerExtractApproval').mockReturnValueOnce(new Promise(r => { resolveFirst = r })).mockReturnValueOnce(new Promise(r => { resolveSecond = r }))
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await act(() => vi.advanceTimersByTimeAsync(0))
  await act(async () => { screen.getByRole('button', { name: 'Allow' }).click() })
  await act(() => vi.advanceTimersByTimeAsync(5000))
  await act(async () => { screen.getByRole('button', { name: 'Deny' }).click() })
  await act(() => vi.advanceTimersByTimeAsync(5000))
  await act(async () => resolveSecond())
  await act(async () => resolveFirst())
  await act(async () => resolvePoll(second))
  expect(screen.queryByText('second.exe')).not.toBeInTheDocument()
})

test('an answer from a finished job cannot hide the same approval id in a new job', async () => {
  vi.useFakeTimers()
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  let stream!: Parameters<typeof api.openJobStream>[3]
  vi.spyOn(api, 'openJobStream').mockImplementation((_slug, _id, _after, handlers) => { stream = handlers; return () => {} })
  const approval = { id: 1, program: 'first.exe', sha256: 'abc', url: null, args: [], reason: 'Extract', state: 'pending' as const }
  const first = { job_id: 7, method: 'agent' as const, runner: null, mode: 'approval' as const, approval }
  const second = { ...first, job_id: 8, approval: { ...approval, program: 'second.exe' } }
  vi.spyOn(api, 'getExtract').mockResolvedValueOnce(first).mockResolvedValueOnce(first).mockResolvedValue(second)
  vi.spyOn(api, 'startExtract').mockResolvedValue({ job_id: 8 })
  let resolve!: () => void
  vi.spyOn(api, 'answerExtractApproval').mockReturnValue(new Promise(r => { resolve = r }))
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await act(() => vi.advanceTimersByTimeAsync(0))
  await act(async () => { screen.getByRole('button', { name: 'Allow' }).click() })
  act(() => stream.onJob(finish('cancelled')))
  await act(async () => { screen.getByRole('button', { name: 'Let an agent extract' }).click() })
  await act(() => vi.advanceTimersByTimeAsync(0))
  expect(screen.getByText('second.exe')).toBeInTheDocument()
  await act(async () => resolve())
  expect(screen.getByText('second.exe')).toBeInTheDocument()
})

/** A Kirikiri panel with Extract with bundled tools started as job 7; the test sends what the stream says. */
async function startBundled(onImported = vi.fn(), onFailed = vi.fn()) {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'startCxdecExtract').mockResolvedValue({ job_id: 7 })
  let stream!: Stream
  vi.spyOn(api, 'openJobStream').mockImplementation((_slug, _id, _after, handlers) => { stream = handlers; return () => {} })
  render(<GetScriptsPanel slug="s" onImported={onImported} onFailed={onFailed} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Extract with bundled tools' }))
  await screen.findByText(/The bundled tools are working/)
  return { onImported, onFailed, stream }
}

test('bundled tools that fail call onFailed once', async () => {
  const { stream, onImported, onFailed } = await startBundled()
  act(() => stream.onJob(finish('failed')))
  act(() => stream.onJob(finish('failed'))) // a repeated update of the same job
  expect(onFailed).toHaveBeenCalledTimes(1)
  expect(onImported).not.toHaveBeenCalled()
})

test('a stopped extraction calls onFailed', async () => {
  const { stream, onFailed } = await startBundled()
  act(() => stream.onJob(finish('cancelled')))
  expect(onFailed).toHaveBeenCalledTimes(1)
})

test('an extraction that ends done with no import calls onFailed', async () => {
  const { stream, onFailed } = await startBundled()
  act(() => stream.onJob(finish('done')))
  expect(onFailed).toHaveBeenCalledTimes(1)
})

test('a running extraction does not call onFailed', async () => {
  const { onFailed } = await startBundled()
  expect(onFailed).not.toHaveBeenCalled()
})

test('an extraction that imports does not call onFailed', async () => {
  const { stream, onImported, onFailed } = await startBundled()
  act(() => {
    stream.onLog(ev({ id: 5, stage: 'extract', kind: 'info', message: 'Imported', data: summary }))
    stream.onJob(finish('done'))
  })
  expect(onImported).toHaveBeenCalledTimes(1)
  expect(onFailed).not.toHaveBeenCalled()
})

test('a second extraction that fails calls onFailed again', async () => {
  const { stream, onFailed } = await startBundled()
  act(() => stream.onJob(finish('failed')))
  vi.mocked(api.startCxdecExtract).mockResolvedValue({ job_id: 8 })
  await userEvent.click(screen.getByRole('button', { name: 'Extract with bundled tools' }))
  await screen.findByText(/The bundled tools are working/)
  act(() => stream.onJob(job({ id: 8, stage: 'extract', status: 'failed', finished_at: '2026-10-22T15:05:00Z' })))
  expect(onFailed).toHaveBeenCalledTimes(2)
})

test('a BGI extraction that fails calls onFailed', async () => {
  vi.spyOn(api, 'startCxdecExtract').mockResolvedValue({ job_id: 7 })
  let stream!: Stream
  vi.spyOn(api, 'openJobStream').mockImplementation((_slug, _id, _after, handlers) => { stream = handlers; return () => {} })
  const onFailed = vi.fn()
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} onFailed={onFailed} autoStart />, { engine: 'bgi' })
  await screen.findByText(/The bundled tools are working/)
  expect(onFailed).not.toHaveBeenCalled()
  act(() => stream.onJob(finish('failed')))
  expect(onFailed).toHaveBeenCalledTimes(1)
})

test('a dump whose import fails calls onFailed', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValueOnce(running(2)).mockResolvedValue(idle)
  vi.spyOn(api, 'finishDump').mockRejectedValue(new ApiError(422, { detail: 'parse_error', file: 'a.ks', line: 2, reason: 'unclosed tag' }))
  const onFailed = vi.fn()
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} onFailed={onFailed} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Finish dump' }))
  await screen.findByRole('alert')
  expect(onFailed).toHaveBeenCalledTimes(1)
})

test('a dump that the game still holds open does not call onFailed', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(running(2))
  vi.spyOn(api, 'finishDump').mockRejectedValue(new ApiError(409, { detail: 'close the game first' }))
  const onFailed = vi.fn()
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} onFailed={onFailed} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Finish dump' }))
  await screen.findByRole('alert')
  expect(onFailed).not.toHaveBeenCalled()
})

test('without onFailed, a failed extraction still shows its message', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'startCxdecExtract').mockResolvedValue({ job_id: 7 })
  let stream!: Stream
  vi.spyOn(api, 'openJobStream').mockImplementation((_slug, _id, _after, handlers) => { stream = handlers; return () => {} })
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Extract with bundled tools' }))
  await screen.findByText(/The bundled tools are working/)
  act(() => stream.onJob(finish('failed')))
  expect(screen.getByRole('alert')).toHaveTextContent('No bundled tool could extract the raw scripts.')
})

beforeEach(mountToaster)
