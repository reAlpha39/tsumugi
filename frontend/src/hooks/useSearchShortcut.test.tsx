import { useRef } from 'react'
import { render, screen } from '@testing-library/react'
import { useSearchShortcut } from './useSearchShortcut'

function Search({ present = true }: { present?: boolean }) {
  const ref = useRef<HTMLInputElement>(null)
  useSearchShortcut(ref)
  return present ? <input ref={ref} aria-label="Search" /> : null
}

test('focuses the search and prevents the slash outside editable controls', () => {
  render(<Search />)
  const event = new KeyboardEvent('keydown', { key: '/', bubbles: true, cancelable: true })
  document.dispatchEvent(event)
  expect(screen.getByRole('textbox', { name: 'Search' })).toHaveFocus()
  expect(event.defaultPrevented).toBe(true)
})

test.each([
  ['input', () => document.body.appendChild(Object.assign(document.createElement('input'), { id: 'other' }))],
  ['textarea', () => document.body.appendChild(Object.assign(document.createElement('textarea'), { id: 'other' }))],
  ['select', () => document.body.appendChild(Object.assign(document.createElement('select'), { id: 'other' }))],
  ['contenteditable', () => {
    const node = document.createElement('div')
    node.setAttribute('contenteditable', 'true')
    node.id = 'other'
    document.body.appendChild(node)
  }],
])('does not intercept slash from an editable %s', (_kind, makeEditable) => {
  render(<Search />)
  makeEditable()
  const other = document.getElementById('other')!
  other.focus()
  const event = new KeyboardEvent('keydown', { key: '/', bubbles: true, cancelable: true })
  other.dispatchEvent(event)
  expect(screen.getByRole('textbox', { name: 'Search' })).not.toHaveFocus()
  expect(event.defaultPrevented).toBe(false)
  other.remove()
})

test.each([
  ['ctrlKey', { ctrlKey: true }],
  ['metaKey', { metaKey: true }],
  ['altKey', { altKey: true }],
  ['shiftKey', { shiftKey: true }],
] as const)('does not intercept slash with %s', (_modifier, modifier) => {
  render(<Search />)
  const event = new KeyboardEvent('keydown', { key: '/', bubbles: true, cancelable: true, ...modifier })
  document.dispatchEvent(event)
  expect(screen.getByRole('textbox', { name: 'Search' })).not.toHaveFocus()
  expect(event.defaultPrevented).toBe(false)
})

test('does nothing when the ref is missing', () => {
  render(<Search present={false} />)
  const event = new KeyboardEvent('keydown', { key: '/', bubbles: true, cancelable: true })
  document.dispatchEvent(event)
  expect(event.defaultPrevented).toBe(false)
})

test('keeps one listener across rerenders and removes it on unmount', () => {
  const remove = vi.spyOn(document, 'removeEventListener')
  const view = render(<Search />)
  const input = screen.getByRole('textbox', { name: 'Search' })
  const focus = vi.spyOn(input, 'focus')
  view.rerender(<Search />)
  document.dispatchEvent(new KeyboardEvent('keydown', { key: '/', bubbles: true, cancelable: true }))
  expect(focus).toHaveBeenCalledTimes(1)
  view.unmount()
  expect(remove).toHaveBeenCalledWith('keydown', expect.any(Function))
  remove.mockRestore()
})
