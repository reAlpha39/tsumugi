import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { installScopedSelectAll } from './scopedSelectAll'

function press(target: Element, init: KeyboardEventInit = { key: 'a', ctrlKey: true }) {
  const event = new KeyboardEvent('keydown', { bubbles: true, cancelable: true, ...init })
  target.dispatchEvent(event)
  return event
}

describe('installScopedSelectAll', () => {
  let remove: () => void
  beforeEach(() => {
    document.body.innerHTML = `
      <p id="outside">Nav text</p>
      <div data-select-scope id="card">
        <p id="card-text">Card text</p>
        <div role="region" tabindex="0" id="box"><span id="inner">Rendered prompt</span></div>
        <textarea id="editor">Template</textarea>
      </div>`
    remove = installScopedSelectAll(document)
  })
  afterEach(() => {
    remove()
    window.getSelection()?.removeAllRanges()
  })

  it('selects only the focused region on Ctrl+A', () => {
    const box = document.getElementById('box')!
    box.focus()
    const event = press(box)
    expect(event.defaultPrevented).toBe(true)
    expect(window.getSelection()?.toString()).toBe('Rendered prompt')
  })

  it('takes Cmd+A on a Mac too', () => {
    const box = document.getElementById('box')!
    box.focus()
    expect(press(box, { key: 'a', metaKey: true }).defaultPrevented).toBe(true)
  })

  it('uses the scope holding the caret when nothing is focused', () => {
    window.getSelection()?.collapse(document.getElementById('card-text')!.firstChild, 2)
    const event = press(document.body)
    expect(event.defaultPrevented).toBe(true)
    expect(window.getSelection()?.toString()).toContain('Card text')
    expect(window.getSelection()?.toString()).not.toContain('Nav text')
  })

  it('leaves a text box to the browser', () => {
    const editor = document.getElementById('editor')!
    editor.focus()
    expect(press(editor).defaultPrevented).toBe(false)
  })

  it('leaves the page to the browser outside any scope', () => {
    window.getSelection()?.collapse(document.getElementById('outside')!.firstChild, 1)
    expect(press(document.body).defaultPrevented).toBe(false)
  })

  it('ignores other keys and Ctrl+Shift+A', () => {
    const box = document.getElementById('box')!
    box.focus()
    expect(press(box, { key: 'c', ctrlKey: true }).defaultPrevented).toBe(false)
    expect(press(box, { key: 'A', ctrlKey: true, shiftKey: true }).defaultPrevented).toBe(false)
  })
})
