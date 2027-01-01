import { act, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation } from 'react-router'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import { project } from '../../test/factories'
import { NAV_COLLAPSED_KEY, NavRail } from './NavRail'

const WAITS = { glossary: 4, characters: 2, style_guide: 0, audit: 7 }

function Address() {
  const { pathname, search } = useLocation()
  return <output data-testid="address">{pathname + search}</output>
}

const show = (path = '/p/s/reference', waiting = WAITS) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <NavRail slug="s" project={{ ...project(), reference_waiting: waiting }} />
      <button type="button">Elsewhere</button>
      <Address />
    </MemoryRouter>,
  )

const address = () => screen.getByTestId('address').textContent
const menu = () => screen.queryByRole('group', { name: 'Reference' })
// The menu lists Reference too, so the icon is the first of the two.
const icon = () => screen.getAllByRole('link', { name: /^Reference/ })[0]
const box = () => icon().parentElement!
const inMenu = (name: RegExp) => within(menu()!).getByRole('link', { name })
const elsewhere = () => screen.getByRole('button', { name: 'Elsewhere' })
const focus = (element: HTMLElement) => act(() => element.focus())
const wait = (ms: number) => act(() => { vi.advanceTimersByTime(ms) })

const hover = () => fireEvent.pointerEnter(box(), { pointerType: 'mouse' })
const leave = () => fireEvent.pointerLeave(box(), { pointerType: 'mouse' })

// A real tap also enters and leaves.
function tap(element: HTMLElement) {
  const finger = { pointerType: 'touch' }
  fireEvent.pointerEnter(element, finger)
  fireEvent.pointerDown(element, finger)
  fireEvent.pointerUp(element, finger)
  fireEvent.pointerLeave(element, finger)
  fireEvent.click(element)
}

describe('IconMenu', () => {
  beforeEach(() => {
    localStorage.clear()
    localStorage.setItem(NAV_COLLAPSED_KEY, 'true')
    vi.spyOn(api, 'getLatestJob').mockRejectedValue(new api.ApiError(404, null))
    vi.useFakeTimers()
  })
  afterEach(() => { vi.useRealTimers() })

  test('a mouse opens it by hovering and it closes 200 ms after the pointer has left', () => {
    show()
    hover()
    expect(within(menu()!).getAllByRole('link').map((a) => a.textContent)).toEqual(['Reference', 'Glossary4', 'Characters2', 'Style guide', 'Audit7', 'Routes'])
    leave()
    wait(199)
    expect(menu()).not.toBeNull()
    wait(1)
    expect(menu()).toBeNull()
  })

  test('a pointer that is gone before the menu has rendered still closes it', () => {
    show()
    act(() => { hover(); leave() })
    wait(200)
    expect(menu()).toBeNull()
  })

  test('the pointer coming back within 200 ms keeps it open', () => {
    show()
    hover()
    leave()
    wait(100)
    hover()
    wait(1000)
    expect(menu()).not.toBeNull()
  })

  test('the first tap opens it and stays on the page, the second goes to Reference', () => {
    show('/p/s/lines')
    tap(icon())
    wait(1000)
    expect(menu()).not.toBeNull() // the finger has left, and that closes nothing
    expect(address()).toBe('/p/s/lines')
    tap(icon())
    expect(address()).toBe('/p/s/reference')
    expect(menu()).toBeNull()
  })

  test('a key press after a tap that never clicked is not taken for a tap', () => {
    show('/p/s/lines')
    fireEvent.pointerDown(icon(), { pointerType: 'touch' }) // the finger then scrolled
    fireEvent.keyDown(icon(), { key: 'Enter' })
    fireEvent.click(icon())
    expect(address()).toBe('/p/s/reference')
  })

  test('a mouse click on the icon goes to Reference and closes', () => {
    show('/p/s/lines')
    hover()
    expect(menu()).not.toBeNull()
    fireEvent.pointerDown(icon(), { pointerType: 'mouse' })
    fireEvent.click(icon())
    expect(address()).toBe('/p/s/reference')
    expect(menu()).toBeNull()
  })

  test('a click on a page goes there and closes', () => {
    show('/p/s/lines')
    hover()
    fireEvent.click(inMenu(/^Audit/))
    expect(address()).toBe('/p/s/reference?tab=audit')
    expect(menu()).toBeNull()
  })

  test('a tap outside closes it, a tap inside does not', () => {
    show()
    tap(icon())
    fireEvent.pointerDown(inMenu(/^Glossary/), { pointerType: 'touch' })
    expect(menu()).not.toBeNull()
    fireEvent.pointerDown(elsewhere(), { pointerType: 'touch' })
    expect(menu()).toBeNull()
  })

  test('opened by hovering, Esc closes it and the focus stays where it was', () => {
    show()
    focus(elsewhere())
    hover()
    expect(menu()).not.toBeNull()
    fireEvent.keyDown(elsewhere(), { key: 'Escape' })
    expect(menu()).toBeNull()
    expect(elsewhere()).toHaveFocus()
  })

  test('the right arrow key opens it with the focus on its first link', () => {
    show()
    focus(icon())
    fireEvent.keyDown(icon(), { key: 'ArrowRight' })
    expect(within(menu()!).getAllByRole('link')[0]).toHaveFocus()
  })

  test('the right arrow key moves into a menu that hovering has opened', () => {
    show()
    hover()
    focus(icon())
    fireEvent.keyDown(icon(), { key: 'ArrowRight' })
    expect(within(menu()!).getAllByRole('link')[0]).toHaveFocus()
  })

  test('the right arrow key with Alt is left to the browser', () => {
    show()
    fireEvent.keyDown(icon(), { key: 'ArrowRight', altKey: true })
    expect(menu()).toBeNull()
  })

  test('Enter on a page in the menu goes there and closes with the focus on the icon', async () => {
    vi.useRealTimers() // user-event waits on a timer that vitest's fake ones never run
    show('/p/s/lines')
    focus(icon())
    fireEvent.keyDown(icon(), { key: 'ArrowRight' })
    focus(inMenu(/^Glossary/))
    await userEvent.setup({ delay: null }).keyboard('{Enter}')
    expect(address()).toBe('/p/s/reference?tab=glossary')
    expect(menu()).toBeNull()
    expect(icon()).toHaveFocus()
  })

  test('the mouse crossing a menu opened by key closes it with the focus on the icon', () => {
    show()
    focus(icon())
    fireEvent.keyDown(icon(), { key: 'ArrowRight' })
    hover()
    leave()
    wait(200)
    expect(menu()).toBeNull()
    expect(icon()).toHaveFocus()
  })

  test('Esc closes it with the focus back on the icon, and the key does not reach window', () => {
    const heard = vi.fn()
    window.addEventListener('keydown', heard)
    try {
      show()
      focus(icon())
      fireEvent.keyDown(icon(), { key: 'ArrowRight' })
      heard.mockClear()
      fireEvent.keyDown(inMenu(/^Reference/), { key: 'Escape' })
      expect(menu()).toBeNull()
      expect(icon()).toHaveFocus()
      expect(heard).not.toHaveBeenCalled()
      fireEvent.keyDown(icon(), { key: 'Escape' }) // closed, it takes no more keys
      expect(heard).toHaveBeenCalledOnce()
    } finally {
      window.removeEventListener('keydown', heard)
    }
  })

  test('the focus moving past its end closes it', () => {
    show()
    focus(icon())
    fireEvent.keyDown(icon(), { key: 'ArrowRight' })
    focus(inMenu(/^Routes/))
    expect(menu()).not.toBeNull()
    focus(screen.getByRole('link', { name: 'Scripts' }))
    expect(menu()).toBeNull()
  })

  test('a scroll of the list closes it, a scroll elsewhere does not', () => {
    show()
    hover()
    fireEvent.scroll(elsewhere())
    expect(menu()).not.toBeNull()
    fireEvent.scroll(box().parentElement!)
    expect(menu()).toBeNull()
  })

  test('a resize closes it', () => {
    show()
    hover()
    expect(menu()).not.toBeNull()
    fireEvent(window, new Event('resize'))
    expect(menu()).toBeNull()
  })

  test('aria-expanded follows it', () => {
    show()
    expect(icon()).toHaveAttribute('aria-expanded', 'false')
    hover()
    expect(icon()).toHaveAttribute('aria-expanded', 'true')
    leave()
    wait(200)
    expect(icon()).toHaveAttribute('aria-expanded', 'false')
  })

  test.each([
    ['/p/s/reference', 'Reference', 'page'],
    ['/p/s/reference?tab=audit', 'Audit7', 'true'],
  ])('at %s the menu marks only %s', (path, label, onIcon) => {
    show(path)
    hover()
    const marked = within(menu()!).getAllByRole('link').filter((a) => a.hasAttribute('aria-current'))
    expect(marked.map((a) => [a.textContent, a.getAttribute('aria-current')])).toEqual([[label, 'page']])
    expect(icon()).toHaveAttribute('aria-current', onIcon)
  })

  test('a sum of 1,026 shows 99+ on the icon and the name holds 1026', () => {
    show('/p/s/lines', { glossary: 1000, characters: 26, style_guide: 0, audit: 0 })
    expect(within(icon()).getByText('99+')).toHaveAttribute('aria-hidden', 'true')
    expect(icon()).toHaveAccessibleName(/^Reference\s*1026$/)
  })

  test('the icon has no tooltip to lie over the menu', () => {
    show()
    expect(icon()).not.toHaveAttribute('title')
  })

  test('unmounted while open, it leaves no listener and no timer', () => {
    const added = vi.spyOn(document, 'addEventListener')
    const removed = vi.spyOn(document, 'removeEventListener')
    const cleared = vi.spyOn(window, 'clearTimeout')
    const { unmount } = show()
    added.mockClear()
    hover()
    const listeners = added.mock.calls.filter(([type]) => ['keydown', 'pointerdown', 'scroll'].includes(type))
    expect(listeners).toHaveLength(3)
    leave()
    cleared.mockClear()
    unmount()
    for (const [type, listener] of listeners) expect(removed).toHaveBeenCalledWith(type, listener, true)
    expect(cleared).toHaveBeenCalled()
  })
})
