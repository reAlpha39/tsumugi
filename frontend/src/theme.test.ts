import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { getInitialTheme, getThemeChoice, applyTheme, watchSystemTheme, THEME_KEY } from './theme'

describe('theme', () => {
  beforeEach(() => {
    delete document.documentElement.dataset.theme
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    delete document.documentElement.dataset.theme
  })

  describe('getInitialTheme', () => {
    it("returns saved 'dark' and saved 'light'", () => {
      vi.stubGlobal('localStorage', {
        getItem: vi.fn((key: string) => (key === THEME_KEY ? 'dark' : null)),
        setItem: vi.fn(),
      })
      expect(getInitialTheme()).toBe('dark')

      vi.stubGlobal('localStorage', {
        getItem: vi.fn((key: string) => (key === THEME_KEY ? 'light' : null)),
        setItem: vi.fn(),
      })
      expect(getInitialTheme()).toBe('light')
    })

    it("ignores a saved 'purple' and falls back to system or light", () => {
      vi.stubGlobal('localStorage', {
        getItem: vi.fn(() => 'purple'),
        setItem: vi.fn(),
      })
      vi.stubGlobal('matchMedia', vi.fn().mockImplementation((query: string) => ({
        matches: query === '(prefers-color-scheme: dark)',
      })))

      expect(getInitialTheme()).toBe('dark')
    })

    it('with nothing saved follows matchMedia dark and light', () => {
      vi.stubGlobal('localStorage', {
        getItem: vi.fn(() => null),
        setItem: vi.fn(),
      })

      vi.stubGlobal('matchMedia', vi.fn().mockImplementation((query: string) => ({
        matches: query === '(prefers-color-scheme: dark)',
      })))
      expect(getInitialTheme()).toBe('dark')

      vi.stubGlobal('matchMedia', vi.fn().mockImplementation(() => ({
        matches: false,
      })))
      expect(getInitialTheme()).toBe('light')
    })

    it('falls back to the system value when localStorage.getItem throws', () => {
      vi.stubGlobal('localStorage', {
        getItem: vi.fn(() => {
          throw new Error('Storage access blocked')
        }),
        setItem: vi.fn(),
      })
      vi.stubGlobal('matchMedia', vi.fn().mockImplementation((query: string) => ({
        matches: query === '(prefers-color-scheme: dark)',
      })))

      expect(getInitialTheme()).toBe('dark')
    })

    it("returns 'light' when window.matchMedia is undefined", () => {
      vi.stubGlobal('localStorage', {
        getItem: vi.fn(() => null),
        setItem: vi.fn(),
      })
      vi.stubGlobal('matchMedia', undefined)

      expect(getInitialTheme()).toBe('light')
    })
  })

  describe('applyTheme', () => {
    it("sets document.documentElement.dataset.theme to 'dark' and writes gt-theme", () => {
      const setItem = vi.fn()
      vi.stubGlobal('localStorage', {
        getItem: vi.fn(),
        setItem,
      })

      applyTheme('dark')
      expect(document.documentElement.dataset.theme).toBe('dark')
      expect(setItem).toHaveBeenCalledWith(THEME_KEY, 'dark')
    })

    it('with setItem throwing it still sets the attribute and does not throw', () => {
      vi.stubGlobal('localStorage', {
        getItem: vi.fn(),
        setItem: vi.fn(() => {
          throw new Error('Quota exceeded')
        }),
      })

      expect(() => applyTheme('light')).not.toThrow()
      expect(document.documentElement.dataset.theme).toBe('light')
    })
  })

  describe('system choice', () => {
    it("getThemeChoice is 'system' with nothing saved and the saved value otherwise", () => {
      vi.stubGlobal('localStorage', { getItem: vi.fn(() => null), setItem: vi.fn(), removeItem: vi.fn() })
      expect(getThemeChoice()).toBe('system')
      vi.stubGlobal('localStorage', { getItem: vi.fn(() => 'dark'), setItem: vi.fn(), removeItem: vi.fn() })
      expect(getThemeChoice()).toBe('dark')
    })

    it("applyTheme('system') forgets the saved theme and applies the system one", () => {
      const removeItem = vi.fn()
      const setItem = vi.fn()
      vi.stubGlobal('localStorage', { getItem: vi.fn(), setItem, removeItem })
      vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: true })))
      applyTheme('system')
      expect(document.documentElement.dataset.theme).toBe('dark')
      expect(removeItem).toHaveBeenCalledWith(THEME_KEY)
      expect(setItem).not.toHaveBeenCalled()
    })

    it('watchSystemTheme calls back on an OS change and stops after cleanup', () => {
      const listeners: (() => void)[] = []
      const query = {
        matches: false,
        addEventListener: vi.fn((_: string, fn: () => void) => listeners.push(fn)),
        removeEventListener: vi.fn((_: string, fn: () => void) => listeners.splice(listeners.indexOf(fn), 1)),
      }
      vi.stubGlobal('matchMedia', vi.fn(() => query))
      const onChange = vi.fn()
      const stop = watchSystemTheme(onChange)
      listeners.forEach((fn) => fn())
      expect(onChange).toHaveBeenCalledTimes(1)
      stop()
      expect(listeners).toHaveLength(0)
    })

    it('watchSystemTheme is a no-op without matchMedia', () => {
      vi.stubGlobal('matchMedia', undefined)
      expect(() => watchSystemTheme(vi.fn())()).not.toThrow()
    })
  })
})
