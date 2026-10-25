import { createRef } from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import { ScrollRegion } from './ScrollRegion'

describe('ScrollRegion', () => {
  test('getByRole("region", { name: "Live log" }) is found, has tabindex="0" and the classes overflow-y-auto, min-h-0, scroll-thin', () => {
    render(
      <ScrollRegion label="Live log">
        <p>Log line 1</p>
      </ScrollRegion>,
    )
    const region = screen.getByRole('region', { name: 'Live log' })
    expect(region).toBeInTheDocument()
    expect(region).toHaveAttribute('tabindex', '0')
    expect(region).toHaveClass('overflow-y-auto')
    expect(region).toHaveClass('min-h-0')
    expect(region).toHaveClass('scroll-thin')
  })

  test('fireEvent.scroll calls onScroll once', () => {
    const handleScroll = vi.fn()
    render(
      <ScrollRegion label="Live log" onScroll={handleScroll}>
        <p>Log line 1</p>
      </ScrollRegion>,
    )
    const region = screen.getByRole('region', { name: 'Live log' })
    fireEvent.scroll(region)
    expect(handleScroll).toHaveBeenCalledTimes(1)
  })

  test('innerRef as an object ref ends up pointing at the element', () => {
    const ref = createRef<HTMLDivElement>()
    render(
      <ScrollRegion label="Live log" innerRef={ref}>
        <p>Log line 1</p>
      </ScrollRegion>,
    )
    const region = screen.getByRole('region', { name: 'Live log' })
    expect(ref.current).toBe(region)
  })

  test('innerRef as a callback ref is called with the element', () => {
    const callbackRef = vi.fn()
    render(
      <ScrollRegion label="Live log" innerRef={callbackRef}>
        <p>Log line 1</p>
      </ScrollRegion>,
    )
    const region = screen.getByRole('region', { name: 'Live log' })
    expect(callbackRef).toHaveBeenCalledWith(region)
  })
})
