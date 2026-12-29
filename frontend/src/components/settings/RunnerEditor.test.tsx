import { useState } from 'react'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import { ApiError } from '../../services/api'
import type { RunnerUpdate, RunnerView } from '../../types'
import { findToast, mountToaster } from '../../test/toast'
import { RunnerEditor } from './RunnerEditor'
import { viewToUpdate } from './runners/runnerForm'

const make = (name: string, over: Partial<RunnerView> = {}): RunnerView => ({
  name, type: 'api', base_url: 'http://x/v1', model: `m-${name}`, json_mode: true, structured_output: false,
  max_concurrency: 2, chunk_size: 30, timeout_s: 120, reasoning: 'default', batch: false, has_key: false, ...over,
})

/** The route answers with the configs it was sent, as the server does. */
const echo = (configs: RunnerUpdate[]): RunnerView[] => configs.map((c) => ({ ...c, has_key: false }))

/** Holds the runners the way RunnersPage does, so a save reaches the table. */
function Harness({ initial, onDirtyChange, stageRunners = {} }: { initial: RunnerView[]; onDirtyChange?: (dirty: boolean) => void; stageRunners?: Record<string, string> }) {
  const [runners, setRunners] = useState(initial)
  return <RunnerEditor runners={runners} onSaved={setRunners} stageRunners={stageRunners} onDirtyChange={onDirtyChange} />
}

function show(initial: RunnerView[], extra: { onDirtyChange?: (dirty: boolean) => void; stageRunners?: Record<string, string> } = {}) {
  mountToaster()
  return { user: userEvent.setup(), ...render(<Harness initial={initial} {...extra} />) }
}

const dialog = () => screen.getByRole('dialog')
const many = (n: number) => Array.from({ length: n }, (_, i) => make(`r${String(i).padStart(2, '0')}`))

afterEach(() => { vi.restoreAllMocks(); localStorage.clear() })

test('Edit opens the popup for that runner and Save sends the list with it replaced', async () => {
  const put = vi.spyOn(api, 'putRunners').mockImplementation(async (c) => echo(c))
  const list = [make('a'), make('b'), make('c')]
  const { user } = show(list)
  await user.click(screen.getByRole('button', { name: 'Edit b' }))
  expect(within(dialog()).getByRole('heading', { name: 'b' })).toBeInTheDocument()
  const parallel = within(dialog()).getByLabelText('Parallel')
  await user.clear(parallel)
  await user.type(parallel, '3')
  await user.click(within(dialog()).getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(await findToast()).toHaveTextContent('Runner saved.')
  expect(put).toHaveBeenCalledTimes(1)
  const sent = put.mock.calls[0][0]
  expect(sent[1].max_concurrency).toBe(3)
  expect(sent[0]).toEqual(viewToUpdate(list[0]))
  expect(sent[2]).toEqual(viewToUpdate(list[2]))
  const row = screen.getAllByRole('row')[2]
  expect(within(row).getAllByText('3').length).toBeGreaterThan(0)
})

test('a rename sends previous_name', async () => {
  const put = vi.spyOn(api, 'putRunners').mockImplementation(async (c) => echo(c))
  const { user } = show([make('a')])
  await user.click(screen.getByRole('button', { name: 'Edit a' }))
  const name = within(dialog()).getByLabelText('Name')
  await user.clear(name)
  await user.type(name, 'z')
  await user.click(within(dialog()).getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(put).toHaveBeenCalled())
  expect(put.mock.calls[0][0][0]).toMatchObject({ name: 'z', previous_name: 'a' })
})

test('Add runner appends and shows the new runner on its page', async () => {
  const put = vi.spyOn(api, 'putRunners').mockImplementation(async (c) => echo(c))
  const { user } = show(many(25))
  await user.click(screen.getByRole('button', { name: 'Add runner' }))
  await user.type(within(dialog()).getByLabelText('Name'), 'new-one')
  await user.type(within(dialog()).getByLabelText('Endpoint'), 'http://y/v1')
  await user.click(within(dialog()).getByRole('button', { name: 'Add runner' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(put.mock.calls[0][0]).toHaveLength(26)
  expect(put.mock.calls[0][0][25].name).toBe('new-one')
  expect(screen.getByRole('button', { name: 'Edit new-one' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Edit r00' })).toBeNull()
})

test('a typed key is sent after the runner, once', async () => {
  const order: string[] = []
  vi.spyOn(api, 'putRunners').mockImplementation(async (c) => { order.push('runners'); return echo(c) })
  const putKey = vi.spyOn(api, 'putRunnerKey').mockImplementation(async () => { order.push('key') })
  const { user } = show([make('a')])
  await user.click(screen.getByRole('button', { name: 'Edit a' }))
  await user.type(within(dialog()).getByLabelText('Model'), 'x')
  await user.type(within(dialog()).getByLabelText(/api key for a/i), 'k-1')
  await user.click(within(dialog()).getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(order).toEqual(['runners', 'key'])
  expect(putKey).toHaveBeenCalledTimes(1)
  expect(putKey).toHaveBeenCalledWith('a', 'k-1')
  expect(screen.getByText('JSON · Key saved')).toBeInTheDocument()
})

test('a key typed on an unchanged runner sends only the key', async () => {
  const put = vi.spyOn(api, 'putRunners')
  const putKey = vi.spyOn(api, 'putRunnerKey').mockResolvedValue(undefined)
  const { user } = show([make('a')])
  await user.click(screen.getByRole('button', { name: 'Edit a' }))
  await user.type(within(dialog()).getByLabelText(/api key for a/i), 'k-1')
  await user.click(within(dialog()).getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(put).not.toHaveBeenCalled()
  expect(putKey).toHaveBeenCalledWith('a', 'k-1')
})

test('a failed key keeps the popup open and a second Save sends only the key', async () => {
  const put = vi.spyOn(api, 'putRunners').mockImplementation(async (c) => echo(c))
  const putKey = vi.spyOn(api, 'putRunnerKey').mockRejectedValueOnce(new ApiError(500, { detail: 'nope' })).mockResolvedValue(undefined)
  const { user } = show([])
  await user.click(screen.getByRole('button', { name: 'Add runner' }))
  await user.type(within(dialog()).getByLabelText('Name'), 'fresh')
  await user.type(within(dialog()).getByLabelText('Endpoint'), 'http://y/v1')
  await user.type(within(dialog()).getByLabelText(/api key for fresh/i), 'k-1')
  await user.click(within(dialog()).getByRole('button', { name: 'Add runner' }))
  expect(await within(dialog()).findByText(/Key not saved/)).toBeInTheDocument()
  expect(put).toHaveBeenCalledTimes(1)
  expect(within(dialog()).getByRole('heading', { name: 'fresh' })).toBeInTheDocument()
  await user.type(within(dialog()).getByLabelText(/api key for fresh/i), 'k-2')
  await user.click(within(dialog()).getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(put).toHaveBeenCalledTimes(1) // the runner was saved by the first Save; its name does not clash with itself
  expect(putKey).toHaveBeenLastCalledWith('fresh', 'k-2')
  expect(screen.getByRole('button', { name: 'Edit fresh' })).toBeInTheDocument()
})

test('a double Save sends one request', async () => {
  let release: (views: RunnerView[]) => void = () => {}
  const put = vi.spyOn(api, 'putRunners').mockImplementation(() => new Promise((resolve) => { release = resolve }))
  const { user } = show([make('a')])
  await user.click(screen.getByRole('button', { name: 'Edit a' }))
  await user.type(within(dialog()).getByLabelText('Model'), 'x')
  const save = within(dialog()).getByRole('button', { name: 'Save' })
  await user.dblClick(save)
  expect(put).toHaveBeenCalledTimes(1)
  await act(async () => { release([make('a', { model: 'm-ax' })]) })
})

test('a failed save keeps the popup open with a toast', async () => {
  vi.spyOn(api, 'putRunners').mockRejectedValue(new ApiError(500, { detail: 'disk full' }))
  const putKey = vi.spyOn(api, 'putRunnerKey').mockResolvedValue(undefined)
  const { user } = show([make('a')])
  await user.click(screen.getByRole('button', { name: 'Edit a' }))
  await user.type(within(dialog()).getByLabelText('Model'), 'x')
  await user.click(within(dialog()).getByRole('button', { name: 'Save' }))
  expect(await findToast()).toHaveTextContent('disk full')
  expect(dialog()).toBeInTheDocument()
  expect(putKey).not.toHaveBeenCalled()
})

test('a failed save with a typed key keeps the popup and the key, and the toast is just the error', async () => {
  vi.spyOn(api, 'putRunners').mockRejectedValue(new ApiError(500, { detail: 'disk full' }))
  const { user } = show([make('a')])
  await user.click(screen.getByRole('button', { name: 'Edit a' }))
  await user.type(within(dialog()).getByLabelText('Model'), 'x')
  await user.type(within(dialog()).getByLabelText(/api key for a/i), 'k')
  await user.click(within(dialog()).getByRole('button', { name: 'Save' }))
  const toast = await findToast()
  expect(toast).toHaveTextContent('disk full')
  expect(toast).not.toHaveTextContent('type the key again')
  expect(within(dialog()).getByLabelText(/api key for a/i)).toHaveValue('k')
})

test('Remove sends the list without it and closes', async () => {
  const put = vi.spyOn(api, 'putRunners').mockImplementation(async (c) => echo(c))
  const { user } = show([make('a'), make('b')])
  await user.click(screen.getByRole('button', { name: 'Edit a' }))
  await user.click(within(dialog()).getByRole('button', { name: 'Remove runner' }))
  await user.click(within(dialog()).getByRole('button', { name: 'Remove' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(put.mock.calls[0][0].map((c) => c.name)).toEqual(['b'])
  expect(screen.queryByRole('button', { name: 'Edit a' })).toBeNull()
  expect(screen.getByRole('button', { name: 'Add runner' })).toHaveFocus()
  expect(await findToast()).toHaveTextContent('Runner removed.')
})

test('a failed Remove keeps the popup and shows a toast', async () => {
  vi.spyOn(api, 'putRunners').mockRejectedValue(new ApiError(500, { detail: 'locked' }))
  const { user } = show([make('a')])
  await user.click(screen.getByRole('button', { name: 'Edit a' }))
  await user.click(within(dialog()).getByRole('button', { name: 'Remove runner' }))
  await user.click(within(dialog()).getByRole('button', { name: 'Remove' }))
  expect(await findToast()).toHaveTextContent('locked')
  expect(dialog()).toBeInTheDocument()
})

test('removing the only runner on the last page shows the page before', async () => {
  vi.spyOn(api, 'putRunners').mockImplementation(async (c) => echo(c))
  const { user } = show(many(26))
  await user.click(screen.getByRole('button', { name: 'Last' }))
  await user.click(screen.getByRole('button', { name: 'Edit r25' }))
  await user.click(within(dialog()).getByRole('button', { name: 'Remove runner' }))
  await user.click(within(dialog()).getByRole('button', { name: 'Remove' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(screen.getByRole('button', { name: 'Edit r24' })).toBeInTheDocument()
})

test('Clear key deletes the key at once', async () => {
  const del = vi.spyOn(api, 'deleteRunnerKey').mockResolvedValue(undefined)
  const put = vi.spyOn(api, 'putRunners')
  const { user } = show([make('a', { has_key: true })])
  expect(screen.getByText('JSON · Key saved')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Edit a' }))
  await user.click(within(dialog()).getByRole('button', { name: 'Clear' }))
  expect(del).toHaveBeenCalledWith('a')
  expect(put).not.toHaveBeenCalled()
  await waitFor(() => expect(screen.getAllByText('JSON · No key').length).toBeGreaterThan(0))
  expect(await findToast()).toHaveTextContent('Key removed.')
})

test('a failed Clear key says so beside the key field, with no toast, and keeps the key', async () => {
  vi.spyOn(api, 'deleteRunnerKey').mockRejectedValue(new ApiError(500, { detail: 'keyring busy' }))
  const { user } = show([make('a', { has_key: true })])
  await user.click(screen.getByRole('button', { name: 'Edit a' }))
  await user.click(within(dialog()).getByRole('button', { name: 'Clear' }))
  expect(await within(dialog()).findByText('keyring busy')).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: 'Notifications' })).toBeNull()
  expect(screen.getByText('JSON · Key saved')).toBeInTheDocument()
})

test('a new runner whose key fails still shows on its page', async () => {
  vi.spyOn(api, 'putRunners').mockImplementation(async (c) => echo(c))
  vi.spyOn(api, 'putRunnerKey').mockRejectedValue(new ApiError(500, { detail: 'nope' }))
  const { user } = show(many(25))
  await user.click(screen.getByRole('button', { name: 'Add runner' }))
  await user.type(within(dialog()).getByLabelText('Name'), 'new-one')
  await user.type(within(dialog()).getByLabelText('Endpoint'), 'http://y/v1')
  await user.type(within(dialog()).getByLabelText(/api key for new-one/i), 'k')
  await user.click(within(dialog()).getByRole('button', { name: 'Add runner' }))
  expect(await within(dialog()).findByText(/Key not saved/)).toBeInTheDocument()
  await user.click(within(dialog()).getByRole('button', { name: 'Close' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(screen.getByRole('button', { name: 'Edit new-one' })).toBeInTheDocument()
})

test('a failed key save shows the backend text and never the key', async () => {
  vi.spyOn(api, 'putRunners').mockImplementation(async (c) => echo(c))
  vi.spyOn(api, 'putRunnerKey').mockRejectedValue(new ApiError(500, { detail: 'keyring locked' }))
  const { user } = show([make('a')])
  await user.click(screen.getByRole('button', { name: 'Edit a' }))
  await user.type(within(dialog()).getByLabelText(/api key for a/i), 'sk-secret')
  await user.click(within(dialog()).getByRole('button', { name: 'Save' }))
  expect(await within(dialog()).findByText('Key not saved: keyring locked')).toBeInTheDocument()
  expect(document.body.textContent).not.toContain('sk-secret')
  expect(screen.queryByDisplayValue('sk-secret')).toBeNull()
})

test('a rename plus a typed key sends the key to the new name', async () => {
  vi.spyOn(api, 'putRunners').mockImplementation(async (c) => echo(c))
  const putKey = vi.spyOn(api, 'putRunnerKey').mockResolvedValue(undefined)
  const { user } = show([make('a')])
  await user.click(screen.getByRole('button', { name: 'Edit a' }))
  const name = within(dialog()).getByLabelText('Name')
  await user.clear(name)
  await user.type(name, 'z')
  await user.type(within(dialog()).getByLabelText(/api key for z/i), 'k-1')
  await user.click(within(dialog()).getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(putKey).toHaveBeenCalledWith('z', 'k-1'))
})

test('the leave guard follows the popup', async () => {
  vi.spyOn(api, 'putRunners').mockImplementation(async (c) => echo(c))
  const onDirtyChange = vi.fn()
  const { user } = show([make('a')], { onDirtyChange })
  await user.click(screen.getByRole('button', { name: 'Edit a' }))
  await user.type(within(dialog()).getByLabelText('Model'), 'x')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  await user.click(within(dialog()).getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
})

test('a runner name clash is refused before anything is sent', async () => {
  const put = vi.spyOn(api, 'putRunners')
  const { user } = show([make('a'), make('b')])
  await user.click(screen.getByRole('button', { name: 'Edit b' }))
  const name = within(dialog()).getByLabelText('Name')
  await user.clear(name)
  await user.type(name, 'a')
  await user.click(within(dialog()).getByRole('button', { name: 'Save' }))
  expect(within(dialog()).getByText('Another runner has this name.')).toBeInTheDocument()
  expect(put).not.toHaveBeenCalled()
})

test('the popup names the stages that use the runner', async () => {
  const { user } = show([make('a')], { stageRunners: { draft: 'a', fallback: 'a' } })
  await user.click(screen.getByRole('button', { name: 'Edit a' }))
  await user.click(within(dialog()).getByRole('button', { name: 'Remove runner' }))
  expect(within(dialog()).getByText('Remove a? Used by Draft, Fallback.')).toBeInTheDocument()
})

test('Add runner sits in the table card, with no heading, count or key note of its own', () => {
  show([make('a'), make('b')])
  expect(screen.getByRole('table').parentElement).toContainElement(screen.getByRole('button', { name: 'Add runner' }))
  expect(screen.queryByRole('heading', { name: 'Runners' })).toBeNull()
  expect(screen.queryByText(/deletes its stored key/)).toBeNull()
  expect(screen.queryByRole('button', { name: 'Save runners' })).toBeNull()
})

test('with no runners the card still offers Add runner, without a Sort select', () => {
  show([])
  expect(screen.getByText('No runners yet.')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Add runner' })).toBeInTheDocument()
  expect(screen.queryByLabelText('Sort')).toBeNull()
})

const firstEdit = () => screen.getAllByRole('button', { name: /^Edit / })[0]
const head = (name: string) => screen.getByRole('columnheader', { name })

test('clicking Name sorts A to Z, then flips; Parallel starts largest first', async () => {
  const list = [make('b', { max_concurrency: 1 }), make('a', { max_concurrency: 4 }), make('c', { max_concurrency: 2 })]
  const { user } = show(list)
  await user.click(within(head('Name')).getByRole('button'))
  expect(head('Name')).toHaveAttribute('aria-sort', 'ascending')
  expect(screen.getAllByRole('button', { name: /^Edit / }).map((b) => b.getAttribute('aria-label'))).toEqual(['Edit a', 'Edit b', 'Edit c'])
  await user.click(within(head('Name')).getByRole('button'))
  expect(head('Name')).toHaveAttribute('aria-sort', 'descending')
  expect(firstEdit()).toHaveAccessibleName('Edit c')
  await user.click(within(head('Parallel')).getByRole('button'))
  expect(head('Parallel')).toHaveAttribute('aria-sort', 'descending')
  expect(head('Name')).not.toHaveAttribute('aria-sort')
  expect(firstEdit()).toHaveAccessibleName('Edit a')
})

test('the Sort select sets a key with its natural direction', async () => {
  const { user } = show([make('b', { chunk_size: 5 }), make('a', { chunk_size: 40 })])
  await user.selectOptions(screen.getByLabelText('Sort'), 'Lines')
  expect(head('Lines')).toHaveAttribute('aria-sort', 'descending')
  expect(firstEdit()).toHaveAccessibleName('Edit a')
})

test('a sort goes back to page 1', async () => {
  const { user } = show(many(30))
  await user.click(screen.getByRole('button', { name: 'Next' }))
  expect(screen.getByText('26–30 of 30')).toBeInTheDocument()
  await user.click(within(head('Name')).getByRole('button'))
  expect(screen.getByText('1–25 of 30')).toBeInTheDocument()
})

test('saving an edited runner that sorts onto page 2 shows that page with its row', async () => {
  vi.spyOn(api, 'putRunners').mockImplementation(async (c) => echo(c))
  const { user } = show(many(30))
  await user.click(within(head('Name')).getByRole('button'))
  await user.click(screen.getByRole('button', { name: 'Edit r00' }))
  const name = within(dialog()).getByLabelText('Name')
  await user.clear(name)
  await user.type(name, 'zz')
  await user.click(within(dialog()).getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(screen.getByText('26–30 of 30')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Edit zz' })).toBeInTheDocument()
})

test('a new runner shows on the page its sorted place falls on', async () => {
  vi.spyOn(api, 'putRunners').mockImplementation(async (c) => echo(c))
  const { user } = show(many(25))
  await user.click(within(head('Name')).getByRole('button'))
  await user.click(within(head('Name')).getByRole('button')) // Z to A
  await user.click(screen.getByRole('button', { name: 'Add runner' }))
  await user.type(within(dialog()).getByLabelText('Name'), 'zz')
  await user.type(within(dialog()).getByLabelText('Endpoint'), 'http://y/v1')
  await user.click(within(dialog()).getByRole('button', { name: 'Add runner' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(screen.getByRole('button', { name: 'Edit zz' })).toBeInTheDocument()
  expect(screen.getByText('1–25 of 26')).toBeInTheDocument()
})
