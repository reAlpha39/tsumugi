import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { ConfirmDelete } from './ConfirmDelete'

afterEach(cleanup)

test('the first click asks, the second confirms', async () => {
  const onConfirm = vi.fn()
  render(<ConfirmDelete onConfirm={onConfirm} />)
  await userEvent.click(screen.getByRole('button', { name: 'Delete' }))
  expect(onConfirm).not.toHaveBeenCalled()
  expect(screen.getByRole('button', { name: 'Cancel' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Confirm delete' }))
  expect(onConfirm).toHaveBeenCalledTimes(1)
})

test('the first button can say what it deletes', async () => {
  render(<ConfirmDelete label="Delete route" onConfirm={vi.fn()} />)
  await userEvent.click(screen.getByRole('button', { name: 'Delete route' }))
  expect(screen.getByRole('button', { name: 'Confirm delete' })).toBeInTheDocument()
})

test('Cancel and Escape put Delete back', async () => {
  render(<ConfirmDelete onConfirm={vi.fn()} />)
  await userEvent.click(screen.getByRole('button', { name: 'Delete' }))
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(screen.getByRole('button', { name: 'Delete' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Delete' }))
  await userEvent.keyboard('{Escape}')
  expect(screen.getByRole('button', { name: 'Delete' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Confirm delete' })).not.toBeInTheDocument()
})

test('focus follows the buttons: Confirm delete on ask, Delete again after Escape or Cancel', async () => {
  render(<ConfirmDelete onConfirm={vi.fn()} />)
  await userEvent.click(screen.getByRole('button', { name: 'Delete' }))
  expect(screen.getByRole('button', { name: 'Confirm delete' })).toHaveFocus()
  await userEvent.keyboard('{Escape}')
  expect(screen.getByRole('button', { name: 'Delete' })).toHaveFocus()
  await userEvent.click(screen.getByRole('button', { name: 'Delete' }))
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(screen.getByRole('button', { name: 'Delete' })).toHaveFocus()
})

test('a reset while focus is elsewhere does not take focus', async () => {
  render(<><input aria-label="other" /><ConfirmDelete onConfirm={vi.fn()} /></>)
  await userEvent.click(screen.getByRole('button', { name: 'Delete' }))
  screen.getByLabelText('other').focus()
  await userEvent.keyboard('{Escape}')
  expect(screen.getByLabelText('other')).toHaveFocus()
})
