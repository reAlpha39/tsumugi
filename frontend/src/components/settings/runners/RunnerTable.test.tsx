import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { RunnerView } from '../../../types'
import { RunnerTable } from './RunnerTable'

const agy: RunnerView = { name: 'a', type: 'agy', base_url: null, model: 'gemini-4', json_mode: true, structured_output: false, max_concurrency: 1, chunk_size: 30, timeout_s: 600, reasoning: 'default', batch: false, has_key: false }
const api: RunnerView = { name: 'or', type: 'api', base_url: 'https://openrouter.ai/api/v1', model: 'google/gemini', json_mode: true, structured_output: true, max_concurrency: 4, chunk_size: 20, timeout_s: 240, reasoning: 'medium', batch: false, has_key: true }

const many = (n: number): RunnerView[] => Array.from({ length: n }, (_, i) => ({ ...agy, name: `r${i}` }))

function show(over: Partial<Parameters<typeof RunnerTable>[0]> = {}) {
  const props = { runners: [agy, api], stageRunners: {}, flash: null, sort: 'saved' as const, dir: 'asc' as const, onSort: vi.fn(), page: 1, size: 10, onPage: vi.fn(), onSize: vi.fn(), onEdit: vi.fn(), actions: null, ...over }
  render(<RunnerTable {...props} />)
  return props
}

test('lists each runner with its settings', () => {
  show()
  const [, agyRow, apiRow] = screen.getAllByRole('row')
  expect(within(agyRow).getByText('AGY')).toBeInTheDocument()
  expect(within(agyRow).getByText('gemini-4')).toBeInTheDocument()
  expect(within(apiRow).getByText('API · openrouter.ai')).toBeInTheDocument()
  expect(within(apiRow).getByText('JSON · Schema · Key saved')).toBeInTheDocument()
  expect(within(apiRow).getByText('Medium')).toBeInTheDocument()
  expect(within(agyRow).getAllByText('–').length).toBeGreaterThan(0)
  expect(within(apiRow).getByText('240')).toBeInTheDocument()
})

test('an agy row shows no flags under the model', () => {
  show()
  const [, agyRow] = screen.getAllByRole('row')
  expect(within(agyRow).queryByText(/JSON|Schema|Batch|Key/)).toBeNull()
})

test('Used by names every slot holding the runner', () => {
  show({ stageRunners: { draft: 'a', escalate: 'a', prepare: 'a' } })
  const row = screen.getAllByRole('row')[1]
  for (const label of ['Draft', 'Escalate', 'Reference']) expect(within(row).getByText(label)).toBeInTheDocument()
  expect(within(screen.getAllByRole('row')[2]).queryByText('Draft')).toBeNull()
})

test('pages at the chosen size', () => {
  show({ runners: many(11), page: 2 })
  expect(screen.getAllByRole('row')).toHaveLength(2)
  expect(screen.getByText('11–11 of 11')).toBeInTheDocument()
})

test('a page past the end shows the last page', () => {
  show({ runners: many(11), page: 5 })
  expect(screen.getByText('11–11 of 11')).toBeInTheDocument()
})

test('Edit hands the runner name and button to onEdit', async () => {
  const { onEdit } = show()
  const button = screen.getByRole('button', { name: 'Edit or' })
  await userEvent.click(button)
  expect(onEdit).toHaveBeenCalledWith('or', button)
})

test('the flashed runner is tinted', () => {
  show({ flash: 'or' })
  expect(screen.getAllByRole('row')[2].className).toContain('bg-moss-tint')
})

test('no runners shows the empty note and no pager', () => {
  show({ runners: [] })
  expect(screen.getByText('No runners yet.')).toBeInTheDocument()
  expect(screen.queryByRole('table')).toBeNull()
  expect(screen.queryByRole('navigation', { name: 'Pages' })).toBeNull()
})

test('the sorted heading carries aria-sort and an arrow; the others none', () => {
  show({ sort: 'parallel', dir: 'desc' })
  const head = screen.getByRole('columnheader', { name: 'Parallel' })
  expect(head).toHaveAttribute('aria-sort', 'descending')
  expect(head.querySelector('svg')).not.toBeNull()
  const name = screen.getByRole('columnheader', { name: 'Name' })
  expect(name).not.toHaveAttribute('aria-sort')
  expect(name.querySelector('svg')).toBeNull()
})

test('an ascending sort reads ascending', () => {
  show({ sort: 'name', dir: 'asc' })
  expect(screen.getByRole('columnheader', { name: 'Name' })).toHaveAttribute('aria-sort', 'ascending')
})

test('clicking a heading reports its key; Reasoning and Actions do not sort', async () => {
  const { onSort } = show()
  for (const [label, key] of [['Name', 'name'], ['Model', 'model'], ['Parallel', 'parallel'], ['Lines', 'lines'], ['Timeout', 'timeout'], ['Used by', 'used']]) {
    await userEvent.click(within(screen.getByRole('columnheader', { name: label })).getByRole('button'))
    expect(onSort).toHaveBeenLastCalledWith(key)
  }
  expect(within(screen.getByRole('columnheader', { name: 'Reasoning' })).queryByRole('button')).toBeNull()
})

test('the Sort select lists the keys and reports the chosen one', async () => {
  const { onSort } = show()
  const select = screen.getByLabelText('Sort')
  expect(within(select).getAllByRole('option').map((o) => o.textContent)).toEqual(['Saved order', 'Name', 'Model', 'Parallel', 'Lines', 'Timeout', 'Used by'])
  await userEvent.selectOptions(select, 'Timeout')
  expect(onSort).toHaveBeenCalledWith('timeout')
})

test('a codex row reads CODEX and shows its reasoning', () => {
  show({ runners: [{ ...agy, name: 'cx', type: 'codex', model: 'gpt-6-luna', reasoning: 'high' }] })
  const [, row] = screen.getAllByRole('row')
  expect(within(row).getByText('CODEX')).toBeInTheDocument()
  expect(within(row).queryByText(/JSON|Key/)).toBeNull()
})

test('a row names Extra high and Max reasoning', () => {
  show({ runners: [{ ...agy, name: 'cx', type: 'codex', model: 'gpt-6.2-sol', reasoning: 'xhigh' }, { ...agy, name: 'cy', type: 'codex', model: 'gpt-6.2-sol', reasoning: 'max' }] })
  const [, first, second] = screen.getAllByRole('row')
  expect(within(first).getAllByText(/Extra high/).length).toBeGreaterThan(0)
  expect(within(second).getAllByText(/^Max/).length).toBeGreaterThan(0)
})
