import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { RunnerView } from '../../../types'
import { RunnerDialog, type RunnerDialogProps } from './RunnerDialog'

const saved: RunnerView = { name: 'fake', type: 'api', base_url: 'https://openrouter.ai/api/v1', model: 'm', json_mode: true, structured_output: false, max_concurrency: 2, chunk_size: 30, timeout_s: 120, reasoning: 'default', batch: false, has_key: true }

function show(over: Partial<RunnerDialogProps> = {}) {
  const props: RunnerDialogProps = {
    saved, otherNames: [], usedBy: [],
    onSave: vi.fn().mockResolvedValue('saved'), onRemove: vi.fn().mockResolvedValue(true), onClearKey: vi.fn().mockResolvedValue(undefined),
    onClose: vi.fn(), onDirtyChange: vi.fn(), ...over,
  }
  return { props, user: userEvent.setup(), ...render(<RunnerDialog {...props} />) }
}

test('Add runner opens empty with the defaults', () => {
  show({ saved: null })
  expect(screen.getByRole('heading', { name: 'Add runner' })).toBeInTheDocument()
  expect(screen.getByLabelText('Name')).toHaveValue('')
  expect(screen.getByLabelText('Name')).toHaveFocus()
  expect(screen.getByLabelText('Parallel')).toHaveValue(2)
  expect(screen.getByLabelText('Lines per call')).toHaveValue(30)
  expect(screen.getByLabelText('Timeout (s)')).toHaveValue(120)
  expect(screen.getByLabelText('JSON mode')).toBeChecked()
  expect(screen.getByRole('button', { name: 'Add runner' })).toBeInTheDocument()
})

test('Kind AGY hides the API fields and sets the agy timeout', async () => {
  const { user } = show({ saved: null })
  await user.selectOptions(screen.getByLabelText('Kind'), 'AGY')
  expect(screen.queryByLabelText('Endpoint')).toBeNull()
  expect(screen.queryByLabelText('JSON mode')).toBeNull()
  expect(screen.queryByLabelText('Reasoning')).toBeNull()
  expect(screen.getByLabelText('Timeout (s)')).toHaveValue(600)
})

test('the Batch box shows only for an OpenRouter endpoint', async () => {
  const { user } = show()
  expect(screen.getByLabelText(/^Batch:/)).toBeInTheDocument()
  await user.clear(screen.getByLabelText('Endpoint'))
  await user.type(screen.getByLabelText('Endpoint'), 'http://localhost:1234/v1')
  expect(screen.queryByLabelText(/^Batch:/)).toBeNull()
})

test('an empty or bad Endpoint stops Save and shows the reason under the field', async () => {
  const { props, user } = show({ saved: null })
  await user.type(screen.getByLabelText('Name'), 'new')
  await user.click(screen.getByRole('button', { name: 'Add runner' }))
  const endpoint = screen.getByLabelText('Endpoint')
  expect(endpoint).toHaveAttribute('aria-invalid', 'true')
  expect(endpoint).toHaveFocus()
  expect(screen.getByText('Give the endpoint, for example https://openrouter.ai/api/v1.')).toBeInTheDocument()
  await user.type(endpoint, 'localhost:1234/v1')
  await user.click(screen.getByRole('button', { name: 'Add runner' }))
  expect(screen.getByText('The endpoint must start with http:// or https://.')).toBeInTheDocument()
  expect(props.onSave).not.toHaveBeenCalled()
})

test('a bad value stops Save and marks the field', async () => {
  const { props, user } = show()
  const parallel = screen.getByLabelText('Parallel')
  await user.clear(parallel)
  await user.type(parallel, '9')
  await user.click(screen.getByRole('button', { name: 'Save' }))
  expect(props.onSave).not.toHaveBeenCalled()
  expect(parallel).toHaveAttribute('aria-invalid', 'true')
  expect(parallel).toHaveFocus()
  const message = screen.getByText('Parallel must be a whole number from 1 to 8.')
  expect(parallel.getAttribute('aria-describedby')).toBe(message.id)
})

test('Save hands the draft to onSave', async () => {
  const { props, user } = show()
  await user.type(screen.getByLabelText('Model'), 'x')
  await user.click(screen.getByRole('button', { name: 'Save' }))
  expect(props.onSave).toHaveBeenCalledWith(expect.objectContaining({ name: 'fake', model: 'mx', max_concurrency: '2' }))
  expect(props.onClose).toHaveBeenCalled()
})

test('closing unchanged closes at once', async () => {
  const { props, user } = show()
  await user.click(screen.getByRole('button', { name: 'Close' }))
  expect(props.onClose).toHaveBeenCalledTimes(1)
})

test('closing with edits asks first', async () => {
  const { props, user } = show()
  await user.type(screen.getByLabelText('Model'), 'x')
  await user.keyboard('{Escape}')
  expect(screen.getByText('Discard changes?')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Keep editing' })).toHaveFocus()
  await user.click(screen.getByRole('button', { name: 'Keep editing' }))
  expect(screen.queryByText('Discard changes?')).toBeNull()
  expect(screen.getByLabelText('Model')).toHaveValue('mx')
  expect(props.onClose).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: 'Cancel' }))
  await user.click(screen.getByRole('button', { name: 'Discard' }))
  expect(props.onClose).toHaveBeenCalledTimes(1)
})

test('a click on the backdrop asks like the other close paths', async () => {
  const { user, container } = show()
  await user.type(screen.getByLabelText('Model'), 'x')
  await user.pointer({ keys: '[MouseLeft>]', target: container.firstElementChild as Element })
  expect(screen.getByText('Discard changes?')).toBeInTheDocument()
})

test('Escape on the question goes back to editing', async () => {
  const { props, user } = show()
  await user.type(screen.getByLabelText('Model'), 'x')
  await user.keyboard('{Escape}')
  await user.keyboard('{Escape}')
  expect(screen.queryByText('Discard changes?')).toBeNull()
  expect(props.onClose).not.toHaveBeenCalled()
})

test('nothing closes while saving', async () => {
  const { props, user } = show({ onSave: vi.fn(() => new Promise<never>(() => {})) })
  await user.click(screen.getByRole('button', { name: 'Save' }))
  expect(screen.getByLabelText('Model')).toBeDisabled()
  await user.keyboard('{Escape}')
  expect(props.onClose).not.toHaveBeenCalled()
})

test('Remove asks, naming the stages', async () => {
  const { props, user } = show({ usedBy: ['Fallback'] })
  await user.click(screen.getByRole('button', { name: 'Remove runner' }))
  expect(screen.getByText('Remove fake? Used by Fallback.')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Remove' }))
  expect(props.onRemove).toHaveBeenCalled()
  expect(props.onClose).toHaveBeenCalled()
})

test('a failed key keeps the popup open with the error', async () => {
  const { props, user } = show({ onSave: vi.fn().mockResolvedValue({ keyError: 'Key not saved: nope', saved }) })
  await user.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByText('Key not saved: nope')).toBeInTheDocument()
  expect(props.onClose).not.toHaveBeenCalled()
  expect(screen.getByLabelText('API key for fake')).not.toHaveAttribute('readonly')
})

test('reports dirty while edited', async () => {
  const { props, user } = show()
  await user.type(screen.getByLabelText('Model'), 'x')
  expect(props.onDirtyChange).toHaveBeenLastCalledWith(true)
  await user.keyboard('{Escape}')
  await user.click(screen.getByRole('button', { name: 'Discard' }))
  expect(props.onDirtyChange).toHaveBeenLastCalledWith(false)
})

test('Tab wraps inside the dialog', async () => {
  const { user } = show()
  screen.getByRole('button', { name: 'Save' }).focus()
  await user.tab()
  expect(screen.getByRole('button', { name: 'Close' })).toHaveFocus()
  await user.tab({ shift: true })
  expect(screen.getByRole('button', { name: 'Save' })).toHaveFocus()
})

test('focus goes back to the opener on close', () => {
  const opener = render(<button>opener</button>)
  screen.getByText('opener').focus()
  const { unmount } = show()
  expect(screen.getByLabelText('Name')).toHaveFocus()
  unmount()
  expect(screen.getByText('opener')).toHaveFocus()
  opener.unmount()
})

test('Escape during IME composition does nothing', async () => {
  const { props } = show()
  const event = new KeyboardEvent('keydown', { key: 'Escape', isComposing: true, bubbles: true, cancelable: true })
  window.dispatchEvent(event)
  expect(event.defaultPrevented).toBe(false)
  expect(props.onClose).not.toHaveBeenCalled()
})

test('Escape and Tab belong to the leave-page prompt while it shows', async () => {
  const { props, user } = show()
  await user.type(screen.getByLabelText('Model'), 'x')
  render(<div role="alertdialog">leave</div>)
  await user.keyboard('{Escape}')
  expect(screen.queryByText('Discard changes?')).toBeNull()
  screen.getByRole('button', { name: 'Save' }).focus()
  const tab = new KeyboardEvent('keydown', { key: 'Tab', bubbles: true, cancelable: true })
  window.dispatchEvent(tab)
  expect(tab.defaultPrevented).toBe(false)
  expect(props.onClose).not.toHaveBeenCalled()
})

test('Close works while only the Remove question shows', async () => {
  const { props, user } = show()
  await user.click(screen.getByRole('button', { name: 'Remove runner' }))
  await user.click(screen.getByRole('button', { name: 'Close' }))
  expect(props.onClose).toHaveBeenCalledTimes(1)
})

test('a throwing save leaves the popup open without an unhandled rejection', async () => {
  const { props, user } = show({ onSave: vi.fn().mockRejectedValue(new Error('boom')) })
  await user.click(screen.getByRole('button', { name: 'Save' }))
  expect(props.onSave).toHaveBeenCalled()
  expect(props.onClose).not.toHaveBeenCalled()
  expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled()
})

test('a throwing remove leaves the popup open', async () => {
  const { props, user } = show({ onRemove: vi.fn().mockRejectedValue(new Error('boom')) })
  await user.click(screen.getByRole('button', { name: 'Remove runner' }))
  await user.click(screen.getByRole('button', { name: 'Remove' }))
  expect(props.onClose).not.toHaveBeenCalled()
  expect(screen.queryByText(/^Remove fake\?/)).toBeNull()
})

const agyView: RunnerView = { ...saved, name: 'g', type: 'agy', base_url: null, model: 'gemini', has_key: false }

test('a locked key shows only the mask', () => {
  show()
  const field = screen.getByLabelText('API key for fake')
  expect(field).toHaveValue('••••••••')
  expect(field).toHaveAttribute('readonly')
  expect(screen.getByText('Key set')).toBeInTheDocument()
})

test('Replace then a typed key goes to onSave', async () => {
  const { props, user } = show()
  await user.click(screen.getByRole('button', { name: 'Replace' }))
  await user.type(screen.getByLabelText('API key for fake'), 'k-2')
  expect(screen.getByText('Key will be replaced on save')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Save' }))
  expect(props.onSave).toHaveBeenCalledWith(expect.objectContaining({ key: 'k-2' }))
})

test('Replace with nothing typed sends no key', async () => {
  const { props, user } = show()
  await user.click(screen.getByRole('button', { name: 'Replace' }))
  expect(screen.getByText('Key set')).toBeInTheDocument()
  await user.type(screen.getByLabelText('Model'), 'x') // a change, so Save has something to send
  await user.click(screen.getByRole('button', { name: 'Save' }))
  expect(props.onSave).toHaveBeenCalledWith(expect.objectContaining({ key: '' }))
})

test('a changed endpoint on a locked key reads Key will be removed on save', async () => {
  const { user } = show()
  await user.type(screen.getByLabelText('Endpoint'), 'x')
  expect(screen.getByText('Key will be removed on save')).toBeInTheDocument()
  expect(screen.getByLabelText('API key for fake')).not.toHaveAttribute('readonly')
})

test('a failed key never shows the key', async () => {
  const { user } = show({ saved: { ...saved, has_key: false }, onSave: vi.fn().mockResolvedValue({ keyError: 'Key not saved: nope', saved }) })
  await user.type(screen.getByLabelText('API key for fake'), 'sk-secret')
  await user.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByText('Key not saved: nope')).toBeInTheDocument()
  expect(document.body.textContent).not.toContain('sk-secret')
})

test('switching to AGY drops a typed key', async () => {
  const { user } = show({ saved: { ...saved, has_key: false } })
  await user.type(screen.getByLabelText('API key for fake'), 'k')
  await user.selectOptions(screen.getByLabelText('Kind'), 'AGY')
  await user.selectOptions(screen.getByLabelText('Kind'), 'API')
  expect(screen.getByLabelText('API key for fake')).toHaveValue('')
})

test('the Batch tick clears when the endpoint leaves OpenRouter', async () => {
  const { props, user } = show({ saved: { ...saved, batch: true } })
  expect(screen.getByLabelText(/^Batch:/)).toBeChecked()
  await user.clear(screen.getByLabelText('Endpoint'))
  await user.type(screen.getByLabelText('Endpoint'), 'http://localhost:1234/v1')
  await user.clear(screen.getByLabelText('Endpoint'))
  await user.type(screen.getByLabelText('Endpoint'), 'https://openrouter.ai/api/v1')
  expect(screen.getByLabelText(/^Batch:/)).not.toBeChecked()
  await user.click(screen.getByRole('button', { name: 'Save' }))
  expect(props.onSave).toHaveBeenCalledWith(expect.objectContaining({ batch: false }))
})

test('Batch shows for an openrouter.ai subdomain but not a look-alike host', async () => {
  const { user } = show()
  await user.clear(screen.getByLabelText('Endpoint'))
  await user.type(screen.getByLabelText('Endpoint'), 'https://eu.openrouter.ai/v1')
  expect(screen.getByLabelText(/^Batch:/)).toBeInTheDocument()
  await user.clear(screen.getByLabelText('Endpoint'))
  await user.type(screen.getByLabelText('Endpoint'), 'https://notopenrouter.ai/v1')
  expect(screen.queryByLabelText(/^Batch:/)).toBeNull()
})

test('Structured output is disabled while JSON mode is off', async () => {
  const { user } = show({ saved: { ...saved, structured_output: true } })
  expect(screen.getByLabelText('Structured output')).toBeChecked()
  await user.click(screen.getByLabelText('JSON mode'))
  expect(screen.getByLabelText('Structured output')).toBeDisabled()
  expect(screen.getByLabelText('Structured output')).not.toBeChecked()
})

test('Reasoning shows on API runners only; its hint shows for low to high and describes the select', async () => {
  const { user } = show()
  const select = screen.getByLabelText('Reasoning')
  expect(screen.queryByText(/Higher levels answer slower/)).toBeNull()
  await user.selectOptions(select, 'High')
  const hint = screen.getByText(/Higher levels answer slower/)
  expect(select.getAttribute('aria-describedby')).toBe(hint.id)
  await user.selectOptions(select, 'Off')
  expect(screen.queryByText(/Higher levels answer slower/)).toBeNull()
})

test('an AGY runner has no Reasoning and its model field says where to copy the id', () => {
  show({ saved: agyView })
  expect(screen.queryByLabelText('Reasoning')).toBeNull()
  expect(screen.getByText('Copy the model id from the output of agy models.')).toBeInTheDocument()
})

test('the JSON mode hint shows on an API runner only', () => {
  const view = show()
  expect(screen.getByText(/Asks for a JSON reply/)).toBeInTheDocument()
  view.unmount()
  show({ saved: agyView })
  expect(screen.queryByText(/Asks for a JSON reply/)).toBeNull()
})

test('Kind Codex CLI shows Reasoning and the Codex model hint, and hides the API fields', async () => {
  const { user } = show({ saved: null })
  await user.selectOptions(screen.getByLabelText('Kind'), 'Codex CLI')
  expect(screen.getByLabelText('Reasoning')).toBeInTheDocument()
  expect(screen.queryByLabelText('Endpoint')).toBeNull()
  expect(screen.queryByLabelText('JSON mode')).toBeNull()
  expect(screen.queryByLabelText(/^Batch:/)).toBeNull()
  expect(screen.getByText('The Codex model id, for example gpt-6-luna.')).toBeInTheDocument()
})

test('API and Codex runners offer Extra high and Max reasoning', async () => {
  const { user } = show({ saved: null })
  const levels = () => Array.from(screen.getByLabelText('Reasoning').querySelectorAll('option')).map((o) => o.textContent)
  const all = ['Default', 'Off', 'Low', 'Medium', 'High', 'Extra high', 'Max']
  expect(levels()).toEqual(all)
  await user.selectOptions(screen.getByLabelText('Kind'), 'Codex CLI')
  expect(levels()).toEqual(all)
})
