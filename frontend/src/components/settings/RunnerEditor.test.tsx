import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import type { RunnerView } from '../../types'
import { RunnerEditor } from './RunnerEditor'

const local: RunnerView = { name: 'local', type: 'api', base_url: 'http://x/v1', model: 'm', json_mode: true, max_concurrency: 2, timeout_s: 120, reasoning: 'default', has_key: false }
const agy: RunnerView = { name: 'gemini', type: 'agy', base_url: null, model: 'gemini-3.8-flash-medium', json_mode: true, max_concurrency: 2, timeout_s: 600, reasoning: 'default', has_key: false }

test('key field is write-only', async () => {
  const put = vi.spyOn(api, 'putRunnerKey').mockResolvedValue(undefined)
  render(<RunnerEditor runners={[{ name: 'local', type: 'api', base_url: 'http://x/v1', model: 'm', json_mode: true, max_concurrency: 2, timeout_s: 120, reasoning: 'default', has_key: false }]} onSaved={() => {}} />)
  const field = screen.getByLabelText(/api key for local/i)
  expect(field).toHaveAttribute('type', 'password')
  expect(field).toHaveAttribute('autocomplete', 'new-password') // browsers ignore "off" on password fields
  await userEvent.type(field, 'sk-1')
  await userEvent.click(screen.getByRole('button', { name: /set key/i }))
  expect(put).toHaveBeenCalledWith('local', 'sk-1')
  expect(field).toHaveValue('••••••••')
  expect(field).toHaveAttribute('readonly')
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
  expect(screen.getByLabelText(/api key for local/i)).toHaveValue('')
  expect(screen.getByLabelText(/api key for local/i)).not.toHaveAttribute('readonly')
})

test('a stored key stays masked and read-only after changing the model and saving', async () => {
  vi.spyOn(api, 'putRunners').mockResolvedValue([{ ...local, model: 'new-model', has_key: true }])
  const putKey = vi.spyOn(api, 'putRunnerKey')
  const deleteKey = vi.spyOn(api, 'deleteRunnerKey')
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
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

test('Replace opens an empty field and masks the key again after saving it', async () => {
  const put = vi.spyOn(api, 'putRunnerKey').mockResolvedValue(undefined)
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Replace' }))
  const field = screen.getByLabelText(/api key for local/i)
  expect(field).toHaveValue('')
  expect(field).not.toHaveAttribute('readonly')
  await userEvent.type(field, 'dummy-replacement')
  await userEvent.click(screen.getByRole('button', { name: 'Set key' }))
  expect(put).toHaveBeenCalledWith('local', 'dummy-replacement')
  expect(field).toHaveValue('••••••••')
  expect(field).toHaveAttribute('readonly')
  expect(screen.queryByDisplayValue('dummy-replacement')).not.toBeInTheDocument()
})

test('a failed replacement keeps the old key status and allows another attempt', async () => {
  vi.spyOn(api, 'putRunnerKey').mockRejectedValue(new api.ApiError(500, { detail: 'Could not save the key.' }))
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Replace' }))
  await userEvent.type(screen.getByLabelText(/api key for local/i), 'dummy-replacement')
  await userEvent.click(screen.getByRole('button', { name: 'Set key' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not save the key.')
  expect(screen.getByText('Key set')).toBeInTheDocument()
  expect(screen.getByLabelText(/api key for local/i)).toHaveValue('')
  expect(screen.getByLabelText(/api key for local/i)).not.toHaveAttribute('readonly')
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

test('renaming a saved runner sends its previous name so its key follows it', async () => {
  const put = vi.spyOn(api, 'putRunners').mockResolvedValue([{ ...local, name: 'renamed', has_key: true }])
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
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

test('a new row defaults to API with timeout 120', async () => {
  render(<RunnerEditor runners={[]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Add runner' }))
  expect(screen.getByLabelText('Runner 1 kind')).toHaveValue('api')
  expect(screen.getByLabelText('Runner 1 timeout')).toHaveValue(120)
  expect(screen.getByLabelText('Runner 1 endpoint')).toBeInTheDocument()
})

test('the kind select offers API and agy', () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  const options = within(screen.getByLabelText('Runner 1 kind')).getAllByRole('option').map((option) => option.textContent)
  expect(options).toEqual(['API', 'agy'])
})

test('choosing agy hides the endpoint, JSON mode and key controls and sets timeout 600 and parallel 2', async () => {
  render(<RunnerEditor runners={[{ ...local, has_key: true }]} onSaved={() => {}} />)
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'agy')
  expect(screen.queryByLabelText('Runner 1 endpoint')).not.toBeInTheDocument()
  expect(screen.queryByLabelText('Runner 1 JSON mode')).not.toBeInTheDocument()
  expect(screen.queryByLabelText(/api key for local/i)).not.toBeInTheDocument()
  expect(screen.getByLabelText('Runner 1 timeout')).toHaveValue(600)
  expect(screen.getByLabelText('Runner 1 parallel')).toHaveValue(2)
})

test('choosing agy keeps a timeout and parallel the person already changed', async () => {
  render(<RunnerEditor runners={[{ ...local, timeout_s: 90, max_concurrency: 3 }]} onSaved={() => {}} />)
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'agy')
  expect(screen.getByLabelText('Runner 1 timeout')).toHaveValue(90)
  expect(screen.getByLabelText('Runner 1 parallel')).toHaveValue(3)
})

test('choosing agy on a runner still at the API timeout sets parallel 2 too, and saves the switched runner', async () => {
  const put = vi.spyOn(api, 'putRunners').mockResolvedValue([{ ...agy, name: 'local', model: 'm' }])
  render(<RunnerEditor runners={[{ ...local, max_concurrency: 4, timeout_s: 120 }]} onSaved={() => {}} />)
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'agy')
  expect(screen.getByLabelText('Runner 1 timeout')).toHaveValue(600)
  expect(screen.getByLabelText('Runner 1 parallel')).toHaveValue(2)
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(put).toHaveBeenCalledWith([{ name: 'local', type: 'agy', base_url: null, model: 'm', json_mode: true, max_concurrency: 2, timeout_s: 600, reasoning: 'default' }])
})

test('a changed timeout keeps its parallel too when the runner is switched to agy and saved', async () => {
  const put = vi.spyOn(api, 'putRunners').mockResolvedValue([{ ...agy, name: 'local', model: 'm', timeout_s: 300, max_concurrency: 4 }])
  render(<RunnerEditor runners={[{ ...local, max_concurrency: 4, timeout_s: 300 }]} onSaved={() => {}} />)
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'agy')
  expect(screen.getByLabelText('Runner 1 timeout')).toHaveValue(300)
  expect(screen.getByLabelText('Runner 1 parallel')).toHaveValue(4)
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(put).toHaveBeenCalledWith([{ name: 'local', type: 'agy', base_url: null, model: 'm', json_mode: true, max_concurrency: 4, timeout_s: 300, reasoning: 'default' }])
})

test('the footnote says a changed endpoint or kind, or a removed runner, deletes its stored key', () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  expect(screen.getByText("Changing a runner's endpoint or kind, or removing it, deletes its stored key.")).toBeInTheDocument()
})

test('choosing API again brings the controls back and returns the agy timeout to 120', async () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'agy')
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'api')
  expect(screen.getByLabelText('Runner 1 endpoint')).toHaveValue('http://x/v1')
  expect(screen.getByLabelText('Runner 1 JSON mode')).toBeInTheDocument()
  expect(screen.getByLabelText('Runner 1 timeout')).toHaveValue(120)
})

test('the model field of an agy row says to copy the id from agy models', async () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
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
    { name: 'gemini', type: 'agy', base_url: null, model: 'gemini-3.8-flash-medium', json_mode: true, max_concurrency: 2, timeout_s: 600, reasoning: 'default' },
  ])
  expect(await screen.findByText('Saved')).toBeInTheDocument()
})

const HINT = 'Higher levels answer slower; raise the timeout if calls time out.'

test('shows a Reasoning select on API cards only', () => {
  render(<RunnerEditor runners={[local, agy]} onSaved={() => {}} />)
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
  expect(screen.queryByLabelText('Runner 2 reasoning')).not.toBeInTheDocument()
})

test('sends the chosen reasoning on save', async () => {
  const put = vi.spyOn(api, 'putRunners').mockResolvedValue([{ ...local, reasoning: 'high' }])
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 reasoning'), 'high')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(put).toHaveBeenCalledWith([expect.objectContaining({ name: 'local', reasoning: 'high' })])
})

test('sends default for an agy card', async () => {
  const put = vi.spyOn(api, 'putRunners').mockResolvedValue([agy])
  render(<RunnerEditor runners={[agy]} onSaved={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(put).toHaveBeenCalledWith([expect.objectContaining({ name: 'gemini', type: 'agy', reasoning: 'default' })])
})

test('shows the timeout hint only for low to high', async () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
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

test('a changed level makes the section dirty', async () => {
  const onDirtyChange = vi.fn()
  render(<RunnerEditor runners={[local]} onSaved={() => {}} onDirtyChange={onDirtyChange} />)
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 reasoning'), 'high')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 reasoning'), 'default')
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
})

test('switching to agy and back resets reasoning to Default', async () => {
  render(<RunnerEditor runners={[{ ...local, reasoning: 'high' }]} onSaved={() => {}} />)
  expect(screen.getByLabelText('Runner 1 reasoning')).toHaveValue('high')
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'agy')
  expect(screen.queryByLabelText('Runner 1 reasoning')).not.toBeInTheDocument()
  await userEvent.selectOptions(screen.getByLabelText('Runner 1 kind'), 'api')
  expect(screen.getByLabelText('Runner 1 reasoning')).toHaveValue('default')
})

test('a saved agy runner renders as agy without an endpoint or key and saves unchanged', async () => {
  const put = vi.spyOn(api, 'putRunners').mockResolvedValue([agy])
  render(<RunnerEditor runners={[agy]} onSaved={() => {}} />)
  expect(screen.getByLabelText('Runner 1 kind')).toHaveValue('agy')
  expect(screen.queryByLabelText('Runner 1 endpoint')).not.toBeInTheDocument()
  expect(screen.queryByLabelText(/api key for/i)).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  const { has_key: _hasKey, ...config } = agy
  expect(put).toHaveBeenCalledWith([config])
})

test('a saved API runner renders and saves unchanged', async () => {
  const put = vi.spyOn(api, 'putRunners').mockResolvedValue([local])
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  expect(screen.getByLabelText('Runner 1 kind')).toHaveValue('api')
  expect(screen.getByLabelText('Runner 1 endpoint')).toHaveValue('http://x/v1')
  expect(screen.getByLabelText('Runner 1 JSON mode')).toBeChecked()
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  const { has_key: _hasKey, ...config } = local
  expect(put).toHaveBeenCalledWith([config])
})

test('each runner is a region named Runner 1, Runner 2 holding its fields', () => {
  render(<RunnerEditor runners={[local, agy]} onSaved={() => {}} />)
  const r1 = screen.getByRole('region', { name: 'Runner 1' })
  const r2 = screen.getByRole('region', { name: 'Runner 2' })
  expect(within(r1).getByLabelText('Runner 1 name')).toHaveValue('local')
  expect(within(r2).getByLabelText('Runner 2 name')).toHaveValue('gemini')
})

test('an API runner shows visible labels for all fields; an agy runner omits Endpoint and JSON mode', () => {
  render(<RunnerEditor runners={[local, agy]} onSaved={() => {}} />)
  const r1 = screen.getByRole('region', { name: 'Runner 1' })
  for (const label of ['Name', 'Kind', 'Model', 'Parallel', 'Timeout (s)', 'Endpoint', 'JSON mode', 'Reasoning']) {
    expect(within(r1).getByText(label)).toBeInTheDocument()
  }

  const r2 = screen.getByRole('region', { name: 'Runner 2' })
  for (const label of ['Name', 'Kind', 'Model', 'Parallel', 'Timeout (s)']) {
    expect(within(r2).getByText(label)).toBeInTheDocument()
  }
  expect(within(r2).queryByText('Endpoint')).not.toBeInTheDocument()
  expect(within(r2).queryByText('JSON mode')).not.toBeInTheDocument()
})

test('the heading Runners (level 3) and Add runner button are in the header row, and Save runners, status, and key footnote are below cards', () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  const heading = screen.getByRole('heading', { level: 3, name: 'Runners' })
  const addBtn = screen.getByRole('button', { name: 'Add runner' })
  expect(heading.parentElement).toBe(addBtn.parentElement)

  expect(screen.getByRole('button', { name: 'Save runners' })).toBeInTheDocument()
  expect(screen.getByText("Changing a runner's endpoint or kind, or removing it, deletes its stored key.")).toBeInTheDocument()
})

test('Remove runner button has the danger style', () => {
  render(<RunnerEditor runners={[local]} onSaved={() => {}} />)
  expect(screen.getByRole('button', { name: 'Remove runner 1' })).toHaveClass('text-crimson')
})

test('no runners shows No runners yet.', () => {
  render(<RunnerEditor runners={[]} onSaved={() => {}} />)
  expect(screen.getByText('No runners yet.')).toBeInTheDocument()
})

test('usedByDraft puts Used by Draft pill on the matching saved runner only, and not on unsaved new row', async () => {
  render(<RunnerEditor runners={[local, agy]} onSaved={() => {}} usedByDraft="local" />)
  const r1 = screen.getByRole('region', { name: 'Runner 1' })
  const r2 = screen.getByRole('region', { name: 'Runner 2' })
  expect(within(r1).getByText('Used by Draft')).toBeInTheDocument()
  expect(within(r2).queryByText('Used by Draft')).not.toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Add runner' }))
  const r3 = screen.getByRole('region', { name: 'Runner 3' })
  await userEvent.type(within(r3).getByLabelText('Runner 3 name'), 'local')
  expect(within(r3).queryByText('Used by Draft')).not.toBeInTheDocument()
})

test('onDirtyChange reports dirty state for edits, adds, removes, restores, and saves', async () => {
  const onDirtyChange = vi.fn()
  const put = vi.spyOn(api, 'putRunners').mockResolvedValue([{ ...local, name: 'renamed' }])
  const { unmount } = render(<RunnerEditor runners={[local]} onSaved={() => {}} onDirtyChange={onDirtyChange} />)
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)

  // Edit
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
  await userEvent.click(screen.getByRole('button', { name: 'Remove runner 2' }))
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)

  // Remove row 1
  await userEvent.click(screen.getByRole('button', { name: 'Remove runner 1' }))
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  unmount()

  // Fresh render for save
  onDirtyChange.mockClear()
  render(<RunnerEditor runners={[local]} onSaved={() => {}} onDirtyChange={onDirtyChange} />)
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
  const nameInput2 = screen.getByLabelText('Runner 1 name')
  await userEvent.clear(nameInput2)
  await userEvent.type(nameInput2, 'renamed')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)

  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(put).toHaveBeenCalled()
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
})

