import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { auditProposal } from '../../test/factories'
import type { AuditProposal } from '../../types'
import { AuditList, type AuditListProps } from './AuditList'
import { buildAuditRows, filterAuditRows, type AuditFilter } from './auditRows'

const items: AuditProposal[] = [
  auditProposal(1, { key: '羽休山' }),
  auditProposal(2, { key: '莉亜', status: 'flagged' }),
  auditProposal(3, { key: '天秤', status: 'accepted' }),
  auditProposal(4, { key: '客', status: 'rejected' }),
]

function setup(over: Partial<AuditListProps> & { filter?: AuditFilter; items?: AuditProposal[] } = {}) {
  const { filter = 'all', items: list = items, ...rest } = over
  const props: AuditListProps = {
    rows: filterAuditRows(buildAuditRows(list), filter, ''), totals: buildAuditRows(list), filter, onFilter: vi.fn(), selectedId: null, leavingId: null,
    arrivedIds: new Set(), query: '', onQuery: vi.fn(), onSelect: vi.fn(), ...rest,
  }
  render(<AuditList {...props} />)
  return props
}

test('groups in order with counts, empty groups left out', () => {
  setup()
  expect(screen.getByText('Waiting for you 2')).toHaveClass('text-ochre-ink')
  expect(screen.getByText('Accepted 1')).toBeInTheDocument()
  expect(screen.getByText('Rejected 1')).toBeInTheDocument()
  expect(screen.queryByText(/^Declined \d/)).not.toBeInTheDocument()
  const titles = within(screen.getByRole('region', { name: 'Audit rows' })).getAllByRole('button').map((b) => b.textContent)
  expect(titles[0]).toContain('羽休山')
  expect(titles[1]).toContain('莉亜')
  expect(screen.getByText('Flagged')).toBeInTheDocument()
})

test('the chips carry counts', async () => {
  const props = setup()
  const chips = within(screen.getByRole('group', { name: 'Audit filter' })).getAllByRole('button')
  expect(chips.map((c) => c.textContent)).toEqual(['All 4', 'Waiting 2', 'Accepted 1', 'Declined 0', 'Rejected 1'])
  expect(screen.getByPlaceholderText('Search Japanese or English')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /^Declined/ }))
  expect(props.onFilter).toHaveBeenCalledWith('declined')
})

test('No audit yet when there is nothing', () => {
  setup({ items: [] })
  expect(screen.getByText('No audit yet')).toBeInTheDocument()
})
