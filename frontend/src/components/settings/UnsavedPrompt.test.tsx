import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { UnsavedPrompt } from './UnsavedPrompt'

test('the dialog is named Discard unsaved changes? and shows the text', () => {
  render(<UnsavedPrompt onStay={vi.fn()} onDiscard={vi.fn()} />)
  const dialog = screen.getByRole('alertdialog', { name: 'Discard unsaved changes?' })
  expect(dialog).toBeInTheDocument()
  expect(dialog).toHaveAttribute('aria-modal', 'true')
  expect(screen.getByText('Your edits on this page have not been saved.')).toBeInTheDocument()
})

test('Stay has focus', () => {
  render(<UnsavedPrompt onStay={vi.fn()} onDiscard={vi.fn()} />)
  expect(screen.getByRole('button', { name: 'Stay' })).toHaveFocus()
})

test('clicking Stay and Discard calls the matching handler once', async () => {
  const onStay = vi.fn()
  const onDiscard = vi.fn()
  const { rerender } = render(<UnsavedPrompt onStay={onStay} onDiscard={onDiscard} />)

  await userEvent.click(screen.getByRole('button', { name: 'Stay' }))
  expect(onStay).toHaveBeenCalledTimes(1)
  expect(onDiscard).not.toHaveBeenCalled()

  rerender(<UnsavedPrompt onStay={onStay} onDiscard={onDiscard} />)
  await userEvent.click(screen.getByRole('button', { name: 'Discard' }))
  expect(onDiscard).toHaveBeenCalledTimes(1)
})

test('Escape calls onStay and not onDiscard', async () => {
  const onStay = vi.fn()
  const onDiscard = vi.fn()
  render(<UnsavedPrompt onStay={onStay} onDiscard={onDiscard} />)

  await userEvent.keyboard('{Escape}')
  expect(onStay).toHaveBeenCalledTimes(1)
  expect(onDiscard).not.toHaveBeenCalled()
})
