import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { OverviewFile } from '../../types'
import { FILES_SHOWN, FilesCard } from './FilesCard'

const file = (id: number, over: Partial<OverviewFile> = {}): OverviewFile => ({
  id,
  path: `scn/file${id}.ks.scn`,
  lines: 100,
  done: 50,
  drafted: 0,
  triage: 0,
  ...over,
})
const files = (n: number) => Array.from({ length: n }, (_, i) => file(i + 1))

test('shows the first eight files and a Show all button with the total', () => {
  render(<FilesCard files={files(11)} />)
  expect(FILES_SHOWN).toBe(8)
  expect(screen.getAllByRole('listitem')).toHaveLength(8)
  expect(screen.getByTitle('scn/file8.ks.scn')).toBeInTheDocument()
  expect(screen.queryByTitle('scn/file9.ks.scn')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Show all (11)' })).toHaveAttribute('aria-expanded', 'false')
})

test('exactly eight files show no button', () => {
  render(<FilesCard files={files(8)} />)
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
})

test('Show all expands in place and Show fewer collapses it', async () => {
  const user = userEvent.setup()
  render(<FilesCard files={files(11)} />)
  await user.click(screen.getByRole('button', { name: 'Show all (11)' }))
  expect(screen.getAllByRole('listitem')).toHaveLength(11)
  const fewer = screen.getByRole('button', { name: 'Show fewer' })
  expect(fewer).toHaveAttribute('aria-expanded', 'true')
  await user.click(fewer)
  expect(screen.getAllByRole('listitem')).toHaveLength(8)
  expect(screen.getByRole('button', { name: 'Show all (11)' })).toBeInTheDocument()
})

test('a file with triage lines shows its Triage pill; others show none', () => {
  render(<FilesCard files={[file(1, { triage: 3 }), file(2)]} />)
  const first = screen.getByTitle('scn/file1.ks.scn').closest('li') as HTMLElement
  const second = screen.getByTitle('scn/file2.ks.scn').closest('li') as HTMLElement
  expect(within(first).getByText('3 in Triage')).toHaveClass('bg-ochre-tint')
  expect(within(second).queryByText(/in Triage/)).not.toBeInTheDocument()
})

test('percent rounds down, so a file with a line left never reads 100%, and a file with 0 lines reads 0%', () => {
  render(<FilesCard files={[file(1, { lines: 3, done: 2 }), file(2, { lines: 0, done: 0 }), file(3, { lines: 247, done: 246 })]} />)
  const first = screen.getByTitle('scn/file1.ks.scn').closest('li') as HTMLElement
  const second = screen.getByTitle('scn/file2.ks.scn').closest('li') as HTMLElement
  const third = screen.getByTitle('scn/file3.ks.scn').closest('li') as HTMLElement
  expect(within(first).getByText('3 lines')).toBeInTheDocument()
  expect(within(first).getByText('66%')).toBeInTheDocument()
  expect(within(third).getByText('99%')).toBeInTheDocument()
  expect(within(second).getByText('0 lines')).toBeInTheDocument()
  expect(within(second).getByText('0%')).toBeInTheDocument()
  expect(second.textContent).not.toContain('NaN')
})

test('a long file name truncates with the path in its title', () => {
  const path = `scn/${'very-long-scene-name-'.repeat(10)}.ks.scn`
  render(<FilesCard files={[file(1, { path })]} />)
  const name = screen.getByTitle(path)
  expect(name).toHaveClass('truncate')
  expect(name).toHaveClass('min-w-0')
  expect(name).toHaveTextContent(path)
})

test('no files reads No script files yet', () => {
  render(<FilesCard files={[]} />)
  expect(screen.getByRole('heading', { level: 2, name: 'Files' })).toBeInTheDocument()
  expect(screen.getByText('No script files yet.')).toBeInTheDocument()
  expect(screen.queryByRole('listitem')).not.toBeInTheDocument()
})
