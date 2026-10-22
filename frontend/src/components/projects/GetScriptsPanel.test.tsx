import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ApiError } from '../../services/api'
import * as api from '../../services/api'
import { GetScriptsPanel } from './GetScriptsPanel'

const idle = { running: false, started_at: null, scripts_seen: 0 }
const running = (scripts_seen: number) => ({ running: true, started_at: '2026-10-22T14:05:00+00:00', scripts_seen })
const summary = { kept: 1, moved: 0, new: 5, orphaned: 0, needs_unencrypted_dll: false }
const finished = { dump: { moved: 0, copied: 5, deleted: 5 }, import: summary }

afterEach(() => vi.useRealTimers())

test('starting a dump says what to do next and offers to finish it', async () => {
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  const start = vi.spyOn(api, 'startDump').mockResolvedValue(running(0))
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Dump by playing' }))
  expect(start).toHaveBeenCalledWith('s')
  expect(
    await screen.findByText(/^Dump running since .+, 0 scripts so far\. Skip through every route, then close the game\.$/),
  ).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Finish dump' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Dump by playing' })).not.toBeInTheDocument()
})

test('a dump already running is shown, and its count follows every 5 seconds', async () => {
  vi.useFakeTimers()
  const get = vi.spyOn(api, 'getDump').mockResolvedValueOnce(running(1)).mockResolvedValue(running(4))
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />)
  await act(() => vi.advanceTimersByTimeAsync(0))
  expect(screen.getByText(/1 script so far/)).toBeInTheDocument()
  await act(() => vi.advanceTimersByTimeAsync(4900))
  expect(get).toHaveBeenCalledTimes(1)
  await act(() => vi.advanceTimersByTimeAsync(100))
  expect(get).toHaveBeenCalledTimes(2)
  expect(screen.getByText(/4 scripts so far/)).toBeInTheDocument()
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
  expect(await screen.findByRole('alert')).toHaveTextContent('uninstall the patch first')
  expect(screen.getByRole('button', { name: 'Dump by playing' })).toBeEnabled()
})
