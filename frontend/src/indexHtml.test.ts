import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { THEME_KEY } from './theme'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const indexPath = path.resolve(__dirname, '../index.html')

describe('index.html inline theme script', () => {
  const html = fs.readFileSync(indexPath, 'utf-8')

  beforeEach(() => {
    delete document.documentElement.dataset.theme
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    delete document.documentElement.dataset.theme
  })

  it('has an inline script before module script containing THEME_KEY without import or arrow functions', () => {
    const parser = new DOMParser()
    const doc = parser.parseFromString(html, 'text/html')
    const scripts = Array.from(doc.querySelectorAll('script'))

    const inlineScript = scripts.find((s) => !s.hasAttribute('src'))
    expect(inlineScript, 'inline script must exist').toBeDefined()

    const moduleScriptIndex = scripts.findIndex((s) => s.getAttribute('type') === 'module')
    const inlineScriptIndex = scripts.indexOf(inlineScript!)
    expect(inlineScriptIndex).toBeLessThan(moduleScriptIndex)

    const text = inlineScript!.textContent || ''
    expect(text).toContain(THEME_KEY)
    expect(text).not.toMatch(/\bimport\b/)
    expect(text).not.toMatch(/=>/)
  })

  function getInlineScriptText(): string {
    const parser = new DOMParser()
    const doc = parser.parseFromString(html, 'text/html')
    const inlineScript = Array.from(doc.querySelectorAll('script')).find((s) => !s.hasAttribute('src'))
    return inlineScript?.textContent || ''
  }

  it("sets document.documentElement.dataset.theme to 'dark' for saved dark", () => {
    vi.stubGlobal('localStorage', {
      getItem: vi.fn((key: string) => (key === THEME_KEY ? 'dark' : null)),
      setItem: vi.fn(),
    })
    const text = getInlineScriptText()
    new Function(text)()
    expect(document.documentElement.dataset.theme).toBe('dark')
  })

  it('sets dataset.theme to dark for saved junk value with system dark', () => {
    vi.stubGlobal('localStorage', {
      getItem: vi.fn(() => 'junk'),
      setItem: vi.fn(),
    })
    vi.stubGlobal('matchMedia', vi.fn().mockImplementation((query: string) => ({
      matches: query === '(prefers-color-scheme: dark)',
    })))
    const text = getInlineScriptText()
    new Function(text)()
    expect(document.documentElement.dataset.theme).toBe('dark')
  })

  it('sets dataset.theme to dark when getItem throws with system dark', () => {
    vi.stubGlobal('localStorage', {
      getItem: vi.fn(() => {
        throw new Error('Storage disabled')
      }),
      setItem: vi.fn(),
    })
    vi.stubGlobal('matchMedia', vi.fn().mockImplementation((query: string) => ({
      matches: query === '(prefers-color-scheme: dark)',
    })))
    const text = getInlineScriptText()
    new Function(text)()
    expect(document.documentElement.dataset.theme).toBe('dark')
  })

  it('sets dataset.theme to light when matchMedia is missing', () => {
    vi.stubGlobal('localStorage', {
      getItem: vi.fn(() => null),
      setItem: vi.fn(),
    })
    vi.stubGlobal('matchMedia', undefined)
    const text = getInlineScriptText()
    new Function(text)()
    expect(document.documentElement.dataset.theme).toBe('light')
  })
})
