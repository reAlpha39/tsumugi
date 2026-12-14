import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Toaster } from './Toaster'
import { clearToasts, showError } from './toast'
import { toast } from '../../test/toast'

const texts = () => screen.queryAllByRole('alert').map((el) => el.textContent)

describe('Toaster', () => {
  afterEach(() => vi.useRealTimers())

  it('shows an error as an alert in the Notifications region', () => {
    render(<Toaster />)
    act(() => showError('Could not save.'))
    expect(toast()).toHaveTextContent('Could not save.')
  })

  it('Dismiss closes it', async () => {
    render(<Toaster />)
    act(() => showError('Could not save.'))
    await userEvent.click(screen.getByRole('button', { name: 'Dismiss' }))
    expect(screen.queryByRole('region', { name: 'Notifications' })).toBeNull()
  })

  it('keeps three, dropping the oldest', () => {
    render(<Toaster />)
    act(() => ['a', 'b', 'c', 'd'].forEach(showError))
    expect(texts()).toEqual(['b', 'c', 'd'])
  })

  it('the same message replaces, not stacks', () => {
    render(<Toaster />)
    act(() => ['a', 'b', 'a'].forEach(showError))
    expect(texts()).toEqual(['b', 'a'])
  })

  it('goes away after 5 seconds', () => {
    vi.useFakeTimers()
    render(<Toaster />)
    act(() => showError('a'))
    act(() => vi.advanceTimersByTime(4999))
    expect(texts()).toEqual(['a'])
    act(() => vi.advanceTimersByTime(1))
    expect(texts()).toEqual([])
  })

  it('the same message again starts its 5 seconds over', () => {
    vi.useFakeTimers()
    render(<Toaster />)
    act(() => showError('a'))
    act(() => vi.advanceTimersByTime(4000))
    act(() => showError('a'))
    act(() => vi.advanceTimersByTime(4000))
    expect(texts()).toEqual(['a'])
    act(() => vi.advanceTimersByTime(1000))
    expect(texts()).toEqual([])
  })

  it('an error shown before the Toaster mounts still appears', () => {
    showError('x')
    render(<Toaster />)
    expect(texts()).toEqual(['x'])
  })

  it('clearToasts empties the list', () => {
    render(<Toaster />)
    act(() => showError('a'))
    act(() => clearToasts())
    expect(screen.queryByRole('alert')).toBeNull()
  })
})
