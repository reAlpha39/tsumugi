import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { runItem } from '../../test/factories'
import { RunList } from './RunList'

describe('RunList kinds', () => {
  it('names each row by its kind and filters by kind', async () => {
    const onKind = vi.fn()
    render(
      <RunList
        runs={[runItem({ id: 2, kind: 'audit', files: 0, lines: 0, accepted: null }), runItem({ id: 1 })]}
        filter="all"
        onFilter={vi.fn()}
        kind="all"
        onKind={onKind}
        selectedId={2}
        onSelect={vi.fn()}
      />,
    )
    const list = screen.getByRole('list')
    expect(within(list).getByText('Audit terms')).toBeInTheDocument()
    expect(within(list).queryByText(/0 lines/)).toBeNull()
    const select = screen.getByRole('combobox', { name: 'Filter by kind' })
    expect(within(select).getByRole('option', { name: 'All kinds (2)' })).toBeInTheDocument()
    expect(within(select).getByRole('option', { name: 'Audit terms (1)' })).toBeInTheDocument()
    await userEvent.selectOptions(select, 'audit')
    expect(onKind).toHaveBeenCalledWith('audit')
  })

  it('shows the empty state when the two filters leave nothing', () => {
    render(
      <RunList
        runs={[runItem({ id: 1, kind: 'prepare', status: 'done' })]}
        filter="failed"
        onFilter={vi.fn()}
        kind="prepare"
        onKind={vi.fn()}
        selectedId={null}
        onSelect={vi.fn()}
      />,
    )
    expect(screen.queryByRole('list')).toBeNull()
    expect(screen.getByText('0 runs')).toBeInTheDocument()
  })
})
