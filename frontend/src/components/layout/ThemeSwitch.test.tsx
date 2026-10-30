import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { ThemeSwitch } from './ThemeSwitch'
import { THEME_KEY } from '../../theme'

describe('ThemeSwitch', () => {
  beforeEach(() => {
    delete document.documentElement.dataset.theme
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    delete document.documentElement.dataset.theme
  })

  it('offers a compact theme toggle and a wide segmented control', () => {
    document.documentElement.dataset.theme = 'dark'
    render(<ThemeSwitch />)
    const toggle = screen.getByRole('button', { name: 'Switch to light theme' })
    expect(toggle).toHaveClass('xl:hidden')
    expect(screen.getByRole('group', { name: 'Theme' })).toHaveClass('hidden', 'xl:flex')
    fireEvent.click(toggle)
    expect(document.documentElement.dataset.theme).toBe('light')
    expect(screen.getByRole('button', { name: 'Switch to dark theme' })).toBeInTheDocument()
  })

  it('shows two buttons and marks the one matching document attribute as aria-pressed="true"', () => {
    document.documentElement.dataset.theme = 'light'
    render(<ThemeSwitch />)

    const group = screen.getByRole('group', { name: 'Theme' })
    expect(group).toBeInTheDocument()

    const lightButton = screen.getByRole('button', { name: 'Light' })
    const darkButton = screen.getByRole('button', { name: 'Dark' })

    expect(lightButton).toHaveAttribute('aria-pressed', 'true')
    expect(darkButton).toHaveAttribute('aria-pressed', 'false')
  })

  it('initializes to dark when document attribute is dark', () => {
    document.documentElement.dataset.theme = 'dark'
    render(<ThemeSwitch />)

    const lightButton = screen.getByRole('button', { name: 'Light' })
    const darkButton = screen.getByRole('button', { name: 'Dark' })

    expect(lightButton).toHaveAttribute('aria-pressed', 'false')
    expect(darkButton).toHaveAttribute('aria-pressed', 'true')
  })

  it('clicking Dark sets the attribute to dark, saves it, and flips pressed states; clicking Light flips back', () => {
    document.documentElement.dataset.theme = 'light'
    const setItem = vi.fn()
    vi.stubGlobal('localStorage', {
      getItem: vi.fn(),
      setItem,
    })

    render(<ThemeSwitch />)

    const lightButton = screen.getByRole('button', { name: 'Light' })
    const darkButton = screen.getByRole('button', { name: 'Dark' })

    // Click Dark
    fireEvent.click(darkButton)
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(setItem).toHaveBeenCalledWith(THEME_KEY, 'dark')
    expect(darkButton).toHaveAttribute('aria-pressed', 'true')
    expect(lightButton).toHaveAttribute('aria-pressed', 'false')

    // Click Light
    fireEvent.click(lightButton)
    expect(document.documentElement.dataset.theme).toBe('light')
    expect(setItem).toHaveBeenCalledWith(THEME_KEY, 'light')
    expect(lightButton).toHaveAttribute('aria-pressed', 'true')
    expect(darkButton).toHaveAttribute('aria-pressed', 'false')
  })
})
