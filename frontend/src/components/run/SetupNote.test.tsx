import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import { SetupNote } from './SetupNote'

describe('SetupNote', () => {
  it('shows nothing for zero pending, singular and plural text, and a link to Setup', () => {
    // Zero pending: nothing rendered
    const { container, rerender } = render(
      <MemoryRouter>
        <SetupNote slug="dc5" pending={0} />
      </MemoryRouter>,
    )
    expect(container.firstChild).toBeNull()
    expect(screen.queryByText(/Reference not reviewed yet/i)).toBeNull()

    // Negative pending: nothing rendered
    rerender(
      <MemoryRouter>
        <SetupNote slug="dc5" pending={-1} />
      </MemoryRouter>,
    )
    expect(container.firstChild).toBeNull()

    // 1 pending: singular "1 proposal"
    rerender(
      <MemoryRouter>
        <SetupNote slug="dc5" pending={1} />
      </MemoryRouter>,
    )
    expect(
      screen.getByText('Reference not reviewed yet: 1 proposal waiting'),
    ).toBeInTheDocument()
    const link1 = screen.getByRole('link', { name: 'Review in Reference' })
    expect(link1).toHaveAttribute('href', '/p/dc5/reference')

    // 3 pending: plural "3 proposals"
    rerender(
      <MemoryRouter>
        <SetupNote slug="dc5" pending={3} />
      </MemoryRouter>,
    )
    expect(
      screen.getByText('Reference not reviewed yet: 3 proposals waiting'),
    ).toBeInTheDocument()
    const link3 = screen.getByRole('link', { name: 'Review in Reference' })
    expect(link3).toHaveAttribute('href', '/p/dc5/reference')
  })

  it('is a plain note, not a live region', () => {
    render(
      <MemoryRouter>
        <SetupNote slug="dc5" pending={2} />
      </MemoryRouter>,
    )

    expect(screen.getByText('Reference not reviewed yet: 2 proposals waiting')).toBeInTheDocument()
    expect(screen.queryByRole('status')).toBeNull()
  })
})

describe('SetupNote on a phone', () => {
  it('on a phone the Reference note stacks its link under the text', () => {
    render(
      <MemoryRouter>
        <SetupNote slug="dc5" pending={2} />
      </MemoryRouter>,
    )
    const note = screen.getByText(/Reference not reviewed yet/).parentElement
    expect(note).toHaveClass('max-[720px]:flex-col', 'max-[720px]:items-start', 'gap-1')
  })
})
