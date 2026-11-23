import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { act, render, screen, fireEvent } from '@testing-library/react'
import { ThemeSwitch } from './ThemeSwitch'
import { THEME_KEY } from '../../theme'

function stubStorage(saved: string | null) {
  const store = { value: saved }
  const storage = {
    getItem: vi.fn(() => store.value),
    setItem: vi.fn((_: string, v: string) => { store.value = v }),
    removeItem: vi.fn(() => { store.value = null }),
  }
  vi.stubGlobal('localStorage', storage)
  return storage
}

function stubSystem(dark: boolean) {
  const listeners: (() => void)[] = []
  const query = {
    matches: dark,
    addEventListener: vi.fn((_: string, fn: () => void) => listeners.push(fn)),
    removeEventListener: vi.fn((_: string, fn: () => void) => listeners.splice(listeners.indexOf(fn), 1)),
  }
  vi.stubGlobal('matchMedia', vi.fn(() => query))
  return {
    change(next: boolean) {
      query.matches = next
      listeners.forEach((fn) => fn())
    },
    listeners,
  }
}

describe('ThemeSwitch', () => {
  beforeEach(() => {
    delete document.documentElement.dataset.theme
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    delete document.documentElement.dataset.theme
  })

  it('offers a compact button that cycles Light, Dark, System and a wide group of three icon buttons', () => {
    stubStorage('light')
    stubSystem(true)
    render(<ThemeSwitch />)
    expect(screen.getByRole('group', { name: 'Theme' })).toHaveClass('hidden', 'wide:flex')
    const toggle = screen.getByRole('button', { name: 'Theme: Light. Switch to Dark' })
    expect(toggle).toHaveClass('wide:hidden')
    fireEvent.click(toggle)
    expect(document.documentElement.dataset.theme).toBe('dark')
    fireEvent.click(screen.getByRole('button', { name: 'Theme: Dark. Switch to System' }))
    expect(screen.getByRole('button', { name: 'Theme: System. Switch to Light' })).toBeInTheDocument()
  })

  it('wide buttons are icons with a name and a tooltip, and the saved choice is pressed', () => {
    stubStorage('dark')
    stubSystem(false)
    render(<ThemeSwitch />)
    for (const name of ['Light', 'Dark', 'System']) {
      const button = screen.getByRole('button', { name })
      expect(button).toHaveAttribute('title', name)
      expect(button.querySelector('svg')).toBeInTheDocument()
      expect(button).not.toHaveTextContent(name)
      expect(button).toHaveAttribute('aria-pressed', String(name === 'Dark'))
    }
  })

  it('with nothing saved, System is pressed', () => {
    stubStorage(null)
    stubSystem(false)
    render(<ThemeSwitch />)
    expect(screen.getByRole('button', { name: 'System' })).toHaveAttribute('aria-pressed', 'true')
  })

  it('clicking Dark saves it; clicking System forgets it and applies the system theme', () => {
    const storage = stubStorage('light')
    stubSystem(true)
    render(<ThemeSwitch />)
    fireEvent.click(screen.getByRole('button', { name: 'Dark' }))
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(storage.setItem).toHaveBeenCalledWith(THEME_KEY, 'dark')
    fireEvent.click(screen.getByRole('button', { name: 'Light' }))
    expect(document.documentElement.dataset.theme).toBe('light')
    fireEvent.click(screen.getByRole('button', { name: 'System' }))
    expect(storage.removeItem).toHaveBeenCalledWith(THEME_KEY)
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(screen.getByRole('button', { name: 'System' })).toHaveAttribute('aria-pressed', 'true')
  })

  it('on System, an OS theme change applies at once; on Light it is ignored', () => {
    stubStorage(null)
    const system = stubSystem(false)
    render(<ThemeSwitch />)
    act(() => system.change(true))
    expect(document.documentElement.dataset.theme).toBe('dark')
    fireEvent.click(screen.getByRole('button', { name: 'Light' }))
    expect(system.listeners).toHaveLength(0)
    act(() => system.change(false))
    act(() => system.change(true))
    expect(document.documentElement.dataset.theme).toBe('light')
  })
})
