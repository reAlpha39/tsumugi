import { render, screen } from '@testing-library/react'
import { SectionPage } from './SectionPage'

test('shows the title as a level-2 heading and the help', () => {
  render(
    <SectionPage title="My Section" help="Some helpful text">
      <div>Content</div>
    </SectionPage>,
  )
  expect(screen.getByRole('heading', { level: 2, name: 'My Section' })).toBeInTheDocument()
  expect(screen.getByText('Some helpful text')).toBeInTheDocument()
})

test('the children sit in getByRole("region", { name: <title> }) with the class overflow-y-auto', () => {
  render(
    <SectionPage title="Scrollable Section">
      <div>Child Content</div>
    </SectionPage>,
  )
  const region = screen.getByRole('region', { name: 'Scrollable Section' })
  expect(region).toBeInTheDocument()
  expect(region).toHaveClass('overflow-y-auto')
  expect(region).toHaveTextContent('Child Content')
})

test('scroll={false} has no region', () => {
  render(
    <SectionPage title="No Scroll Section" scroll={false}>
      <div>Bare Content</div>
    </SectionPage>,
  )
  expect(screen.queryByRole('region')).not.toBeInTheDocument()
  expect(screen.getByText('Bare Content')).toBeInTheDocument()
})

test('failed shows the alert Could not load the settings. and not the children', () => {
  render(
    <SectionPage title="Failed Section" failed>
      <div>Hidden Content</div>
    </SectionPage>,
  )
  expect(screen.getByRole('alert')).toHaveTextContent('Could not load the settings.')
  expect(screen.queryByText('Hidden Content')).not.toBeInTheDocument()
})

test('the actions stand beside the title, outside what scrolls', () => {
  render(
    <SectionPage title="With actions" actions={<button type="button">Add</button>}>
      <div>Content</div>
    </SectionPage>,
  )
  expect(screen.getByRole('button', { name: 'Add' }).closest('[role="region"]')).toBeNull()
})
