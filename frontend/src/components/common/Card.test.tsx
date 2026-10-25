import { render, screen } from '@testing-library/react'
import { Card } from './Card'

describe('Card', () => {
  test('renders its children in a div by default', () => {
    render(<Card>Hello Card</Card>)
    const el = screen.getByText('Hello Card')
    expect(el.tagName).toBe('DIV')
  })

  test('as="section" renders a section', () => {
    render(<Card as="section">Section Content</Card>)
    const el = screen.getByText('Section Content')
    expect(el.tagName).toBe('SECTION')
  })

  test('the classes rounded-card, border-rule and bg-surface are present and a className is added to them', () => {
    render(<Card className="custom-class">Card Content</Card>)
    const el = screen.getByText('Card Content')
    expect(el).toHaveClass('rounded-card')
    expect(el).toHaveClass('border')
    expect(el).toHaveClass('border-rule')
    expect(el).toHaveClass('bg-surface')
    expect(el).toHaveClass('custom-class')
  })

  test('aria-label reaches the element (found with getByLabelText)', () => {
    render(<Card aria-label="Settings panel">Inner</Card>)
    expect(screen.getByLabelText('Settings panel')).toBeInTheDocument()
  })
})
