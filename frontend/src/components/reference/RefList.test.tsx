import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { RefList, type RefListGroup, type RefListProps } from './RefList'

afterEach(cleanup)

const groups: RefListGroup[] = [
  { key: 'waiting', label: 'Waiting for you', count: 2, waiting: true, rows: [
    { id: 'a', title: '常連さん', subline: 'regular', right: 'Proposed' },
    { id: 'b', title: '先輩', subline: 'senior', right: null },
  ] },
  { key: 'none', label: 'Nothing here', count: 0, rows: [] },
  { key: 'live', label: 'In this game', count: 1, rows: [{ id: 'c', title: 'カフェ', subline: 'cafe', right: null }] },
]

function setup(over: Partial<RefListProps> = {}) {
  const props: RefListProps = {
    label: 'Test list', searchLabel: 'Search test', placeholder: 'Search here', query: '', onQuery: vi.fn(),
    chips: [{ key: 'all', label: 'All' }], filter: 'all', onFilter: vi.fn(), chipsLabel: 'Test filter',
    groups, selectedId: 'a', leavingId: null, arrivedIds: new Set(), onSelect: vi.fn(),
    footer: <span>footer</span>, emptyText: 'Nothing matches.', ...over,
  }
  render(<RefList {...props} />)
  return props
}

test('renders groups in order with their counts and leaves out an empty one', () => {
  setup()
  const heads = screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)
  expect(heads).toEqual(['Waiting for you 2', 'In this game 1'])
  expect(screen.getByText('Waiting for you 2')).toHaveClass('text-ochre-ink')
})

test('j and k move through every group in order and replace the URL entry', async () => {
  const props = setup()
  await userEvent.keyboard('j')
  expect(props.onSelect).toHaveBeenCalledWith('b', { replace: true })
  cleanup()
  const last = setup({ selectedId: 'b' }) // the empty group between is skipped
  await userEvent.keyboard('j')
  expect(last.onSelect).toHaveBeenCalledWith('c', { replace: true })
  cleanup()
  const back = setup({ selectedId: 'c' })
  await userEvent.keyboard('k')
  expect(back.onSelect).toHaveBeenCalledWith('b', { replace: true })
})

test('slash focuses the search', async () => {
  setup()
  await userEvent.keyboard('/')
  expect(screen.getByLabelText('Search test')).toHaveFocus()
})

test('j is ignored while an alert dialog is open', async () => {
  const props = setup()
  render(<div role="alertdialog" />)
  await userEvent.keyboard('j')
  expect(props.onSelect).not.toHaveBeenCalled()
})

test('j is ignored while a modal dialog is open', async () => {
  const props = setup()
  render(<div role="dialog" aria-modal="true" />)
  await userEvent.keyboard('j')
  expect(props.onSelect).not.toHaveBeenCalled()
})

test('j still moves while a non-modal dialog is open', async () => {
  const props = setup()
  render(<div role="dialog" />)
  render(<div role="dialog" aria-modal="false" />)
  await userEvent.keyboard('j')
  expect(props.onSelect).toHaveBeenCalledWith('b', { replace: true })
})

test('the selected row has aria-current and the leaving and arrived classes apply', () => {
  setup({ leavingId: 'b', arrivedIds: new Set(['c']) })
  expect(screen.getByRole('button', { name: /常連さん/ })).toHaveAttribute('aria-current', 'true')
  expect(screen.getByRole('button', { name: /先輩/ })).toHaveClass('ref-leaving')
  expect(screen.getByRole('button', { name: /カフェ/ })).toHaveClass('ref-arrived')
})

test('j is ignored while a native dialog is open (the phone navigation drawer)', async () => {
  const props = setup()
  render(<dialog open />)
  await userEvent.keyboard('j')
  expect(props.onSelect).not.toHaveBeenCalled()
})
