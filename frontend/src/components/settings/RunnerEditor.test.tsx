import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import type { RunnerView } from '../../types'
import { RunnerEditor } from './RunnerEditor'

const local: RunnerView = { name: 'local', type: 'api', base_url: 'http://x/v1', model: 'm', json_mode: true, max_concurrency: 2, timeout_s: 120, has_key: false }

test('key field is write-only', async () => {
  const put = vi.spyOn(api, 'putRunnerKey').mockResolvedValue(undefined)
  render(<RunnerEditor runners={[{ name: 'local', type: 'api', base_url: 'http://x/v1', model: 'm', json_mode: true, max_concurrency: 2, timeout_s: 120, has_key: false }]} onSaved={() => {}} />)
  const field = screen.getByLabelText(/api key for local/i)
  expect(field).toHaveAttribute('type', 'password')
  expect(field).toHaveAttribute('autocomplete', 'new-password') // browsers ignore "off" on password fields
  await userEvent.type(field, 'sk-1')
  await userEvent.click(screen.getByRole('button', { name: /set key/i }))
  expect(put).toHaveBeenCalledWith('local', 'sk-1')
  expect(field).toHaveValue('')
})

test('the key field names the endpoint the key will go to, and the row shows only whether a key is saved', async () => {
  vi.spyOn(api, 'putRunnerKey').mockResolvedValue(undefined)
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  expect(screen.getByText('Key for local at http://x/v1')).toBeInTheDocument()
  expect(screen.getByText('No key')).toBeInTheDocument()
  await userEvent.type(screen.getByLabelText(/api key for local/i), 'sk-1')
  await userEvent.click(screen.getByRole('button', { name: 'Set key' }))
  expect(await screen.findByText('Key set')).toBeInTheDocument()
  expect(screen.queryByDisplayValue('sk-1')).not.toBeInTheDocument()
})

test('the field is cleared before the request finishes', async () => {
  let finish: () => void = () => {}
  vi.spyOn(api, 'putRunnerKey').mockReturnValue(new Promise<void>((resolve) => (finish = resolve)))
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  const field = screen.getByLabelText(/api key for local/i)
  await userEvent.type(field, 'sk-1')
  await userEvent.click(screen.getByRole('button', { name: 'Set key' }))
  expect(field).toHaveValue('')
  finish()
  expect(await screen.findByText('Key set')).toBeInTheDocument()
})

test('a runner with a key shows Key set and a Clear button that deletes it', async () => {
  const del = vi.spyOn(api, 'deleteRunnerKey').mockResolvedValue(undefined)
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
  expect(screen.getByText('Key set')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Clear' }))
  expect(del).toHaveBeenCalledWith('local')
  expect(await screen.findByText('No key')).toBeInTheDocument()
})

test('a failed key save shows the backend text and never the key', async () => {
  vi.spyOn(api, 'putRunnerKey').mockRejectedValue(new api.ApiError(404, { detail: 'unknown runner' }))
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.type(screen.getByLabelText(/api key for local/i), 'sk-1')
  await userEvent.click(screen.getByRole('button', { name: 'Set key' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('unknown runner')
  expect(screen.queryByDisplayValue('sk-1')).not.toBeInTheDocument()
})

test('a changed endpoint takes the key field away until the runners are saved', async () => {
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
  await userEvent.clear(screen.getByLabelText('Runner 1 endpoint'))
  await userEvent.type(screen.getByLabelText('Runner 1 endpoint'), 'http://evil/v1')
  expect(screen.queryByLabelText(/api key for local/i)).not.toBeInTheDocument()
  expect(screen.getByText(/save the runners first/i)).toBeInTheDocument()
})

test('saving sends the rows, reports the saved list and reflects has_key', async () => {
  const put = vi.spyOn(api, 'putRunners').mockResolvedValue([{ ...local, base_url: 'http://y/v1', has_key: false }])
  const onSaved = vi.fn()
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={onSaved} />)
  await userEvent.clear(screen.getByLabelText('Runner 1 endpoint'))
  await userEvent.type(screen.getByLabelText('Runner 1 endpoint'), 'http://y/v1')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  const { has_key: _hasKey, ...config } = local
  expect(put).toHaveBeenCalledWith([{ ...config, base_url: 'http://y/v1' }])
  expect(onSaved).toHaveBeenCalledWith([{ ...local, base_url: 'http://y/v1', has_key: false }])
  expect(await screen.findByText('No key')).toBeInTheDocument()
  expect(screen.getByText('Key for local at http://y/v1')).toBeInTheDocument()
})

test('a rejected save shows the backend detail, including a validation list', async () => {
  const put = vi.spyOn(api, 'putRunners').mockRejectedValue(new api.ApiError(422, { detail: 'runner names must be unique' }))
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('runner names must be unique')
  put.mockRejectedValue(new api.ApiError(422, { detail: [{ loc: ['body', 0, 'base_url'], msg: 'Value error, base_url must be an http(s) URL' }] }))
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(await screen.findByText(/base_url must be an http\(s\) URL/)).toBeInTheDocument()
})

test('rows can be added and removed', async () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Add runner' }))
  expect(screen.getByLabelText('Runner 2 name')).toHaveValue('')
  await userEvent.click(screen.getByRole('button', { name: 'Remove runner 1' }))
  expect(screen.queryByDisplayValue('local')).not.toBeInTheDocument()
})
