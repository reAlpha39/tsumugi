import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, test, vi } from 'vitest'
import { FilterChips, type Chip } from './FilterChips'

const CHIPS: Chip[] = [
  { key: 'all', label: 'All', count: 24 },
  { key: 'flag', label: 'Flag', count: 9 },
  { key: 'empty', label: 'Empty translation', count: 0 },
]

describe('FilterChips', () => {
  test('a chip with no count draws only its label', () => {
    render(<FilterChips chips={[{ key: 'a', label: 'All' }]} active="a" onChange={vi.fn()} label="Filters" />)
    expect(screen.getByRole('button', { name: 'All' })).toHaveTextContent(/^All$/)
  })

  test('a chip with count 0 is disabled when disableEmpty is set', () => {
    render(<FilterChips chips={CHIPS} active="" onChange={vi.fn()} label="Filters" disableEmpty />)
    expect(screen.getByRole('button', { name: 'Empty translation 0' })).toBeDisabled()
  })

  test('a chip tone colours its count', () => {
    render(<FilterChips chips={[{ key: 'issue', label: 'Issue', count: 1, tone: 'crimson' }]} active="" onChange={vi.fn()} label="Filters" />)
    expect(screen.getByText('1')).toHaveClass('text-crimson')
  })

  test('without disableEmpty a zero chip stays clickable', async () => {
    const onChange = vi.fn()
    render(<FilterChips chips={CHIPS} active="" onChange={onChange} label="Filters" />)
    await userEvent.setup().click(screen.getByRole('button', { name: 'Empty translation 0' }))
    expect(onChange).toHaveBeenCalledWith('empty')
  })

  test('renders one button per chip inside the labelled group, including zero count', () => {
    render(
      <FilterChips
        chips={CHIPS}
        active="flag"
        onChange={vi.fn()}
        label="Filter by reason"
      />,
    )

    const group = screen.getByRole('group', { name: 'Filter by reason' })
    expect(group).toBeInTheDocument()

    const buttons = within(group).getAllByRole('button')
    expect(buttons).toHaveLength(3)
    buttons.forEach((button) => {
      expect(button).toHaveClass('min-h-[26px]', 'whitespace-nowrap')
      expect(button).not.toHaveClass('h-[26px]')
    })

    expect(within(group).getByRole('button', { name: 'All 24' })).toBeInTheDocument()
    expect(within(group).getByRole('button', { name: 'Flag 9' })).toBeInTheDocument()
    expect(within(group).getByRole('button', { name: 'Empty translation 0' })).toBeInTheDocument()
  })

  test('aria-pressed is true on active chip and false on others, with correct tone classes', () => {
    render(
      <FilterChips
        chips={CHIPS}
        active="flag"
        onChange={vi.fn()}
        label="Filter by reason"
      />,
    )

    const flagBtn = screen.getByRole('button', { name: 'Flag 9' })
    const allBtn = screen.getByRole('button', { name: 'All 24' })
    const emptyBtn = screen.getByRole('button', { name: 'Empty translation 0' })

    expect(flagBtn).toHaveAttribute('aria-pressed', 'true')
    expect(flagBtn).toHaveClass('bg-indigo-tint')
    expect(flagBtn).toHaveClass('text-indigo')

    expect(allBtn).toHaveAttribute('aria-pressed', 'false')
    expect(allBtn).toHaveClass('text-muted')
    expect(allBtn).not.toHaveClass('bg-indigo-tint')

    expect(emptyBtn).toHaveAttribute('aria-pressed', 'false')
    expect(emptyBtn).toHaveClass('text-muted')
    expect(emptyBtn).not.toHaveClass('bg-indigo-tint')
  })

  test('count is rendered in its own element with font-semibold class and formatted with thousands separator', () => {
    const bigChips: Chip[] = [
      { key: 'all', label: 'All', count: 3580 },
    ]
    render(
      <FilterChips
        chips={bigChips}
        active="all"
        onChange={vi.fn()}
        label="Filter by reason"
      />,
    )

    const button = screen.getByRole('button', { name: 'All 3,580' })
    const countEl = within(button).getByText('3,580')
    expect(countEl.tagName).toBe('SPAN')
    expect(countEl).toHaveClass('font-semibold')
  })

  test('clicking inactive chip calls onChange with its key, and clicking active chip also calls onChange with its key', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(
      <FilterChips
        chips={CHIPS}
        active="flag"
        onChange={onChange}
        label="Filter by reason"
      />,
    )

    await user.click(screen.getByRole('button', { name: 'All 24' }))
    expect(onChange).toHaveBeenCalledTimes(1)
    expect(onChange).toHaveBeenLastCalledWith('all')

    await user.click(screen.getByRole('button', { name: 'Flag 9' }))
    expect(onChange).toHaveBeenCalledTimes(2)
    expect(onChange).toHaveBeenLastCalledWith('flag')
  })

  test('focusing a chip and pressing Enter then Space calls onChange twice', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(
      <FilterChips
        chips={CHIPS}
        active="flag"
        onChange={onChange}
        label="Filter by reason"
      />,
    )

    const allBtn = screen.getByRole('button', { name: 'All 24' })
    allBtn.focus()
    await user.keyboard('{Enter}')
    await user.keyboard(' ')

    expect(onChange).toHaveBeenCalledTimes(2)
    expect(onChange).toHaveBeenNthCalledWith(1, 'all')
    expect(onChange).toHaveBeenNthCalledWith(2, 'all')
  })
})

test('an active chip whose count fell to 0 can still be turned off', () => {
  const onChange = vi.fn()
  render(<FilterChips label="Problems" chips={[{ key: 'error', label: 'Errors', count: 0 }]} active="error" disableEmpty onChange={onChange} />)
  const chip = screen.getByRole('button', { name: /Errors 0/ })
  expect(chip).toBeEnabled()
  fireEvent.click(chip)
  expect(onChange).toHaveBeenCalledWith('error')
})
