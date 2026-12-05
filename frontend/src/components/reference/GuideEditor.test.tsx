import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { GuideEditor, type GuideEditorProps } from './GuideEditor'

function setup(over: Partial<GuideEditorProps> = {}) {
  const props: GuideEditorProps = {
    initial: 'Keep honorifics.', busy: false, error: null,
    onSave: vi.fn(), onCancel: vi.fn(), onDirtyChange: vi.fn(), ...over,
  }
  render(<GuideEditor {...props} />)
  return props
}

test('opens with the guide text, focused', () => {
  setup()
  const box = screen.getByRole('textbox', { name: 'Style guide' })
  expect(box).toHaveValue('Keep honorifics.')
  expect(box).toHaveFocus()
})

test('reports dirty after typing and clean after typing it back', async () => {
  const { onDirtyChange } = setup()
  const box = screen.getByRole('textbox', { name: 'Style guide' })
  await userEvent.type(box, 'x')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.type(box, '{backspace}')
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
})

test('Save sends the draft', async () => {
  const { onSave } = setup()
  await userEvent.type(screen.getByRole('textbox', { name: 'Style guide' }), ' More.')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith('Keep honorifics. More.')
})

test('Cancel calls onCancel', async () => {
  const { onCancel } = setup()
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(onCancel).toHaveBeenCalled()
})

test('Save is disabled while busy, and the error shows under the buttons', () => {
  setup({ busy: true, error: 'Too long.' })
  expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Cancel' })).toBeDisabled()
  const alert = screen.getByRole('alert')
  expect(alert).toHaveTextContent('Too long.')
  expect(screen.getByRole('button', { name: 'Cancel' }).compareDocumentPosition(alert) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
})

test('a new initial after open does not reset the draft', async () => {
  const props = { initial: 'A', busy: false, error: null, onSave: vi.fn(), onCancel: vi.fn(), onDirtyChange: vi.fn() }
  const { rerender } = render(<GuideEditor {...props} />)
  await userEvent.type(screen.getByRole('textbox', { name: 'Style guide' }), 'B')
  rerender(<GuideEditor {...props} initial="Z" />)
  expect(screen.getByRole('textbox', { name: 'Style guide' })).toHaveValue('AB')
})

test('a newer guide arriving mid-Edit leaves an untouched editor clean', () => {
  const props = { initial: 'A', busy: false, error: null, onSave: vi.fn(), onCancel: vi.fn(), onDirtyChange: vi.fn() }
  const { rerender } = render(<GuideEditor {...props} />)
  rerender(<GuideEditor {...props} initial="Z" />)
  expect(props.onDirtyChange).toHaveBeenLastCalledWith(false)
})

test('the box caps at 640 px and scrolls', () => {
  setup()
  expect(screen.getByRole('textbox', { name: 'Style guide' })).toHaveClass('max-h-[640px]', 'overflow-y-auto')
})
