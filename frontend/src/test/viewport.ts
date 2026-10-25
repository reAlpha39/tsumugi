import { vi } from 'vitest'

export const TEST_RECT = {
  x: 0,
  y: 0,
  top: 0,
  left: 0,
  width: 1000,
  height: 800,
  right: 1000,
  bottom: 800,
  toJSON: () => ({}),
} as DOMRect

export function mockViewport(width = 1000, height = 800, rowHeight = 64) {
  const rect = { ...TEST_RECT, width, height, right: width, bottom: height }
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue(rect)
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(width)
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(height)
  vi.spyOn(HTMLElement.prototype, 'offsetHeight', 'get').mockReturnValue(rowHeight)
}
