import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { SideCard } from './SideCard'

describe('SideCard', () => {
  it('is a region named by its title alone, with the aside beside it', () => {
    render(<SideCard title="Last run" aside={<span>Done</span>} />)
    const card = screen.getByRole('region', { name: 'Last run' })
    expect(within(card).getByText('Done')).toBeInTheDocument()
    expect(within(card).getByRole('heading', { name: 'Last run' })).toBeInTheDocument()
  })

  it('lists the rows and gives a value its tone', () => {
    const { container } = render(
      <SideCard title="Waiting" empty="Nothing here." rows={[['Triage', '12', 'font-semibold'], ['Patch', 'Not built']]} />,
    )
    expect(container.querySelector('dl')).toBeInTheDocument()
    expect(screen.getAllByRole('term').map((el) => el.textContent)).toEqual(['Triage', 'Patch'])
    expect(screen.getByText('12').closest('dd')).toHaveClass('font-semibold')
    expect(screen.getByText('Not built').closest('dd')).not.toHaveClass('font-semibold')
    expect(screen.queryByText('Nothing here.')).not.toBeInTheDocument()
  })

  it('shows late bars while the rows are not read', () => {
    const { container } = render(<SideCard title="Waiting" empty="Nothing here." rows={null} />)
    expect(container.querySelector('.shown-late')).toBeInTheDocument()
    expect(container.querySelector('dl')).not.toBeInTheDocument()
    expect(screen.queryByText('Nothing here.')).not.toBeInTheDocument()
  })

  it('says it is empty when there are no rows', () => {
    const { container } = render(<SideCard title="Waiting" empty="Nothing here." rows={[]} />)
    expect(screen.getByText('Nothing here.')).toBeInTheDocument()
    expect(container.querySelector('dl, .shown-late')).not.toBeInTheDocument()
  })

  it('drops equal rows when a later read no longer has them', () => {
    const { rerender } = render(<SideCard title="Waiting" rows={[['Lines', '3'], ['Lines', '3']]} />)
    expect(screen.getAllByText('Lines')).toHaveLength(2)
    expect(screen.getAllByText('3')).toHaveLength(2)
    rerender(<SideCard title="Waiting" rows={[['Triage', '1'], ['Lines', '3'], ['Lines', '3']]} />)
    rerender(<SideCard title="Waiting" rows={[['Triage', '1']]} />)
    expect(screen.getAllByRole('term').map((el) => el.textContent)).toEqual(['Triage'])
  })

  it('puts the children under the rows in a scrolling region named like the card', () => {
    render(
      <SideCard title="Usage" rows={[['Runs', '4']]}>
        <p>First entry</p>
      </SideCard>,
    )
    const [card, list] = screen.getAllByRole('region', { name: 'Usage' })
    expect(card).toContainElement(list)
    expect(card).toHaveClass('flex-1')
    expect(list).toHaveAttribute('tabindex', '0')
    expect(within(list).getByText('First entry')).toBeInTheDocument()
    expect(within(list).queryByText('Runs')).not.toBeInTheDocument()
    expect(within(card).getByText('Runs')).toBeInTheDocument()
  })

  it('takes another height for a card with a list, in place of the usual one', () => {
    render(
      <>
        <SideCard title="Usage">
          <p>First entry</p>
        </SideCard>
        <SideCard title="Missing" heightClass="min-h-[150px]">
          <p>Second entry</p>
        </SideCard>
      </>,
    )
    const [usage] = screen.getAllByRole('region', { name: 'Usage' })
    const [missing] = screen.getAllByRole('region', { name: 'Missing' })
    expect(usage).toHaveClass('min-h-[260px]')
    expect(missing).toHaveClass('flex-1', 'min-h-[150px]')
    expect(missing).not.toHaveClass('min-h-[260px]')
  })

  it('shows only the title and the list when it has children and no rows', () => {
    const { container } = render(
      <SideCard title="Usage" empty="Nothing here.">
        <p>First entry</p>
      </SideCard>,
    )
    expect(screen.getByText('First entry')).toBeInTheDocument()
    expect(container.querySelector('dl, .shown-late')).not.toBeInTheDocument()
    expect(screen.queryByText('Nothing here.')).not.toBeInTheDocument()
    // the title's rule line is the only one
    expect(container.querySelectorAll('.border-b')).toHaveLength(1)
  })

  it('has no scrolling region without children', () => {
    render(<SideCard title="Usage" rows={[['Runs', '4']]} />)
    expect(screen.getAllByRole('region', { name: 'Usage' })).toHaveLength(1)
    expect(screen.getByRole('region', { name: 'Usage' })).not.toHaveClass('flex-1')
  })
})
