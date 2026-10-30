import { act, fireEvent, render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { BusyButton } from './BusyButton'

test('spins while the promise from its click is out, and stops when it settles', async () => {
  let finish: () => void = () => {}
  render(<BusyButton onClick={() => new Promise<void>((resolve) => (finish = resolve))}>Save</BusyButton>)
  const button = screen.getByRole('button', { name: 'Save' })
  expect(screen.queryByTestId('button-spinner')).toBeNull()

  fireEvent.click(button)
  expect(button).toContainElement(screen.getByTestId('button-spinner'))
  expect(button).toHaveAttribute('aria-busy', 'true')

  await act(async () => finish())
  expect(screen.queryByTestId('button-spinner')).toBeNull()
  expect(button).toHaveAttribute('aria-busy', 'false')
})

test('does not spin for a click that returns nothing', () => {
  const onClick = vi.fn()
  render(<BusyButton onClick={onClick}>Open</BusyButton>)
  fireEvent.click(screen.getByRole('button'))
  expect(onClick).toHaveBeenCalledTimes(1)
  expect(screen.queryByTestId('button-spinner')).toBeNull()
})
