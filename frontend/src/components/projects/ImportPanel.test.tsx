import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { EngineContext, HostActionsContext, IsHostContext } from '../../context'
import { ApiError } from '../../services/api'
import * as api from '../../services/api'
import { ev, job } from '../../test/factories'
import type { ImportSummary, JobOut, EventOut } from '../../types'
import { ImportPanel } from './ImportPanel'

test('asks encryption question then re-posts', async () => {
  const imp = vi
    .spyOn(api, 'importProject')
    .mockRejectedValueOnce(new ApiError(409, { detail: 'needs_encryption_answer' }))
    .mockResolvedValueOnce({ kept: 0, moved: 0, new: 7, orphaned: 0, needs_unencrypted_dll: true })
  render(<ImportPanel slug="s" />)
  await userEvent.click(screen.getByRole('button', { name: /import/i }))
  await userEvent.click(await screen.findByLabelText(/uses encrypted archives/i))
  await userEvent.click(screen.getByRole('button', { name: /continue/i }))
  expect(imp).toHaveBeenLastCalledWith('s', true)
  expect(await screen.findByText(/new 7/i)).toBeInTheDocument()
  expect(screen.getByText(/version\.dll will be installed/)).toBeInTheDocument()
})

test('an import that could not read scripts names them', async () => {
  vi.spyOn(api, 'importProject').mockResolvedValue({
    kept: 1, moved: 0, new: 5, orphaned: 0, needs_unencrypted_dll: false, unreadable: ['008_com_01'],
  })
  render(<ImportPanel slug="s" />)
  await userEvent.click(screen.getByRole('button', { name: /import/i }))
  expect(await screen.findByText('1 script could not be read. Its lines are not imported:')).toBeInTheDocument()
  expect(screen.getByText('008_com_01')).toBeInTheDocument()
})

test('parse error shows file and line, and reports the failure', async () => {
  vi.spyOn(api, 'importProject').mockRejectedValue(
    new ApiError(422, { detail: 'parse_error', file: 'a.ks', line: 2, reason: 'unclosed tag' }),
  )
  const onFailed = vi.fn()
  render(<ImportPanel slug="s" onFailed={onFailed} />)
  await userEvent.click(screen.getByRole('button', { name: /import/i }))
  expect(await screen.findByText('a.ks:2 unclosed tag')).toBeInTheDocument()
  expect(onFailed).toHaveBeenCalledTimes(1)
})

test('encrypted archive error shows the backend message', async () => {
  vi.spyOn(api, 'importProject').mockRejectedValue(
    new ApiError(409, { detail: 'encrypted', message: 'The game is encrypted. Extract it first.' }),
  )
  render(<ImportPanel slug="s" />)
  await userEvent.click(screen.getByRole('button', { name: /import/i }))
  expect(await screen.findByText('The game is encrypted. Extract it first.')).toBeInTheDocument()
})

test('other errors show the detail text, never raw JSON', async () => {
  vi.spyOn(api, 'importProject').mockRejectedValue(new ApiError(424, { detail: 'KirikiriTools is missing' }))
  render(<ImportPanel slug="s" />)
  await userEvent.click(screen.getByRole('button', { name: /import/i }))
  expect(await screen.findByText('KirikiriTools is missing')).toBeInTheDocument()
})

test('autoStart imports once on mount and reports the summary', async () => {
  const summary = { kept: 1, moved: 2, new: 3, orphaned: 4, needs_unencrypted_dll: false }
  const imp = vi.spyOn(api, 'importProject').mockResolvedValue(summary)
  const onImported = vi.fn()
  render(<ImportPanel slug="s" autoStart onImported={onImported} />)
  expect(await screen.findByText('Kept 1, moved 2, new 3, orphaned 4')).toBeInTheDocument()
  expect(imp).toHaveBeenCalledTimes(1)
  expect(imp).toHaveBeenCalledWith('s', undefined)
  expect(onImported).toHaveBeenCalledWith(summary)
})

describe('an encrypted game', () => {
  const encrypted = new ApiError(409, { detail: 'encrypted', message: 'The raw scripts are encrypted.' })

  function renderPanel(isHost: boolean, onImported = vi.fn(), hostActions = isHost) {
    vi.spyOn(api, 'importProject').mockRejectedValue(encrypted)
    vi.spyOn(api, 'getSettings').mockResolvedValue({ runners: [], host: {} as import('../../types').HostSettings })
    vi.spyOn(api, 'getDump').mockResolvedValue({ running: false, started_at: null, scripts_seen: 0 })
    vi.spyOn(api, 'getExtract').mockResolvedValue({ job_id: null, runner: null, mode: 'approval', approval: null })
    render(
      <IsHostContext.Provider value={isHost}>
        <HostActionsContext.Provider value={hostActions}>
          <ImportPanel slug="s" onImported={onImported} />
        </HostActionsContext.Provider>
      </IsHostContext.Provider>,
    )
    return userEvent.click(screen.getByRole('button', { name: /import/i }))
  }

  test('offers the host a way to get the raw scripts, and takes the import it made', async () => {
    const summary = { kept: 0, moved: 0, new: 5, orphaned: 0, needs_unencrypted_dll: false }
    const onImported = vi.fn()
    await renderPanel(true, onImported)
    expect(await screen.findByText('The raw scripts are encrypted.')).toBeInTheDocument()
    vi.spyOn(api, 'startDump').mockResolvedValue({ running: true, started_at: '2026-10-22T14:05:00+00:00', scripts_seen: 0 })
    vi.spyOn(api, 'finishDump').mockResolvedValue({ dump: { moved: 0, copied: 5, deleted: 5 }, import: summary })
    await userEvent.click(await screen.findByRole('button', { name: 'Dump by playing' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Finish dump' }))
    expect(await screen.findByText('Kept 0, moved 0, new 5, orphaned 0')).toBeInTheDocument()
    expect(onImported).toHaveBeenCalledWith(summary)
    expect(screen.queryByRole('button', { name: 'Finish dump' })).not.toBeInTheDocument()
  })

  test('keeps the agent notes and its import on screen once the agent is done, with the counts once', async () => {
    const summary = { kept: 0, moved: 0, new: 5, orphaned: 0, needs_unencrypted_dll: false }
    const notes = 'Only the first route came out.'
    const onImported = vi.fn()
    await renderPanel(true, onImported)
    vi.spyOn(api, 'startExtract').mockResolvedValue({ job_id: 7 })
    let stream: { onLog: (e: EventOut) => void; onJob: (j: JobOut) => void } | undefined
    vi.spyOn(api, 'openJobStream').mockImplementation((_slug, _id, _after, handlers) => {
      stream = handlers
      return () => {}
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Let an agent extract' }))
    await screen.findByRole('button', { name: 'Stop' })
    act(() => {
      stream!.onLog(ev({ id: 1, stage: 'extract', kind: 'extracted', decision: true, message: "The agent's notes (extract-notes.md)", data: { note: notes } }))
      stream!.onLog(ev({ id: 2, stage: 'extract', kind: 'info', message: 'Imported: 5 new, 0 kept, 0 moved, 0 orphaned lines', data: summary }))
      stream!.onJob(job({ id: 7, stage: 'extract', status: 'done', finished_at: '2026-10-22T15:00:00Z' }))
    })
    expect(onImported).toHaveBeenCalledWith(summary)
    expect(within(screen.getByRole('region', { name: "The agent's notes" })).getByText(notes)).toBeInTheDocument()
    expect(screen.getByText('Kept 0, moved 0, new 5, orphaned 0')).toBeInTheDocument() // one result, not two
    expect(screen.queryByText('The raw scripts are encrypted.')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Let an agent extract' })).toBeEnabled()
  })

  test('importing again after the panel was shown takes the panel away', async () => {
    await renderPanel(true)
    expect(await screen.findByRole('button', { name: 'Let an agent extract' })).toBeInTheDocument()
    vi.spyOn(api, 'importProject').mockResolvedValue({ kept: 1, moved: 0, new: 0, orphaned: 0, needs_unencrypted_dll: false })
    await userEvent.click(screen.getByRole('button', { name: 'Import raw scripts' }))
    expect(await screen.findByText('Kept 1, moved 0, new 0, orphaned 0')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Let an agent extract' })).not.toBeInTheDocument()
  })

  test('offers a LAN device with host actions on the agent, with Dump by playing disabled', async () => {
    await renderPanel(false, vi.fn(), true)
    expect(await screen.findByRole('button', { name: 'Let an agent extract' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Dump by playing' })).toBeDisabled()
  })

  test('offers a LAN viewer nothing, since getting the scripts needs host actions', async () => {
    await renderPanel(false)
    expect(await screen.findByText('The raw scripts are encrypted.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Dump by playing' })).not.toBeInTheDocument()
    expect(api.getDump).not.toHaveBeenCalled()
  })
})

describe('a game whose scripts are not extracted yet', () => {
  const needsExtraction = new ApiError(409, { detail: 'needs_extraction', message: 'Not extracted yet' })

  async function renderPanel(engine: string, hostActions: boolean) {
    vi.spyOn(api, 'importProject').mockRejectedValue(needsExtraction)
    vi.spyOn(api, 'getSettings').mockResolvedValue({ runners: [], host: {} as import('../../types').HostSettings })
    vi.spyOn(api, 'getDump').mockResolvedValue({ running: false, started_at: null, scripts_seen: 0 })
    vi.spyOn(api, 'getExtract').mockResolvedValue({ job_id: null, runner: null, mode: 'approval', approval: null })
    render(
      <EngineContext.Provider value={engine}>
        <HostActionsContext.Provider value={hostActions}>
          <ImportPanel slug="s" />
        </HostActionsContext.Provider>
      </EngineContext.Provider>,
    )
    await userEvent.click(screen.getByRole('button', { name: /import/i }))
  }

  test('needs_extraction opens the panel for a bgi project', async () => {
    await renderPanel('bgi', false)
    expect(await screen.findByRole('alert')).toHaveTextContent('Not extracted yet')
    expect(await screen.findByRole('button', { name: 'Extract with bundled tools' })).toBeEnabled()
  })

  test('needs_extraction opens the panel for a yu-ris project', async () => {
    await renderPanel('yuris', false)
    expect(await screen.findByRole('alert')).toHaveTextContent('Not extracted yet')
    expect(await screen.findByRole('button', { name: 'Extract with bundled tools' })).toBeEnabled()
  })

  test('needs_extraction opens the panel for a siglus project', async () => {
    await renderPanel('siglus', false)
    expect(await screen.findByRole('alert')).toHaveTextContent('Not extracted yet')
    expect(await screen.findByRole('button', { name: 'Extract with bundled tools' })).toBeEnabled()
  })

  test('needs_extraction does not open the Kirikiri panel without host actions', async () => {
    await renderPanel('kirikiri', false)
    expect(await screen.findByRole('alert')).toHaveTextContent('Not extracted yet')
    expect(screen.queryByRole('button', { name: 'Extract with bundled tools' })).not.toBeInTheDocument()
  })
})

test('a way that fails inside the panel reaches onFailed too', async () => {
  vi.spyOn(api, 'importProject').mockRejectedValue(new ApiError(409, { detail: 'needs_extraction', message: 'Not extracted yet' }))
  vi.spyOn(api, 'getSettings').mockResolvedValue({ runners: [], host: {} as import('../../types').HostSettings })
  vi.spyOn(api, 'getDump').mockResolvedValue({ running: false, started_at: null, scripts_seen: 0 })
  vi.spyOn(api, 'getExtract').mockResolvedValue({ job_id: null, runner: null, mode: 'approval', approval: null })
  vi.spyOn(api, 'startCxdecExtract').mockResolvedValue({ job_id: 7 })
  let stream: { onLog: (e: EventOut) => void; onJob: (j: JobOut) => void } | undefined
  vi.spyOn(api, 'openJobStream').mockImplementation((_slug, _id, _after, handlers) => {
    stream = handlers
    return () => {}
  })
  const onFailed = vi.fn()
  render(
    <HostActionsContext.Provider value={true}>
      <ImportPanel slug="s" onFailed={onFailed} />
    </HostActionsContext.Provider>,
  )
  await userEvent.click(screen.getByRole('button', { name: /import/i }))
  await userEvent.click(await screen.findByRole('button', { name: 'Extract with bundled tools' }))
  await screen.findByText(/The bundled tools are working/)
  expect(onFailed).toHaveBeenCalledTimes(1) // the import itself
  act(() => stream!.onJob(job({ id: 7, stage: 'extract', status: 'failed', finished_at: '2026-10-22T15:00:00Z' })))
  expect(onFailed).toHaveBeenCalledTimes(2)
})

test('shows the live log when the import returns events', async () => {
  vi.spyOn(api, 'importProject').mockResolvedValue({
    kept: 2, moved: 0, new: 3, orphaned: 0, needs_unencrypted_dll: false,
    events: [ev({ id: 1, stage: 'import', kind: 'info', message: 'Read 5 files' })],
  })
  render(<ImportPanel slug="s" />)
  await userEvent.click(screen.getByRole('button', { name: /import/i }))
  expect(await screen.findByText(/Kept 2/)).toBeInTheDocument()
  expect(screen.getByText('Live log')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Import' })).toBeInTheDocument()
  expect(screen.getByText('Read 5 files')).toBeInTheDocument()
})

test('shows the live log when a failed import returns events, and filters it', async () => {
  vi.spyOn(api, 'importProject').mockRejectedValue(
    new ApiError(422, {
      detail: 'parse_error', file: 'a.ks', line: 2, reason: 'bad',
      events: [
        ev({ id: 1, stage: 'import', kind: 'info', decision: true, message: 'checked files' }),
        ev({ id: 2, stage: 'import', kind: 'failed', message: 'could not read a.ks' }),
      ],
    }),
  )
  render(<ImportPanel slug="s" />)
  await userEvent.click(screen.getByRole('button', { name: /import/i }))
  expect(await screen.findByRole('alert')).toHaveTextContent('a.ks:2 bad')
  expect(screen.getByText('Live log')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Import' })).toBeInTheDocument()
  expect(screen.getByText('checked files')).toBeInTheDocument()
  expect(screen.getByText('could not read a.ks')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Errors' }))
  expect(screen.queryByText('checked files')).not.toBeInTheDocument()
  expect(screen.getByText('could not read a.ks')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Decisions' }))
  expect(screen.getByText('checked files')).toBeInTheDocument()
  expect(screen.queryByText('could not read a.ks')).not.toBeInTheDocument()
})

test('restarting the import clears the previous events while busy', async () => {
  vi.spyOn(api, 'importProject').mockRejectedValueOnce(
    new ApiError(422, { detail: 'parse_error', file: 'a.ks', line: 2, reason: 'bad', events: [ev({ message: 'old event' })] }),
  )
  render(<ImportPanel slug="s" />)
  await userEvent.click(screen.getByRole('button', { name: /import/i }))
  expect(await screen.findByText('old event')).toBeInTheDocument()

  let resolve!: (summary: ImportSummary) => void
  vi.spyOn(api, 'importProject').mockImplementation(() => new Promise((r) => {
    resolve = r
  }))
  await userEvent.click(screen.getByRole('button', { name: /import/i }))
  expect(screen.queryByText('Live log')).not.toBeInTheDocument()

  await act(async () => {
    resolve({ kept: 1, moved: 0, new: 0, orphaned: 0, needs_unencrypted_dll: false })
  })
  expect(await screen.findByText(/Kept 1/)).toBeInTheDocument()
  expect(screen.queryByText('Live log')).not.toBeInTheDocument()
})
