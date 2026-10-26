import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { line } from '../../test/factories'
import { NeedsList } from './NeedsList'

describe('NeedsList', () => {
  const sampleChips = [
    { key: 'all', label: 'All', count: 3 },
    { key: 'flag', label: 'Flag', count: 1 },
  ]

  it('renders rows with reason pill, location or orphan file, truncate class, and translated/untranslated text', () => {
    const items = [
      line(1, {
        reasons: ['Missing voice tag'],
        file_path: 'first.ks',
        ordinal: 42,
        source: 'こんにちは',
        translation: 'Hello [[T0]] world',
      }),
      line(2, {
        reasons: [],
        status: 'orphaned',
        file_path: 'orphan.ks',
        source: 'さようなら',
        translation: null,
      }),
    ]

    render(
      <NeedsList
        items={items}
        total={2}
        selectedId={1}
        onSelect={vi.fn()}
        chips={sampleChips}
        filter="all"
        onFilter={vi.fn()}
      />,
    )

    const listItems = screen.getAllByRole('listitem')
    expect(listItems).toHaveLength(2)

    // Row 1
    const row1 = listItems[0]
    expect(within(row1).getByText('Missing voice tag')).toBeInTheDocument()
    expect(within(row1).getByText('first.ks, line 42')).toBeInTheDocument()
    const jp1 = within(row1).getByText(/こんにちは/)
    expect(jp1).toHaveClass('truncate')
    const placeholder = within(row1).getByText('[[T0]]')
    expect(placeholder).toHaveClass('font-mono')
    const draftContainer1 = placeholder.closest('span.truncate')
    expect(draftContainer1).toBeInTheDocument()

    // Row 2: orphan shows file only, translation is null so shows 'Not translated yet'
    const row2 = listItems[1]
    expect(within(row2).getByText('orphan.ks')).toBeInTheDocument()
    expect(within(row2).queryByText(/line/)).not.toBeInTheDocument()
    expect(within(row2).getByText('Not translated yet')).toBeInTheDocument()
    expect(within(row2).getByText('Not translated yet')).toHaveClass('truncate')
  })

  it('handles row selection with aria-current, styles, and onSelect callback', async () => {
    const onSelect = vi.fn()
    const items = [line(1), line(2)]

    render(
      <NeedsList
        items={items}
        total={2}
        selectedId={1}
        onSelect={onSelect}
        chips={sampleChips}
        filter="all"
        onFilter={vi.fn()}
      />,
    )

    const listItems = screen.getAllByRole('listitem')
    const button1 = within(listItems[0]).getByRole('button')
    const button2 = within(listItems[1]).getByRole('button')

    expect(button1).toHaveAttribute('aria-current', 'true')
    expect(button2).not.toHaveAttribute('aria-current')

    expect(listItems[0]).toHaveClass('bg-indigo-tint')
    expect(listItems[0]).toHaveClass('border-l-indigo-solid')
    expect(listItems[1]).toHaveClass('border-l-transparent')

    await userEvent.click(button2)
    expect(onSelect).toHaveBeenCalledWith(2)
  })

  it('renders Card with Queue scroll region, chips, and footer', () => {
    const items = [line(1), line(2), line(3)]
    const { rerender } = render(
      <NeedsList
        items={items}
        total={3}
        selectedId={1}
        onSelect={vi.fn()}
        chips={sampleChips}
        filter="flag"
        onFilter={vi.fn()}
      />,
    )

    const queueRegion = screen.getByRole('region', { name: 'Queue' })
    expect(queueRegion).toHaveAttribute('tabindex', '0')

    // Contains the rows
    expect(within(queueRegion).getAllByRole('listitem')).toHaveLength(3)

    // Does not contain chips or footer
    expect(within(queueRegion).queryByRole('group', { name: 'Filter by reason' })).not.toBeInTheDocument()
    expect(within(queueRegion).queryByText('3 waiting')).not.toBeInTheDocument()

    // Chips group is outside queueRegion and pressed chip matches filter
    const chipsGroup = screen.getByRole('group', { name: 'Filter by reason' })
    expect(chipsGroup).toBeInTheDocument()
    expect(within(chipsGroup).getByRole('button', { name: /^Flag/ })).toHaveAttribute('aria-pressed', 'true')
    expect(within(chipsGroup).getByRole('button', { name: /^All/ })).toHaveAttribute('aria-pressed', 'false')

    // Footer
    expect(screen.getByText('3 waiting')).toBeInTheDocument()
    expect(screen.getByText('J / K next, previous')).toBeInTheDocument()

    // chipsNote only shown when given
    expect(screen.queryByText('Could not load the reason counts.')).not.toBeInTheDocument()

    rerender(
      <NeedsList
        items={items}
        total={3}
        selectedId={1}
        onSelect={vi.fn()}
        chips={sampleChips}
        filter="flag"
        onFilter={vi.fn()}
        chipsNote="Could not load the reason counts."
      />,
    )

    expect(screen.getByText('Could not load the reason counts.')).toBeInTheDocument()
  })

  it('replaces the pill text when badge prop is provided, or omits pill when badge returns null', () => {
    const items = [
      line(1, { reasons: ['Missing voice tag'] }),
      line(2, { reasons: ['Missing voice tag'] }),
    ]

    const customBadge = (l: (typeof items)[number]) =>
      l.id === 1 ? { label: 'Looks good', tone: 'moss' as const } : null

    render(
      <NeedsList
        items={items}
        total={2}
        selectedId={1}
        onSelect={vi.fn()}
        chips={sampleChips}
        filter="all"
        onFilter={vi.fn()}
        badge={customBadge}
      />,
    )

    expect(screen.getByText('Looks good')).toBeInTheDocument()
    expect(screen.queryByText('Missing voice tag')).not.toBeInTheDocument()
    const listItems = screen.getAllByRole('listitem')
    // Row 2 should have no pill rendered
    expect(within(listItems[1]).queryByText('Looks good')).not.toBeInTheDocument()
    expect(within(listItems[1]).queryByText('Missing voice tag')).not.toBeInTheDocument()
  })

  it('renders custom footer when provided', () => {
    const items = [line(1)]

    render(
      <NeedsList
        items={items}
        total={1}
        selectedId={1}
        onSelect={vi.fn()}
        chips={sampleChips}
        filter="all"
        onFilter={vi.fn()}
        footer={<div data-testid="custom-footer">10 left</div>}
      />,
    )

    expect(screen.getByTestId('custom-footer')).toBeInTheDocument()
    expect(screen.getByText('10 left')).toBeInTheDocument()
    expect(screen.queryByText(/waiting/)).not.toBeInTheDocument()
  })

  it('uses filterLabel to name the chip group', () => {
    const items = [line(1)]

    render(
      <NeedsList
        items={items}
        total={1}
        selectedId={1}
        onSelect={vi.fn()}
        chips={sampleChips}
        filter="all"
        onFilter={vi.fn()}
        filterLabel="Filter by verdict"
      />,
    )

    expect(screen.getByRole('group', { name: 'Filter by verdict' })).toBeInTheDocument()
    expect(screen.queryByRole('group', { name: 'Filter by reason' })).not.toBeInTheDocument()
  })
})
