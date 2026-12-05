import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { StyleGuideHistoryItem } from '../../types'
import { GuideHistory } from './GuideHistory'

const NOW = new Date()
const iso = (m: number, d: number) => new Date(NOW.getFullYear(), m, d, 10).toISOString()

const version = (over: Partial<Extract<StyleGuideHistoryItem, { type: 'version' }>> = {}): StyleGuideHistoryItem => ({
  type: 'version', id: 1, event: 'accept', label: 'Added 2 rules', who: 'you', at: iso(11, 2), added: [], removed: [],
  current: false, restored_from_at: null, ...over,
})

const items: StyleGuideHistoryItem[] = [
  version({ id: 3, label: 'Edited by you', added: ['- new one', '- new two'], removed: ['- old one'], current: true }),
  version({ id: 2, label: 'Written from the base guide', who: 'Reference', at: iso(10, 20), added: ['- base'] }),
  version({ id: 1, label: 'Saved before History', who: null, at: iso(10, 1) }),
]

function setup(list: StyleGuideHistoryItem[] = items, props: Partial<Parameters<typeof GuideHistory>[0]> = {}) {
  const onRestoreVersion = vi.fn()
  const onRestoreRejected = vi.fn()
  render(<GuideHistory items={list} busy={false} locked={false} onRestoreVersion={onRestoreVersion} onRestoreRejected={onRestoreRejected} {...props} />)
  return { onRestoreVersion, onRestoreRejected }
}

const rows = () => within(screen.getByRole('list')).getAllByRole('listitem')

test('returns nothing without items', () => {
  const { container } = render(<GuideHistory items={[]} busy={false} locked={false} onRestoreVersion={() => {}} onRestoreRejected={() => {}} />)
  expect(container).toBeEmptyDOMElement()
})

test('lists newest first with label, +N in moss and −N in crimson', () => {
  setup()
  expect(screen.getByRole('complementary', { name: 'History' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'History' })).toBeInTheDocument()
  expect(rows()).toHaveLength(3)
  expect(within(rows()[0]).getByText('Edited by you')).toBeInTheDocument()
  expect(within(rows()[0]).getByText('+2')).toHaveClass('text-moss-ink')
  expect(within(rows()[0]).getByText('−1')).toHaveClass('text-crimson')
  expect(within(rows()[2]).queryByText(/^[+−]/)).toBeNull()
})

test('the current version shows Current and no Restore, and its dot is filled', () => {
  setup()
  expect(within(rows()[0]).getByText('Current')).toBeInTheDocument()
  expect(within(rows()[0]).queryByRole('button', { name: 'Restore' })).toBeNull()
  expect(within(rows()[0]).getByTestId('history-dot')).toHaveClass('bg-indigo-solid')
  expect(within(rows()[1]).getByRole('button', { name: 'Restore' })).toBeInTheDocument()
})

test('a dot is moss for you and indigo for Reference', () => {
  setup([
    version({ id: 9, current: true }),
    version({ id: 8, who: 'you' }),
    version({ id: 7, who: 'Reference' }),
  ])
  expect(within(rows()[1]).getByTestId('history-dot')).toHaveClass('border-moss')
  expect(within(rows()[2]).getByTestId('history-dot')).toHaveClass('border-indigo-solid')
})

test('a version with no changes has a disabled title button and no chevron', () => {
  setup()
  const row = rows()[2]
  expect(within(row).getByRole('button', { name: /Saved before History/ })).toBeDisabled()
  expect(row.querySelector('svg')).toBeNull()
  expect(rows()[1].querySelector('svg')).not.toBeNull()
})

test('clicking a title opens removed lines first, then added; clicking again closes it', async () => {
  setup()
  const title = within(rows()[0]).getByRole('button', { name: /Edited by you/ })
  await userEvent.click(title)
  const lines = within(rows()[0]).getAllByText(/^- /)
  expect(lines.map((l) => l.textContent)).toEqual(['- old one', '- new one', '- new two'])
  expect(lines[0]).toHaveClass('bg-crimson-tint', 'text-crimson')
  expect(lines[1]).toHaveClass('bg-moss-tint', 'text-moss-ink')
  expect(title).toHaveAttribute('aria-expanded', 'true')
  await userEvent.click(title)
  expect(within(rows()[0]).queryByText('- old one')).toBeNull()
})

test('opening one entry closes the other', async () => {
  setup()
  await userEvent.click(within(rows()[0]).getByRole('button', { name: /Edited by you/ }))
  await userEvent.click(within(rows()[1]).getByRole('button', { name: /Written from the base guide/ }))
  expect(screen.queryByText('- old one')).toBeNull()
  expect(screen.getByText('- base')).toBeInTheDocument()
})

test('the label carries the full text in title', () => {
  setup()
  expect(screen.getByText('Edited by you')).toHaveAttribute('title', 'Edited by you')
})

test('a rejected entry has Restore and does not open', async () => {
  const rejected: StyleGuideHistoryItem = { type: 'rejected', proposal_id: 12, label: 'Addition rejected', who: 'you', at: iso(11, 3), rules: ['- x'] }
  const { onRestoreRejected, onRestoreVersion } = setup([rejected, ...items])
  const row = rows()[0]
  expect(within(row).getByRole('button', { name: /Addition rejected/ })).toBeDisabled()
  await userEvent.click(within(row).getByRole('button', { name: 'Restore' }))
  expect(onRestoreRejected).toHaveBeenCalledWith(12)
  expect(onRestoreVersion).not.toHaveBeenCalled()
})

test('Restore on a version passes its id', async () => {
  const { onRestoreVersion } = setup()
  await userEvent.click(within(rows()[1]).getByRole('button', { name: 'Restore' }))
  expect(onRestoreVersion).toHaveBeenCalledWith(2)
})

test('the date row reads Dec 2 · you, and just the date when who is null', () => {
  setup()
  expect(within(rows()[0]).getByText('Dec 2 · you')).toBeInTheDocument()
  expect(within(rows()[2]).getByText('Nov 1')).toBeInTheDocument()
})

test('Restore is disabled while locked or busy', () => {
  setup(items, { locked: true })
  expect(within(rows()[1]).getByRole('button', { name: 'Restore' })).toBeDisabled()
})

test('Restore is disabled while busy', () => {
  setup(items, { busy: true })
  expect(within(rows()[1]).getByRole('button', { name: 'Restore' })).toBeDisabled()
})
