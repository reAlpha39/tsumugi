import { beforeEach } from 'vitest'
import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import type { RunnerUpdate, RunnerView } from '../../types'
import { RunnerEditor } from './RunnerEditor'
import { findToast, mountToaster } from '../../test/toast'

const local: RunnerView = { name: 'local', type: 'api', base_url: 'http://x/v1', model: 'm', json_mode: true, structured_output: false, max_concurrency: 2, chunk_size: 30, timeout_s: 120, reasoning: 'default', batch: false, has_key: false }
const agy: RunnerView = { name: 'gemini', type: 'agy', base_url: null, model: 'gemini-3.8-flash-medium', json_mode: true, structured_output: false, max_concurrency: 2, chunk_size: 30, timeout_s: 600, reasoning: 'default', batch: false, has_key: false }

const saved = (name: string, type: 'api' | 'agy'): RunnerView => ({
  name, type, base_url: type === 'api' ? 'http://x/v1' : null, model: 'm', json_mode: true, structured_output: false,
  max_concurrency: 2, chunk_size: 30, timeout_s: 120, reasoning: 'default', batch: false, has_key: false,
})

/** The runners route answers with the configs it was sent, as the server does, each with the given key state. */
function echoRunners(configs: RunnerUpdate[], hasKey: (name: string) => boolean = () => false): RunnerView[] {
  return configs.map((config) => ({ ...config, has_key: hasKey(config.name) }))
}

test('new API runner saves with its key in one Save', async () => {
  const order: string[] = []
  const put = vi.spyOn(api, 'putRunners').mockImplementation(async (configs) => {
    order.push('runners')
    return echoRunners(configs)
  })
  const putKey = vi.spyOn(api, 'putRunnerKey').mockImplementation(async () => {
    order.push('key')
  })
  render(<RunnerEditor runners={[]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Add runner' }))
  await userEvent.type(screen.getByLabelText('Runner 1 name'), 'new-name')
  await userEvent.type(screen.getByLabelText('Runner 1 endpoint'), 'http://x/v1')
  const field = screen.getByLabelText(/api key for new-name/i)
  expect(field).toHaveAttribute('type', 'password')
  expect(field).toHaveAttribute('autocomplete', 'new-password') // browsers ignore "off" on password fields
  await userEvent.type(field, 'k-1')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))

  expect(JSON.stringify(put.mock.calls[0])).not.toContain('k-1')
  expect(putKey).toHaveBeenCalledWith('new-name', 'k-1')
  expect(order).toEqual(['runners', 'key'])
  const saved = await screen.findByLabelText(/api key for new-name/i)
  expect(saved).toHaveValue('••••••••')
  expect(saved).toHaveAttribute('readonly')
  expect(screen.getByText('Key set')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Replace' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Clear' })).toBeInTheDocument()
  expect(screen.queryByDisplayValue('k-1')).not.toBeInTheDocument()
})

test('blank key saves the runner with no key request', async () => {
  vi.spyOn(api, 'putRunners').mockImplementation(async (configs) => echoRunners(configs))
  const putKey = vi.spyOn(api, 'putRunnerKey').mockResolvedValue(undefined)
  render(<RunnerEditor runners={[]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Add runner' }))
  await userEvent.type(screen.getByLabelText('Runner 1 name'), 'new-name')
  await userEvent.type(screen.getByLabelText('Runner 1 endpoint'), 'http://x/v1')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))

  expect(putKey).not.toHaveBeenCalled()
  expect(await screen.findByText('No key')).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('locked card shows only the dots', async () => {
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const field = screen.getByLabelText(/api key for local/i)
  expect(field).toHaveValue('••••••••')
  expect(field).toHaveAttribute('readonly')
  expect(screen.queryByRole('button', { name: /set key/i })).not.toBeInTheDocument()
})

test('Replace then a typed key is sent on Save', async () => {
  vi.spyOn(api, 'putRunners').mockImplementation(async (configs) => echoRunners(configs, () => true))
  const putKey = vi.spyOn(api, 'putRunnerKey').mockResolvedValue(undefined)
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.click(screen.getByRole('button', { name: 'Replace' }))
  const field = screen.getByLabelText(/api key for local/i)
  expect(field).toHaveValue('')
  expect(field).not.toHaveAttribute('readonly')
  await userEvent.type(field, 'dummy-replacement')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(putKey).toHaveBeenCalledWith('local', 'dummy-replacement')
  expect(await screen.findByLabelText(/api key for local/i)).toHaveValue('••••••••')
  expect(screen.queryByDisplayValue('dummy-replacement')).not.toBeInTheDocument()
})

test('Replace with nothing typed sends no key', async () => {
  vi.spyOn(api, 'putRunners').mockImplementation(async (configs) => echoRunners(configs, () => true))
  const putKey = vi.spyOn(api, 'putRunnerKey').mockResolvedValue(undefined)
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.click(screen.getByRole('button', { name: 'Replace' }))
  // The save is gated on a change, so the edited model field is what makes the row dirty.
  await userEvent.clear(screen.getByLabelText('Runner 1 model'))
  await userEvent.type(screen.getByLabelText('Runner 1 model'), 'm2')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(putKey).not.toHaveBeenCalled()
  expect(await screen.findByLabelText(/api key for local/i)).toHaveValue('••••••••')
})

test('Clear deletes at once and opens the card', async () => {
  const del = vi.spyOn(api, 'deleteRunnerKey').mockResolvedValue(undefined)
  const putKey = vi.spyOn(api, 'putRunnerKey').mockResolvedValue(undefined)
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.click(screen.getByRole('button', { name: 'Clear' }))
  expect(del).toHaveBeenCalledWith('local')
  expect(putKey).not.toHaveBeenCalled()
  expect(await screen.findByText('No key')).toBeInTheDocument()
  const field = screen.getByLabelText(/api key for local/i)
  expect(field).toHaveValue('')
  expect(field).not.toHaveAttribute('readonly')
})

test('changed endpoint on a locked card reads Key will be removed on save', async () => {
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.clear(screen.getByLabelText('Runner 1 endpoint'))
  await userEvent.type(screen.getByLabelText('Runner 1 endpoint'), 'http://y/v1')
  const field = screen.getByLabelText(/api key for local/i)
  expect(field).toHaveValue('')
  expect(field).not.toHaveAttribute('readonly')
  expect(screen.getByText('Key will be removed on save')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Replace' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Clear' })).not.toBeInTheDocument()

  await userEvent.type(field, 'k-1')
  expect(screen.getByText('Key will be replaced on save')).toBeInTheDocument()
})

test('a failed key request keeps the runner saved', async () => {
  vi.spyOn(api, 'putRunners').mockImplementation(async (configs) => echoRunners(configs, () => true))
  vi.spyOn(api, 'putRunnerKey').mockRejectedValue(new api.ApiError(500, { detail: 'server said no' }))
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.click(screen.getByRole('button', { name: 'Replace' }))
  await userEvent.type(screen.getByLabelText(/api key for local/i), 'dummy-replacement')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))

  expect(await screen.findByText('Key not saved: server said no')).toBeInTheDocument()
  expect(screen.getByLabelText(/api key for local/i)).toHaveValue('')
  expect(screen.queryByDisplayValue('dummy-replacement')).not.toBeInTheDocument()
  expect(screen.getByText('Saved')).toBeInTheDocument()
})

test('a failed runners request sends no key and asks to type it again', async () => {
  vi.spyOn(api, 'putRunners').mockRejectedValue(new api.ApiError(500, { detail: 'server said no' }))
  const putKey = vi.spyOn(api, 'putRunnerKey').mockResolvedValue(undefined)
  render(<RunnerEditor runners={[]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Add runner' }))
  await userEvent.type(screen.getByLabelText('Runner 1 name'), 'new-name')
  await userEvent.type(screen.getByLabelText('Runner 1 endpoint'), 'http://x/v1')
  await userEvent.type(screen.getByLabelText(/api key for new-name/i), 'k-1')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))

  expect(putKey).not.toHaveBeenCalled()
  const alert = await findToast()
  expect(alert).toHaveTextContent('server said no')
  expect(alert).toHaveTextContent('Runners not saved; type the keys again.')
  expect(screen.getByLabelText(/api key for new-name/i)).toHaveValue('')
  expect(screen.queryByDisplayValue('k-1')).not.toBeInTheDocument()
})

test('a failed runners request with no key typed does not ask to type keys again', async () => {
  vi.spyOn(api, 'putRunners').mockRejectedValue(new api.ApiError(500, { detail: 'server said no' }))
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  // The save is gated on a change, so an edited field is what lets the click through.
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.clear(screen.getByLabelText('Runner 1 model'))
  await userEvent.type(screen.getByLabelText('Runner 1 model'), 'm2')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  const alert = await findToast()
  expect(alert).toHaveTextContent('server said no')
  expect(alert).not.toHaveTextContent('type the keys again')
})

test('key fields are disabled while a save is in flight', async () => {
  let finish: (views: RunnerView[]) => void = () => {}
  vi.spyOn(api, 'putRunners').mockReturnValue(new Promise<RunnerView[]>((resolve) => (finish = resolve)))
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  // An edited field makes the row dirty, so the save is enabled.
  await userEvent.clear(screen.getByLabelText('Runner 1 model'))
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  // A key typed now would be dropped when the saved rows replace these, so it cannot be typed at all.
  expect(screen.getByLabelText(/api key for local/i)).toBeDisabled()
  finish([local])
  expect(await screen.findByText('Saved')).toBeInTheDocument()
  expect(screen.getByLabelText(/api key for local/i)).not.toBeDisabled()
})

test('the key field is emptied on the click', async () => {
  let finish: (views: RunnerView[]) => void = () => {}
  vi.spyOn(api, 'putRunners').mockReturnValue(new Promise<RunnerView[]>((resolve) => (finish = resolve)))
  // Mocked, or a refused key request would leave its error beside the mask and still pass.
  const putKey = vi.spyOn(api, 'putRunnerKey').mockResolvedValue(undefined)
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const field = screen.getByLabelText(/api key for local/i)
  await userEvent.type(field, 'k-1')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(field).toHaveValue('')
  finish([local])
  expect(await screen.findByText('Key set')).toBeInTheDocument()
  expect(putKey).toHaveBeenCalledWith('local', 'k-1')
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('typing an endpoint back does not hide the typed key', async () => {
  vi.spyOn(api, 'putRunners').mockImplementation(async (configs) => echoRunners(configs, () => true))
  const putKey = vi.spyOn(api, 'putRunnerKey').mockResolvedValue(undefined)
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const endpoint = screen.getByLabelText('Runner 1 endpoint')
  await userEvent.clear(endpoint)
  await userEvent.type(endpoint, 'http://y/v1')
  await userEvent.type(screen.getByLabelText(/api key for local/i), 'k-1')
  // Back to the saved endpoint: the stored key survives, but the typed one must stay visible and cancellable.
  await userEvent.clear(endpoint)
  await userEvent.type(endpoint, 'http://x/v1')
  const field = screen.getByLabelText(/api key for local/i)
  expect(field).toHaveValue('k-1')
  expect(field).not.toHaveAttribute('readonly')
  expect(screen.queryByText('Key set')).not.toBeInTheDocument()
  expect(screen.getByText('Key will be replaced on save')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Replace' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Clear' })).not.toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(putKey).toHaveBeenCalledWith('local', 'k-1')
})

test('a locked card with nothing typed still locks', async () => {
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const field = screen.getByLabelText(/api key for local/i)
  expect(field).toHaveValue('••••••••')
  expect(field).toHaveAttribute('readonly')
  expect(screen.getByText('Key set')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Replace' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Clear' })).toBeInTheDocument()

  // A rename alone keeps the lock: the endpoint and kind still match the saved runner.
  await userEvent.clear(screen.getByLabelText('Runner 1 name'))
  await userEvent.type(screen.getByLabelText('Runner 1 name'), 'renamed')
  expect(screen.getByLabelText(/api key for renamed/i)).toHaveValue('••••••••')
  expect(screen.getByLabelText(/api key for renamed/i)).toHaveAttribute('readonly')
})

test('a typed key makes the section dirty', async () => {
  const onDirtyChange = vi.fn()
  render(<RunnerEditor runners={[local]} onSaved={() => {}} onDirtyChange={onDirtyChange} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
  const field = screen.getByLabelText(/api key for local/i)
  await userEvent.type(field, 'k-1')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.clear(field)
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
})

test('switching to agy drops the typed key and hides the field', async () => {
  const putKey = vi.spyOn(api, 'putRunnerKey').mockResolvedValue(undefined)
  vi.spyOn(api, 'putRunners').mockImplementation(async (configs) => echoRunners(configs))
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.type(screen.getByLabelText(/api key for local/i), 'k-1')
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'agy')
  expect(screen.queryByLabelText(/api key for local/i)).not.toBeInTheDocument()
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'api')
  expect(screen.getByLabelText(/api key for local/i)).toHaveValue('')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(putKey).not.toHaveBeenCalled()
})

test('rename plus a typed key sends the key to the new name', async () => {
  const putKey = vi.spyOn(api, 'putRunnerKey').mockResolvedValue(undefined)
  vi.spyOn(api, 'putRunners').mockImplementation(async (configs) => echoRunners(configs))
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.clear(screen.getByLabelText('Runner 1 name'))
  await userEvent.type(screen.getByLabelText('Runner 1 name'), 'renamed')
  await userEvent.type(screen.getByLabelText(/api key for renamed/i), 'k-1')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(putKey).toHaveBeenCalledWith('renamed', 'k-1')
})

test('controls are disabled while a save is in flight', async () => {
  let finish: (views: RunnerView[]) => void = () => {}
  vi.spyOn(api, 'putRunners').mockReturnValue(new Promise<RunnerView[]>((resolve) => (finish = resolve)))
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
  const save = screen.getByRole('button', { name: 'Save runners' })
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  // An edited field makes the row dirty, so the save is enabled.
  await userEvent.clear(screen.getByLabelText('Runner 1 model'))
  await userEvent.click(save)
  expect(save).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Replace' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Clear' })).toBeDisabled()
  finish([{ ...local, has_key: true }])
  expect(await screen.findByText('Saved')).toBeInTheDocument()
  // The saved rows are the baseline, so Save waits for a change again.
  expect(screen.getByRole('button', { name: 'Save runners' })).toBeDisabled()
})

test('controls stay disabled while a key request is in flight and the card locks when it resolves', async () => {
  vi.spyOn(api, 'putRunners').mockImplementation(async (configs) => echoRunners(configs, () => true))
  let finish: () => void = () => {}
  const putKey = vi.spyOn(api, 'putRunnerKey').mockReturnValue(new Promise<void>((resolve) => (finish = resolve)))
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  // The endpoint goes away and comes back, so the stored key survives and the card locks while the key is in flight.
  const endpoint = screen.getByLabelText('Runner 1 endpoint')
  await userEvent.clear(endpoint)
  await userEvent.type(endpoint, 'http://y/v1')
  await userEvent.type(screen.getByLabelText(/api key for local/i), 'k-1')
  await userEvent.clear(endpoint)
  await userEvent.type(endpoint, 'http://x/v1')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  await vi.waitFor(() => expect(putKey).toHaveBeenCalledWith('local', 'k-1'))
  expect(screen.getByRole('button', { name: 'Save runners' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Replace' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Clear' })).toBeDisabled()

  finish()
  expect(await screen.findByText('Saved')).toBeInTheDocument()
  const field = screen.getByLabelText(/api key for local/i)
  expect(field).toHaveValue('••••••••')
  expect(field).toHaveAttribute('readonly')
  expect(screen.getByText('Key set')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Replace' })).not.toBeDisabled()
  expect(putKey).toHaveBeenCalledTimes(1)
})

test('a second Save in the same tick sends no second runners request', async () => {
  const put = vi.spyOn(api, 'putRunners').mockReturnValue(new Promise<RunnerView[]>(() => {}))
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  // An edited field makes the row dirty, so the save is enabled.
  await userEvent.clear(screen.getByLabelText('Runner 1 model'))
  const save = screen.getByRole('button', { name: 'Save runners' })
  // Both clicks land before React re-renders the disabled button, so only the in-flight guard can stop the second.
  fireEvent.click(save)
  fireEvent.click(save)
  expect(put).toHaveBeenCalledTimes(1)
})

test('controls are disabled while a Clear is in flight', async () => {
  let finish: () => void = () => {}
  vi.spyOn(api, 'deleteRunnerKey').mockReturnValue(new Promise<void>((resolve) => (finish = resolve)))
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.click(screen.getByRole('button', { name: 'Clear' }))
  expect(screen.getByRole('button', { name: 'Save runners' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Replace' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Clear' })).toBeDisabled()
  finish()
  expect(await screen.findByText('No key')).toBeInTheDocument()
})

test('a stored key stays masked and read-only after changing the model and saving', async () => {
  vi.spyOn(api, 'putRunners').mockResolvedValue([{ ...local, model: 'new-model', has_key: true }])
  const putKey = vi.spyOn(api, 'putRunnerKey')
  const deleteKey = vi.spyOn(api, 'deleteRunnerKey')
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const field = screen.getByLabelText(/api key for local/i)
  expect(field).toHaveAttribute('readonly')
  expect(field).toHaveValue('••••••••')
  await userEvent.clear(screen.getByLabelText('Runner 1 model'))
  await userEvent.type(screen.getByLabelText('Runner 1 model'), 'new-model')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(await screen.findByText('Saved')).toBeInTheDocument()
  expect(screen.getByLabelText(/api key for local/i)).toHaveValue('••••••••')
  expect(screen.getByLabelText(/api key for local/i)).toHaveAttribute('readonly')
  expect(screen.getByText('Key set')).toBeInTheDocument()
  expect(putKey).not.toHaveBeenCalled()
  expect(deleteKey).not.toHaveBeenCalled()
})

test('a failed key save leaves the card open and allows another attempt', async () => {
  vi.spyOn(api, 'putRunners').mockImplementation(async (configs) => echoRunners(configs, () => true))
  vi.spyOn(api, 'putRunnerKey').mockRejectedValueOnce(new api.ApiError(500, { detail: 'Could not save the key.' })).mockResolvedValue(undefined)
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.click(screen.getByRole('button', { name: 'Replace' }))
  await userEvent.type(screen.getByLabelText(/api key for local/i), 'dummy-replacement')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(await screen.findByText('Key not saved: Could not save the key.')).toBeInTheDocument()
  const field = screen.getByLabelText(/api key for local/i)
  expect(field).toHaveValue('')
  expect(field).not.toHaveAttribute('readonly')

  await userEvent.type(field, 'dummy-replacement')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(await screen.findByText('Key set')).toBeInTheDocument()
})

test('a failed key save shows the backend text and never the key', async () => {
  vi.spyOn(api, 'putRunners').mockImplementation(async (configs) => echoRunners(configs))
  vi.spyOn(api, 'putRunnerKey').mockRejectedValue(new api.ApiError(404, { detail: 'unknown runner' }))
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.type(screen.getByLabelText(/api key for local/i), 'k-1')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(await screen.findByText('Key not saved: unknown runner')).toBeInTheDocument()
  expect(screen.queryByDisplayValue('k-1')).not.toBeInTheDocument()
})

test('saving sends the rows, reports the saved list and reflects has_key', async () => {
  const put = vi.spyOn(api, 'putRunners').mockResolvedValue([{ ...local, base_url: 'http://y/v1', has_key: false }])
  const onSaved = vi.fn()
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={onSaved} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.clear(screen.getByLabelText('Runner 1 endpoint'))
  await userEvent.type(screen.getByLabelText('Runner 1 endpoint'), 'http://y/v1')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  const { has_key: _hasKey, ...config } = local
  expect(put).toHaveBeenCalledWith([{ ...config, base_url: 'http://y/v1' }])
  expect(onSaved).toHaveBeenCalledWith([{ ...local, base_url: 'http://y/v1', has_key: false }])
  expect(await screen.findByText('No key')).toBeInTheDocument()
})

test('renaming a saved runner sends its previous name so its key follows it', async () => {
  const put = vi.spyOn(api, 'putRunners').mockResolvedValue([{ ...local, name: 'renamed', has_key: true }])
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.clear(screen.getByLabelText('Runner 1 name'))
  await userEvent.type(screen.getByLabelText('Runner 1 name'), 'renamed')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  const { has_key: _hasKey, ...config } = local
  expect(put).toHaveBeenCalledWith([{ ...config, name: 'renamed', previous_name: 'local' }])
  expect(await screen.findByText('Key set')).toBeInTheDocument()
  expect(screen.getByLabelText(/api key for renamed/i)).toHaveValue('••••••••')
})

test('a rejected save shows the backend detail, including a validation list', async () => {
  const put = vi.spyOn(api, 'putRunners').mockRejectedValue(new api.ApiError(422, { detail: 'runner names must be unique' }))
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  // An edited field makes the row dirty, so the save is enabled; the save fails, so the row stays dirty.
  await userEvent.clear(screen.getByLabelText('Runner 1 model'))
  await userEvent.type(screen.getByLabelText('Runner 1 model'), 'm2')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(await findToast()).toHaveTextContent('runner names must be unique')
  put.mockRejectedValue(new api.ApiError(422, { detail: [{ loc: ['body', 0, 'base_url'], msg: 'Value error, base_url must be an http(s) URL' }] }))
  // A touched field is needed again only if a save re-marked the rows saved; here the save failed, so it is still dirty.
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(await screen.findByText(/base_url must be an http\(s\) URL/)).toBeInTheDocument()
})

test('rows can be added and removed', async () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Add runner' }))
  expect(screen.getByLabelText('Runner 2 name')).toHaveValue('')
  await userEvent.click(within(screen.getByRole('region', { name: 'Runner 1' })).getByRole('button', { name: 'Edit' }))
  await userEvent.click(within(screen.getByRole('region', { name: 'Runner 1' })).getByRole('button', { name: 'Remove runner' }))
  expect(screen.queryByDisplayValue('local')).not.toBeInTheDocument()
})

test('a new row defaults to API with timeout 120', async () => {
  render(<RunnerEditor runners={[]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Add runner' }))
  expect(screen.getByLabelText('Runner 1 kind')).toHaveValue('api')
  expect(screen.getByLabelText('Runner 1 timeout')).toHaveValue(120)
  expect(screen.getByLabelText('Runner 1 endpoint')).toBeInTheDocument()
})

test('the kind select offers API and agy', async () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const options = within(screen.getByLabelText('Runner 1 kind')).getAllByRole('option').map((option) => option.textContent)
  expect(options).toEqual(['API', 'AGY'])
})

test('choosing agy hides the endpoint, JSON mode and key controls and sets timeout 600 and parallel 2', async () => {
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'agy')
  expect(screen.queryByLabelText('Runner 1 endpoint')).not.toBeInTheDocument()
  expect(screen.queryByLabelText('Runner 1 JSON mode')).not.toBeInTheDocument()
  expect(screen.queryByLabelText(/api key for local/i)).not.toBeInTheDocument()
  expect(screen.getByLabelText('Runner 1 timeout')).toHaveValue(600)
  expect(screen.getByLabelText('Runner 1 parallel')).toHaveValue(2)
})

test('choosing agy keeps a timeout and parallel the person already changed', async () => {
  render(<RunnerEditor runners={[{ ...local, timeout_s: 90, max_concurrency: 3 }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'agy')
  expect(screen.getByLabelText('Runner 1 timeout')).toHaveValue(90)
  expect(screen.getByLabelText('Runner 1 parallel')).toHaveValue(3)
})

test('choosing agy on a runner still at the API timeout sets parallel 2 too, and saves the switched runner', async () => {
  const put = vi.spyOn(api, 'putRunners').mockResolvedValue([{ ...agy, name: 'local', model: 'm' }])
  render(<RunnerEditor runners={[{ ...local, max_concurrency: 4, timeout_s: 120 }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'agy')
  expect(screen.getByLabelText('Runner 1 timeout')).toHaveValue(600)
  expect(screen.getByLabelText('Runner 1 parallel')).toHaveValue(2)
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(put).toHaveBeenCalledWith([{ name: 'local', type: 'agy', base_url: null, model: 'm', json_mode: true, structured_output: false, max_concurrency: 2, chunk_size: 30, timeout_s: 600, reasoning: 'default', batch: false }])
})

test('a changed timeout keeps its parallel too when the runner is switched to agy and saved', async () => {
  const put = vi.spyOn(api, 'putRunners').mockResolvedValue([{ ...agy, name: 'local', model: 'm', timeout_s: 300, max_concurrency: 4 }])
  render(<RunnerEditor runners={[{ ...local, max_concurrency: 4, timeout_s: 300 }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'agy')
  expect(screen.getByLabelText('Runner 1 timeout')).toHaveValue(300)
  expect(screen.getByLabelText('Runner 1 parallel')).toHaveValue(4)
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(put).toHaveBeenCalledWith([{ name: 'local', type: 'agy', base_url: null, model: 'm', json_mode: true, structured_output: false, max_concurrency: 4, chunk_size: 30, timeout_s: 300, reasoning: 'default', batch: false }])
})

test('the footnote says a changed endpoint or kind, or a removed runner, deletes its stored key', () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  expect(screen.getByText("Changing a runner's endpoint or kind, or removing it, deletes its stored key.")).toBeInTheDocument()
})

test('choosing API again brings the controls back and returns the agy timeout to 120', async () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'agy')
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'api')
  expect(screen.getByLabelText('Runner 1 endpoint')).toHaveValue('http://x/v1')
  expect(screen.getByLabelText('Runner 1 JSON mode')).toBeInTheDocument()
  expect(screen.getByLabelText('Runner 1 timeout')).toHaveValue(120)
})

test('the model field of an agy row says to copy the id from agy models', async () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(screen.getByLabelText('Runner 1 model')).not.toHaveAccessibleDescription(/agy models/)
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'agy')
  expect(screen.getByLabelText('Runner 1 model')).toHaveAccessibleDescription('Copy the model id from the output of agy models.')
})

test('saving an agy row sends type agy, base_url null and the typed model', async () => {
  const put = vi.spyOn(api, 'putRunners').mockResolvedValue([agy])
  render(<RunnerEditor runners={[]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Add runner' }))
  await userEvent.type(screen.getByLabelText('Runner 1 name'), 'gemini')
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'agy')
  await userEvent.type(screen.getByLabelText('Runner 1 model'), 'gemini-3.8-flash-medium')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(put).toHaveBeenCalledWith([
    { name: 'gemini', type: 'agy', base_url: null, model: 'gemini-3.8-flash-medium', json_mode: true, structured_output: false, max_concurrency: 2, chunk_size: 30, timeout_s: 600, reasoning: 'default', batch: false },
  ])
  expect(await screen.findByText('Saved')).toBeInTheDocument()
})

const HINT = 'Higher levels answer slower; raise the timeout if calls time out.'

test('shows a Reasoning select on API cards only', async () => {
  render(<RunnerEditor runners={[local, agy]} onSaved={() => {}} />)
  await userEvent.click(within(screen.getByRole('region', { name: 'Runner 1' })).getByRole('button', { name: 'Edit' }))
  const select = screen.getByLabelText('Runner 1 reasoning')
  const options = within(select).getAllByRole('option')
  expect(options.map((option) => [option.textContent, option.getAttribute('value')])).toEqual([
    ['Default', 'default'],
    ['Off', 'off'],
    ['Low', 'low'],
    ['Medium', 'medium'],
    ['High', 'high'],
  ])
  expect(select).toHaveValue('default')
  // Open Runner 2 so the negative is about an open agy card, not a collapsed one.
  await userEvent.click(within(screen.getByRole('region', { name: 'Runner 2' })).getByRole('button', { name: 'Edit' }))
  expect(screen.queryByLabelText('Runner 2 reasoning')).not.toBeInTheDocument()
})

test('sends the chosen reasoning on save', async () => {
  const put = vi.spyOn(api, 'putRunners').mockResolvedValue([{ ...local, reasoning: 'high' }])
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 reasoning'), 'high')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(put).toHaveBeenCalledWith([expect.objectContaining({ name: 'local', reasoning: 'high' })])
})

test('sends default for an agy card', async () => {
  const put = vi.spyOn(api, 'putRunners').mockResolvedValue([agy])
  render(<RunnerEditor runners={[agy]} onSaved={() => {}} />)
  // An edited field makes the row dirty, so the save is enabled.
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.clear(screen.getByLabelText('Runner 1 model'))
  await userEvent.type(screen.getByLabelText('Runner 1 model'), 'm2')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(put).toHaveBeenCalledWith([expect.objectContaining({ name: 'gemini', type: 'agy', reasoning: 'default' })])
})

test('shows the timeout hint only for low to high', async () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const select = screen.getByLabelText('Runner 1 reasoning')
  expect(screen.queryByText(HINT)).not.toBeInTheDocument()
  await userEvent.selectOptions(select, 'off')
  expect(screen.queryByText(HINT)).not.toBeInTheDocument()
  for (const level of ['low', 'medium', 'high']) {
    await userEvent.selectOptions(select, level)
    expect(screen.getByText(HINT)).toBeInTheDocument()
  }
  await userEvent.selectOptions(select, 'default')
  expect(screen.queryByText(HINT)).not.toBeInTheDocument()
})

test('the reasoning select is described by the hint while the hint shows', async () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const select = screen.getByLabelText('Runner 1 reasoning')
  expect(select).not.toHaveAccessibleDescription()
  await userEvent.selectOptions(select, 'high')
  expect(select).toHaveAccessibleDescription(HINT)
})

test('a changed level makes the section dirty', async () => {
  const onDirtyChange = vi.fn()
  render(<RunnerEditor runners={[local]} onSaved={() => {}} onDirtyChange={onDirtyChange} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 reasoning'), 'high')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 reasoning'), 'default')
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
})

test('switching to agy and back resets reasoning to Default', async () => {
  render(<RunnerEditor runners={[{ ...local, reasoning: 'high' }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(screen.getByLabelText('Runner 1 reasoning')).toHaveValue('high')
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'agy')
  expect(screen.queryByLabelText('Runner 1 reasoning')).not.toBeInTheDocument()
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'api')
  expect(screen.getByLabelText('Runner 1 reasoning')).toHaveValue('default')
})

test('saving with no config edit sends each stored config unchanged and no previous name', async () => {
  const put = vi.spyOn(api, 'putRunners').mockImplementation(async (configs) => echoRunners(configs))
  vi.spyOn(api, 'putRunnerKey').mockResolvedValue(undefined)
  render(<RunnerEditor runners={[local, agy]} onSaved={() => {}} />)
  // A typed key is what makes the section dirty without changing any config field.
  await userEvent.click(within(screen.getByRole('region', { name: 'Runner 1' })).getByRole('button', { name: 'Edit' }))
  await userEvent.type(screen.getByLabelText(/api key for local/i), 'k-1')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  const { has_key: _localKey, ...localConfig } = local
  const { has_key: _agyKey, ...agyConfig } = agy
  expect(put).toHaveBeenCalledWith([localConfig, agyConfig])
})

test('a saved agy runner renders as agy without an endpoint or key and saves an edited model', async () => {
  const put = vi.spyOn(api, 'putRunners').mockResolvedValue([agy])
  render(<RunnerEditor runners={[agy]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(screen.getByLabelText('Runner 1 kind')).toHaveValue('agy')
  expect(screen.queryByLabelText('Runner 1 endpoint')).not.toBeInTheDocument()
  expect(screen.queryByLabelText(/api key for/i)).not.toBeInTheDocument()
  // An edited field makes the row dirty, so the save is enabled.
  await userEvent.clear(screen.getByLabelText('Runner 1 model'))
  await userEvent.type(screen.getByLabelText('Runner 1 model'), 'm2')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  const { has_key: _hasKey, ...config } = agy
  expect(put).toHaveBeenCalledWith([{ ...config, model: 'm2' }])
})

test('a saved API runner renders and saves an edited model', async () => {
  const put = vi.spyOn(api, 'putRunners').mockResolvedValue([local])
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(screen.getByLabelText('Runner 1 kind')).toHaveValue('api')
  expect(screen.getByLabelText('Runner 1 endpoint')).toHaveValue('http://x/v1')
  expect(screen.getByLabelText('Runner 1 JSON mode')).toBeChecked()
  // An edited field makes the row dirty, so the save is enabled.
  await userEvent.clear(screen.getByLabelText('Runner 1 model'))
  await userEvent.type(screen.getByLabelText('Runner 1 model'), 'm2')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  const { has_key: _hasKey, ...config } = local
  expect(put).toHaveBeenCalledWith([{ ...config, model: 'm2' }])
})

test('each runner is a region named Runner 1, Runner 2 holding its fields', async () => {
  render(<RunnerEditor runners={[local, agy]} onSaved={() => {}} />)
  const r1 = screen.getByRole('region', { name: 'Runner 1' })
  const r2 = screen.getByRole('region', { name: 'Runner 2' })
  // Only one row is open at a time, so each is checked in turn.
  await userEvent.click(within(r1).getByRole('button', { name: 'Edit' }))
  expect(within(r1).getByLabelText('Runner 1 name')).toHaveValue('local')
  await userEvent.click(within(r2).getByRole('button', { name: 'Edit' }))
  expect(within(r2).getByLabelText('Runner 2 name')).toHaveValue('gemini')
})

test('an API runner shows visible labels for all fields; an agy runner omits Endpoint and JSON mode', async () => {
  render(<RunnerEditor runners={[local, agy]} onSaved={() => {}} />)
  // Only one row is open at a time, so each is checked while it is open.
  const r1 = screen.getByRole('region', { name: 'Runner 1' })
  await userEvent.click(within(r1).getByRole('button', { name: 'Edit' }))
  for (const label of ['Name', 'Kind', 'Model', 'Parallel', 'Timeout (s)', 'Endpoint', 'JSON mode', 'Reasoning']) {
    expect(within(r1).getByText(label)).toBeInTheDocument()
  }

  const r2 = screen.getByRole('region', { name: 'Runner 2' })
  await userEvent.click(within(r2).getByRole('button', { name: 'Edit' }))
  for (const label of ['Name', 'Kind', 'Model', 'Parallel', 'Timeout (s)']) {
    expect(within(r2).getByText(label)).toBeInTheDocument()
  }
  expect(within(r2).queryByText('Endpoint')).not.toBeInTheDocument()
  expect(within(r2).queryByText('JSON mode')).not.toBeInTheDocument()
})

test('an unsaved row offers Cancel instead of Remove runner, and Cancel drops it', async () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  const header = screen.getByRole('heading', { level: 3, name: 'Runners' }).parentElement!
  // The count is the server's list, so a row that was never saved does not raise it.
  expect(within(header).getByText('1')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Add runner' }))
  const row = screen.getByRole('region', { name: 'Runner 2' })
  expect(within(row).queryByRole('button', { name: 'Remove runner' })).not.toBeInTheDocument()
  await userEvent.click(within(row).getByRole('button', { name: 'Cancel' }))
  expect(screen.queryByRole('region', { name: 'Runner 2' })).not.toBeInTheDocument()
  expect(within(header).getByText('1')).toBeInTheDocument()
  expect(screen.queryByText('1 unsaved change')).not.toBeInTheDocument()
})

test('a saved row keeps Remove runner and has no Cancel', async () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(screen.getByRole('button', { name: 'Remove runner' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Cancel' })).not.toBeInTheDocument()
})

test('the heading, runner count, Save runners and Add runner are in the header row, and status and key footnote are below cards', () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  const heading = screen.getByRole('heading', { level: 3, name: 'Runners' })
  const header = heading.parentElement!
  const addBtn = screen.getByRole('button', { name: 'Add runner' })
  const saveBtn = screen.getByRole('button', { name: 'Save runners' })
  expect(within(header).getByText('1')).toBeInTheDocument()
  expect(header).toContainElement(addBtn)
  expect(header).toContainElement(saveBtn)

  expect(screen.getByText("Changing a runner's endpoint or kind, or removing it, deletes its stored key.")).toBeInTheDocument()
})

test('Remove runner button has the danger style', async () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(screen.getByRole('button', { name: 'Remove runner' })).toHaveClass('text-crimson')
})

test('no runners shows No runners yet.', () => {
  render(<RunnerEditor runners={[]} onSaved={() => {}} />)
  expect(screen.getByText('No runners yet.')).toBeInTheDocument()
})

test('usedBy puts one pill per slot on the matching saved runner, and none on an unsaved new row', async () => {
  render(<RunnerEditor runners={[local, agy]} onSaved={() => {}} usedBy={{ draft: 'local', review: 'local', fluency: 'gemini' }} />)
  const r1 = screen.getByRole('region', { name: 'Runner 1' })
  const r2 = screen.getByRole('region', { name: 'Runner 2' })
  await userEvent.click(within(r1).getByRole('button', { name: 'Edit' }))
  expect(within(r1).getByText('Used by Draft')).toBeInTheDocument()
  expect(within(r1).getByText('Used by Review')).toBeInTheDocument()
  expect(within(r1).queryByText('Used by Fluency')).not.toBeInTheDocument()
  // Open Runner 2 so the negative is about an open non-matching card, not a collapsed one.
  await userEvent.click(within(r2).getByRole('button', { name: 'Edit' }))
  expect(within(r2).getByText('Used by Fluency')).toBeInTheDocument()
  expect(within(r2).queryByText('Used by Draft')).not.toBeInTheDocument()
  expect(within(r2).queryByText('Used by Review')).not.toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Add runner' }))
  const r3 = screen.getByRole('region', { name: 'Runner 3' })
  await userEvent.type(within(r3).getByLabelText('Runner 3 name'), 'local')
  expect(within(r3).queryByText(/Used by/)).not.toBeInTheDocument()
})

test('onDirtyChange reports dirty state for edits, adds, removes, restores, and saves', async () => {
  const onDirtyChange = vi.fn()
  const put = vi.spyOn(api, 'putRunners').mockResolvedValue([{ ...local, name: 'renamed' }])
  const { unmount } = render(<RunnerEditor runners={[local]} onSaved={() => {}} onDirtyChange={onDirtyChange} />)
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)

  // Edit
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const nameInput = screen.getByLabelText('Runner 1 name')
  await userEvent.type(nameInput, '-mod')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)

  // Restore
  await userEvent.clear(nameInput)
  await userEvent.type(nameInput, 'local')
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)

  // Add row
  await userEvent.click(screen.getByRole('button', { name: 'Add runner' }))
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)

  // Remove added row
  await userEvent.click(within(screen.getByRole('region', { name: 'Runner 2' })).getByRole('button', { name: 'Cancel' }))
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)

  // Remove row 1
  await userEvent.click(within(screen.getByRole('region', { name: 'Runner 1' })).getByRole('button', { name: 'Edit' }))
  await userEvent.click(within(screen.getByRole('region', { name: 'Runner 1' })).getByRole('button', { name: 'Remove runner' }))
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  unmount()

  // Fresh render for save
  onDirtyChange.mockClear()
  render(<RunnerEditor runners={[local]} onSaved={() => {}} onDirtyChange={onDirtyChange} />)
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const nameInput2 = screen.getByLabelText('Runner 1 name')
  await userEvent.clear(nameInput2)
  await userEvent.type(nameInput2, 'renamed')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)

  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(put).toHaveBeenCalled()
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
})


const orRunner: RunnerView = { ...local, name: 'or', base_url: 'https://openrouter.ai/api/v1' }
const batchLabel = (n = 1) => `Runner ${n} batch`

test('shows the batch box only for an OpenRouter endpoint', async () => {
  render(<RunnerEditor runners={[orRunner, { ...local, name: 'lan', base_url: 'http://localhost:8080/v1' }, agy]} onSaved={() => {}} />)
  await userEvent.click(within(screen.getByRole('region', { name: 'Runner 1' })).getByRole('button', { name: 'Edit' }))
  expect(screen.getByLabelText(batchLabel(1))).toBeInTheDocument()
  expect(screen.queryByLabelText(batchLabel(2))).not.toBeInTheDocument()
  expect(screen.queryByLabelText(batchLabel(3))).not.toBeInTheDocument()
  expect(screen.getByText('Batch: about half price, answers in minutes to hours. Draft, Review and Fluency; other stages make normal calls.')).toBeInTheDocument()
})

test('shows the batch box for an openrouter.ai subdomain but not a look-alike host', async () => {
  render(<RunnerEditor runners={[{ ...orRunner, base_url: 'https://eu.openrouter.ai/v1' }, { ...orRunner, name: 'x', base_url: 'https://notopenrouter.ai/v1' }]} onSaved={() => {}} />)
  await userEvent.click(within(screen.getByRole('region', { name: 'Runner 1' })).getByRole('button', { name: 'Edit' }))
  expect(screen.getByLabelText(batchLabel(1))).toBeInTheDocument()
  expect(screen.queryByLabelText(batchLabel(2))).not.toBeInTheDocument()
})

test('saves batch with the runners', async () => {
  const put = vi.spyOn(api, 'putRunners').mockImplementation(async (configs) => echoRunners(configs))
  render(<RunnerEditor runners={[orRunner]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.click(screen.getByLabelText(batchLabel()))
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(put).toHaveBeenCalledWith([expect.objectContaining({ name: 'or', batch: true })])
  expect(await screen.findByLabelText(batchLabel())).toBeChecked()
})

test('clears batch when the endpoint leaves OpenRouter', async () => {
  const put = vi.spyOn(api, 'putRunners').mockImplementation(async (configs) => echoRunners(configs))
  render(<RunnerEditor runners={[{ ...orRunner, batch: true }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const endpoint = screen.getByLabelText('Runner 1 endpoint')
  await userEvent.clear(endpoint)
  await userEvent.type(endpoint, 'http://localhost:8080/v1')
  expect(screen.queryByLabelText(batchLabel())).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(put).toHaveBeenCalledWith([expect.objectContaining({ batch: false })])
})

test('a ticked box counts as an unsaved edit', async () => {
  const onDirtyChange = vi.fn()
  render(<RunnerEditor runners={[orRunner]} onSaved={() => {}} onDirtyChange={onDirtyChange} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.click(screen.getByLabelText(batchLabel()))
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.click(screen.getByLabelText(batchLabel()))
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
})

test('shows the server refusal of a batch runner like any save error', async () => {
  vi.spyOn(api, 'putRunners').mockRejectedValue(new api.ApiError(422, { detail: 'batch needs a model id, not a preset' }))
  render(<RunnerEditor runners={[{ ...orRunner, model: '@preset/x' }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.click(screen.getByLabelText(batchLabel()))
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(await findToast()).toHaveTextContent('batch needs a model id, not a preset')
})

test('shows saved lines per call and sends an edit', async () => {
  const put = vi.spyOn(api, 'putRunners').mockImplementation(async (configs) => echoRunners(configs))
  render(<RunnerEditor runners={[{ ...local, chunk_size: 8 }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const field = screen.getByLabelText('Runner 1 lines per call')
  expect(field).toHaveValue(8)
  fireEvent.change(field, { target: { value: '12' } })
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(put.mock.calls[0][0][0]).toMatchObject({ chunk_size: 12 })
})

test('starts a new runner at 30 lines per call', async () => {
  render(<RunnerEditor runners={[]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Add runner' }))
  expect(screen.getByLabelText('Runner 1 lines per call')).toHaveValue(30)
})

test.each(['', '0', '101', '8.5'])('refuses lines per call %j', async (value) => {
  const put = vi.spyOn(api, 'putRunners')
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  fireEvent.change(screen.getByLabelText('Runner 1 lines per call'), { target: { value } })
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Runner 1: lines per call must be 1 to 100.')
  expect(put).not.toHaveBeenCalled()
})

test('counts a lines per call edit as unsaved', async () => {
  const onDirtyChange = vi.fn()
  render(<RunnerEditor runners={[local]} onSaved={() => {}} onDirtyChange={onDirtyChange} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  fireEvent.change(screen.getByLabelText('Runner 1 lines per call'), { target: { value: '12' } })
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
})

test('shows the lines per call tooltip text', async () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(screen.getByLabelText('Runner 1 lines per call')).toHaveAttribute('title', 'How many lines go in one request. Lower it for a small model that drops lines; raise Parallel to keep the speed.')
})

test('keeps lines per call when switching runner kind', async () => {
  render(<RunnerEditor runners={[{ ...local, chunk_size: 8 }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'agy')
  expect(screen.getByLabelText('Runner 1 lines per call')).toHaveValue(8)
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'api')
  expect(screen.getByLabelText('Runner 1 lines per call')).toHaveValue(8)
})

test('heads cards with the name and kind, including a new runner', async () => {
  render(<RunnerEditor runners={[local, agy]} onSaved={() => {}} />)
  expect(within(screen.getByRole('region', { name: 'Runner 1' })).getByText('local')).toBeInTheDocument()
  expect(within(screen.getByRole('region', { name: 'Runner 1' })).getByText('API')).toBeInTheDocument()
  expect(within(screen.getByRole('region', { name: 'Runner 2' })).getByText('AGY')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Add runner' }))
  expect(screen.getByText('Untitled runner')).toBeInTheDocument()
})

test('labels the agy kind AGY and still sends agy', async () => {
  const put = vi.spyOn(api, 'putRunners').mockImplementation(async (configs) => echoRunners(configs))
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(screen.getByRole('option', { name: 'AGY' })).toHaveValue('agy')
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'agy')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(put.mock.calls[0][0][0].type).toBe('agy')
})

test('shows the JSON mode hint on an API card only', async () => {
  render(<RunnerEditor runners={[local, agy]} onSaved={() => {}} />)
  await userEvent.click(within(screen.getByRole('region', { name: 'Runner 1' })).getByRole('button', { name: 'Edit' }))
  const hint = 'Asks for a JSON reply. Turn it off if replies fail or come back short.'
  expect(within(screen.getByRole('region', { name: 'Runner 1' })).getByText(hint)).toBeInTheDocument()
  // Open Runner 2 so the negative is about an open agy card, not a collapsed one.
  await userEvent.click(within(screen.getByRole('region', { name: 'Runner 2' })).getByRole('button', { name: 'Edit' }))
  expect(within(screen.getByRole('region', { name: 'Runner 2' })).queryByText(hint)).not.toBeInTheDocument()
})

test('removes a runner after opening it', async () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.click(screen.getByRole('button', { name: 'Remove runner' }))
  expect(screen.getByText('No runners yet.')).toBeInTheDocument()
})

test('a collapsed runner shows only its name and kind', () => {
  render(<RunnerEditor runners={[saved('my-runner', 'api')]} onSaved={vi.fn()} />)
  expect(screen.getByText('my-runner')).toBeInTheDocument()
  expect(screen.getByText('API')).toBeInTheDocument()
  expect(screen.queryByLabelText('Runner 1 model')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Edit' })).toBeInTheDocument()
})

test('Edit opens the row and Close collapses it', async () => {
  render(<RunnerEditor runners={[saved('my-runner', 'api')]} onSaved={vi.fn()} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(screen.getByLabelText('Runner 1 model')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Close' }))
  expect(screen.queryByLabelText('Runner 1 model')).not.toBeInTheDocument()
})

test('opening a second runner collapses the first', async () => {
  render(<RunnerEditor runners={[saved('first', 'api'), saved('second', 'api')]} onSaved={vi.fn()} />)
  await userEvent.click(within(screen.getByRole('region', { name: 'Runner 1' })).getByRole('button', { name: 'Edit' }))
  expect(screen.getByLabelText('Runner 1 model')).toBeInTheDocument()
  await userEvent.click(within(screen.getByRole('region', { name: 'Runner 2' })).getByRole('button', { name: 'Edit' }))
  expect(screen.queryByLabelText('Runner 1 model')).not.toBeInTheDocument()
})

test('Add runner appends an open row with Name focused and the stock defaults', async () => {
  render(<RunnerEditor runners={[saved('my-runner', 'api')]} onSaved={vi.fn()} />)
  await userEvent.click(screen.getByRole('button', { name: 'Add runner' }))
  expect(screen.getByText('Untitled runner')).toBeInTheDocument()
  expect(screen.getByLabelText('Runner 2 name')).toHaveFocus()
  expect(screen.getByLabelText('Runner 2 parallel')).toHaveValue(2)
  expect(screen.getByLabelText('Runner 2 lines per call')).toHaveValue(30)
  expect(screen.getByLabelText('Runner 2 timeout')).toHaveValue(120)
})

test('an open row has no divider between its header and its form', async () => {
  render(<RunnerEditor runners={[saved('my-runner', 'api')]} onSaved={vi.fn()} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const form = screen.getByLabelText('Runner 1 model').closest('.redit')
  expect(form).not.toHaveClass('border-t')
})

test('Save runners sits in the header, is disabled with no changes and states the count', async () => {
  render(<RunnerEditor runners={[saved('my-runner', 'api')]} onSaved={vi.fn()} />)
  const save = screen.getByRole('button', { name: 'Save runners' })
  expect(save).toBeDisabled()
  await userEvent.click(screen.getByRole('button', { name: 'Add runner' }))
  expect(screen.getByText('1 unsaved change')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Save runners' })).toBeEnabled()
})

test('removing a saved runner counts as one unsaved change', async () => {
  render(<RunnerEditor runners={[saved('first', 'api'), saved('second', 'api')]} onSaved={vi.fn()} />)
  const second = screen.getByRole('region', { name: 'Runner 2' })
  await userEvent.click(within(second).getByRole('button', { name: 'Edit' }))
  await userEvent.click(within(second).getByRole('button', { name: 'Remove runner' }))
  expect(screen.getByText('1 unsaved change')).toBeInTheDocument()
  expect(screen.queryByText('0 unsaved changes')).not.toBeInTheDocument()
})

test('an invalid row still reports its position among all rows', async () => {
  render(<RunnerEditor runners={[saved('my-runner', 'api')]} onSaved={vi.fn()} />)
  await userEvent.click(screen.getByRole('button', { name: 'Add runner' }))
  await userEvent.type(screen.getByLabelText('Runner 2 name'), 'second')
  await userEvent.clear(screen.getByLabelText('Runner 2 lines per call'))
  await userEvent.type(screen.getByLabelText('Runner 2 lines per call'), '0')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Runner 2: lines per call must be 1 to 100.')
})

test('a collapsed agy runner shows the AGY kind', () => {
  render(<RunnerEditor runners={[saved('agy-runner', 'agy')]} onSaved={vi.fn()} />)
  expect(screen.getByText('AGY')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Edit' })).toBeInTheDocument()
})

const structuredLabel = (n = 1) => `Runner ${n} Structured output`

test('structured output is saved for an API runner', async () => {
  const put = vi.spyOn(api, 'putRunners').mockImplementation(async (configs) => echoRunners(configs))
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(screen.getByText("Sends each reply's shape as a schema. Turn it off if the provider refuses it.")).toBeInTheDocument()
  await userEvent.click(screen.getByLabelText(structuredLabel()))
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(put).toHaveBeenCalledWith([expect.objectContaining({ name: 'local', structured_output: true })])
  expect(await screen.findByLabelText(structuredLabel())).toBeChecked()
})

test('structured output is disabled while JSON mode is off', async () => {
  const put = vi.spyOn(api, 'putRunners').mockImplementation(async (configs) => echoRunners(configs))
  render(<RunnerEditor runners={[{ ...local, structured_output: true }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.click(screen.getByLabelText('Runner 1 JSON mode'))
  expect(screen.getByLabelText(structuredLabel())).toBeDisabled()
  expect(screen.getByLabelText(structuredLabel())).not.toBeChecked()
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(put).toHaveBeenCalledWith([expect.objectContaining({ json_mode: false, structured_output: false })])
})

test('an agy runner has no structured output box and saves it off', async () => {
  const put = vi.spyOn(api, 'putRunners').mockImplementation(async (configs) => echoRunners(configs))
  render(<RunnerEditor runners={[{ ...agy, structured_output: true }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(screen.queryByLabelText(structuredLabel())).not.toBeInTheDocument()
  await userEvent.type(screen.getByLabelText('Runner 1 model'), '-x')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(put).toHaveBeenCalledWith([expect.objectContaining({ type: 'agy', structured_output: false })])
})

beforeEach(mountToaster)
