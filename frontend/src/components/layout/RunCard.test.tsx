import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import { RunCard } from './RunCard'

describe('RunCard', () => {
  it('renders nothing for idle state', () => {
    const { container } = render(
      <MemoryRouter>
        <RunCard slug="s" status={{ state: 'idle', stage: 'draft', processed: 0, total: 100 }} />
      </MemoryRouter>,
    )
    expect(container.firstChild).toBeNull()
  })

  it('renders nothing for unknown state', () => {
    const { container } = render(
      <MemoryRouter>
        <RunCard slug="s" status={{ state: 'unknown', stage: '', processed: 0, total: 0 }} />
      </MemoryRouter>,
    )
    expect(container.firstChild).toBeNull()
  })

  it('renders running state with details and link', () => {
    render(
      <MemoryRouter>
        <RunCard
          slug="s"
          status={{ state: 'running', stage: 'draft', processed: 1420, total: 3580 }}
        />
      </MemoryRouter>,
    )

    expect(screen.getByText('Running')).toBeInTheDocument()
    expect(screen.getByText('Draft')).toBeInTheDocument()
    expect(screen.getByText('1,420 of 3,580 lines')).toBeInTheDocument()

    const link = screen.getByRole('link')
    expect(link).toHaveAttribute('href', '/p/s/run')

    const progressbar = screen.getByRole('progressbar', { name: 'Run progress' })
    expect(progressbar).toHaveAttribute('aria-valuenow', '1420')
    expect(progressbar).toHaveAttribute('aria-valuemax', '3580')
    expect(progressbar).toHaveAttribute('aria-valuemin', '0')
  })

  it('renders paused state with Paused label', () => {
    render(
      <MemoryRouter>
        <RunCard
          slug="s"
          status={{ state: 'paused', stage: 'draft', processed: 100, total: 500 }}
        />
      </MemoryRouter>,
    )

    expect(screen.getByText('Paused')).toBeInTheDocument()
    expect(screen.getByText('Draft')).toBeInTheDocument()
    expect(screen.getByText('100 of 500 lines')).toBeInTheDocument()
  })

  it('renders Starting when total is 0', () => {
    render(
      <MemoryRouter>
        <RunCard
          slug="s"
          status={{ state: 'running', stage: 'draft', processed: 0, total: 0 }}
        />
      </MemoryRouter>,
    )

    expect(screen.getByText('Starting')).toBeInTheDocument()
    const progressbar = screen.getByRole('progressbar', { name: 'Run progress' })
    expect(progressbar).toHaveAttribute('aria-valuenow', '0')
    expect(progressbar).toHaveAttribute('aria-valuemax', '0')
  })

  it('renders Review stage with current counts', () => {
    render(
      <MemoryRouter>
        <RunCard
          slug="s"
          status={{ state: 'running', stage: 'Review', processed: 10, total: 50 }}
        />
      </MemoryRouter>,
    )

    expect(screen.getByText('Running')).toBeInTheDocument()
    expect(screen.getByText('Review')).toBeInTheDocument()
    expect(screen.getByText('10 of 50 lines')).toBeInTheDocument()
    const progressbar = screen.getByRole('progressbar', { name: 'Run progress' })
    expect(progressbar).toHaveAttribute('aria-valuenow', '10')
    expect(progressbar).toHaveAttribute('aria-valuemax', '50')
  })
})
