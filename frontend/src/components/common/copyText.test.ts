import { afterEach, describe, expect, it, vi } from 'vitest'
import { copyText } from './copyText'

describe('copyText', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    delete (document as unknown as { execCommand?: unknown }).execCommand
  })

  it('uses navigator.clipboard.writeText when present: resolves true, called with the text, execCommand not called', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal('navigator', { clipboard: { writeText } })
    const execCommand = vi.fn().mockReturnValue(true)
    document.execCommand = execCommand

    const result = await copyText('sample text')

    expect(result).toBe(true)
    expect(writeText).toHaveBeenCalledWith('sample text')
    expect(execCommand).not.toHaveBeenCalled()
  })

  it('no clipboard API (LAN http): falls back to execCommand', async () => {
    vi.stubGlobal('navigator', {})
    let activeTagInsideExec: string | undefined
    let activeValInsideExec: string | undefined
    const execCommand = vi.fn().mockImplementation(() => {
      activeTagInsideExec = document.activeElement?.tagName
      activeValInsideExec = (document.activeElement as HTMLTextAreaElement)?.value
      return true
    })
    document.execCommand = execCommand

    const result = await copyText('lan text')

    expect(result).toBe(true)
    expect(execCommand).toHaveBeenCalledWith('copy')
    expect(activeTagInsideExec).toBe('TEXTAREA')
    expect(activeValInsideExec).toBe('lan text')
    expect(document.querySelector('textarea')).toBeNull()
  })

  it('writeText rejects (permission refused): falls back and resolves true', async () => {
    const writeText = vi.fn().mockRejectedValue(new Error('Permission denied'))
    vi.stubGlobal('navigator', { clipboard: { writeText } })
    const execCommand = vi.fn().mockReturnValue(true)
    document.execCommand = execCommand

    const result = await copyText('fallback text')

    expect(result).toBe(true)
    expect(writeText).toHaveBeenCalledWith('fallback text')
    expect(execCommand).toHaveBeenCalledWith('copy')
    expect(document.querySelector('textarea')).toBeNull()
  })

  it('execCommand failure paths: execCommand returns false, throws or is missing; in all three no textarea is left', async () => {
    vi.stubGlobal('navigator', {})

    // 1. execCommand returns false
    document.execCommand = vi.fn().mockReturnValue(false)
    const r1 = await copyText('fail text')
    expect(r1).toBe(false)
    expect(document.querySelector('textarea')).toBeNull()

    // 2. execCommand throws
    document.execCommand = vi.fn().mockImplementation(() => {
      throw new Error('execCommand failure')
    })
    const r2 = await copyText('throw text')
    expect(r2).toBe(false)
    expect(document.querySelector('textarea')).toBeNull()

    // 3. document.execCommand missing
    delete (document as unknown as { execCommand?: unknown }).execCommand
    const r3 = await copyText('missing text')
    expect(r3).toBe(false)
    expect(document.querySelector('textarea')).toBeNull()
  })

  it('focus: a button focused before the call has focus again after it', async () => {
    vi.stubGlobal('navigator', {})
    document.execCommand = vi.fn().mockReturnValue(true)

    const btn = document.createElement('button')
    document.body.appendChild(btn)
    btn.focus()
    expect(document.activeElement).toBe(btn)

    const result = await copyText('keep focus')
    expect(result).toBe(true)
    expect(document.activeElement).toBe(btn)

    btn.remove()
  })
})
