import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { project } from '../../test/factories'
import { NavRail } from './NavRail'

test('nav rail shows needs-you count and marks active item', () => {
  render(
    <MemoryRouter initialEntries={['/p/s/needs-you']}>
      <NavRail slug="s" project={project({ needs_you: 29 })} />
    </MemoryRouter>,
  )
  expect(screen.getByRole('link', { name: /needs you/i })).toHaveAttribute('aria-current', 'page')
  expect(screen.getByText('29')).toBeInTheDocument()
  expect(screen.queryByText(/spot-check/i)).toBeNull()
})
