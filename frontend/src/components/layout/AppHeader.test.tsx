import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { AppHeader } from './AppHeader'

test('the wordmark links home and the theme switch is present', () => {
  render(<MemoryRouter><AppHeader /></MemoryRouter>)
  expect(screen.getByRole('link', { name: 'Tsumugi 紡ぎ' })).toHaveAttribute('href', '/')
  expect(screen.getByRole('button', { name: /^Theme:/ })).toBeInTheDocument()
})
