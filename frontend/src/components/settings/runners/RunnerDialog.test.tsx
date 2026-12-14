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
