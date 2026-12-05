import { render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { GuideText } from './GuideText'

afterEach(() => {
  vi.restoreAllMocks()
  Reflect.deleteProperty(window, 'matchMedia')
})

test('shows each block as its own paragraph and keeps line breaks', () => {
  const { container } = render(<GuideText text={'One\nstill one\n\nTwo'} highlight={[]} />)
  const paragraphs = container.querySelectorAll('p')
  expect(paragraphs).toHaveLength(2)
  expect(paragraphs[0].textContent).toBe('One\nstill one')
  expect(paragraphs[0]).toHaveClass('whitespace-pre-wrap')
})

test('an empty guide reads No style guide yet', () => {
  render(<GuideText text={' \n\n '} highlight={[]} />)
  expect(screen.getByText('No style guide yet')).toHaveClass('text-muted')
})

test('highlights only the last line equal to a rule', () => {
  const scroll = vi.fn()
  Element.prototype.scrollIntoView = scroll
  const { container } = render(<GuideText text={'- Keep honorifics\n- Other\n\n- Keep honorifics '} highlight={['- Keep honorifics']} />)
  const marked = container.querySelectorAll('.ref-arrived')
  expect(marked).toHaveLength(1)
  expect(marked[0].textContent).toBe('- Keep honorifics')
  expect(container.querySelectorAll('p')[1]).toContainElement(marked[0] as HTMLElement)
  expect(scroll).toHaveBeenCalledWith({ block: 'center', behavior: 'smooth' })
})

test('scrolls without motion under reduced motion', () => {
  const scroll = vi.fn()
  Element.prototype.scrollIntoView = scroll
  window.matchMedia = vi.fn().mockReturnValue({ matches: true })
  render(<GuideText text="- A" highlight={['- A']} />)
  expect(scroll).toHaveBeenCalledWith({ block: 'center', behavior: 'auto' })
})
